"""Cliente paginado de la API externa con caché e índices en memoria."""

from __future__ import annotations

import os
import re
import threading
from collections import defaultdict
from typing import Any

import httpx


_TOKEN_PATTERN = re.compile(r"\w+", flags=re.UNICODE)


class ExternalAPIError(RuntimeError):
    """Error de comunicación o respuesta inválida de la API de datos."""


class MotorLectura:
    """Lee registros bajo demanda y conserva en RAM los datos ya consultados."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        page_size: int | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("EXTERNAL_API_URL", "http://127.0.0.1:8000")
        ).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("EXTERNAL_API_KEY")
        configured_size = page_size or int(os.getenv("EXTERNAL_PAGE_SIZE", "100"))
        # La API externa admite como máximo 100 registros por página.
        self.page_size = min(max(configured_size, 1), 100)
        self._client = httpx.Client(timeout=timeout)
        # El cursor y los índices se comparten entre peticiones concurrentes.
        self._lock = threading.RLock()
        self._records: dict[int, dict[str, Any]] = {}
        self._record_ids: list[int] = []
        self._text_by_id: dict[int, str] = {}
        self._tokens_to_ids: dict[str, set[int]] = defaultdict(set)
        self._field_index: dict[str, dict[str, set[int]]] = {
            field: defaultdict(set)
            for field in ("model", "language", "country", "toxic", "redacted")
        }
        self._started = False
        self._exhausted = False
        self._next_cursor: int | None = None

    @property
    def loaded_count(self) -> int:
        with self._lock:
            return len(self._record_ids)

    @property
    def is_fully_loaded(self) -> bool:
        with self._lock:
            return self._exhausted

    def close(self) -> None:
        self._client.close()

    def _fetch_next_page(self) -> None:
        if self._exhausted:
            return

        params: dict[str, int] = {"limit": self.page_size}
        if self._started:
            # El cursor externo es exclusivo: la página siguiente empieza después de él.
            params["cursor"] = self._next_cursor or 0
        headers = {"X-API-Key": self.api_key} if self.api_key else {}
        try:
            response = self._client.get(
                f"{self.base_url}/v2/seccion", params=params, headers=headers
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalAPIError(
                f"No se pudo consultar la API externa: {exc}"
            ) from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ExternalAPIError("La API externa devolvió una página inválida.")

        items = payload["items"]
        has_more = payload.get("has_more")
        next_cursor = payload.get("next_cursor")
        if not isinstance(has_more, bool):
            raise ExternalAPIError("La API externa no indicó si hay más registros.")

        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), int):
                raise ExternalAPIError("La API externa devolvió un registro inválido.")
            record_id = item["id"]
            if record_id not in self._records:
                self._records[record_id] = item
                self._record_ids.append(record_id)
                self._index_record(record_id, item)

        self._started = True
        self._next_cursor = next_cursor
        self._exhausted = not has_more
        if has_more and (not items or next_cursor is None):
            raise ExternalAPIError(
                "La API externa indicó más registros sin proporcionar un cursor."
            )

    def _index_record(self, record_id: int, record: dict[str, Any]) -> None:
        text_parts = []
        for turn in record.get("conversation") or []:
            if isinstance(turn, dict) and isinstance(turn.get("content"), str):
                text_parts.append(turn["content"])
        searchable_text = "\n".join(text_parts).casefold()
        self._text_by_id[record_id] = searchable_text
        # El índice de palabras reduce candidatos; la búsqueda final valida la frase exacta.
        for token in _TOKEN_PATTERN.findall(searchable_text):
            self._tokens_to_ids[token].add(record_id)

        for field in ("model", "language", "country"):
            value = record.get(field)
            if value is not None:
                self._field_index[field][str(value).casefold()].add(record_id)
        for field in ("toxic", "redacted"):
            value = record.get(field)
            if value is not None:
                self._field_index[field][str(bool(value)).casefold()].add(record_id)

    @staticmethod
    def _matches_value(
        record: dict[str, Any], field: str, expected: str | bool | None
    ) -> bool:
        if expected is None:
            return True
        value = record.get(field)
        if isinstance(expected, bool):
            return bool(value) is expected
        return value is not None and str(value).casefold() == expected.casefold()

    def _candidate_ids(
        self,
        q: str | None,
        filters: dict[str, str | bool | None],
    ) -> set[int] | None:
        indexed_sets: list[set[int]] = []
        for field, value in filters.items():
            if value is not None:
                key = str(bool(value)).casefold() if isinstance(value, bool) else value.casefold()
                indexed_sets.append(self._field_index[field].get(key, set()))

        query_tokens = _TOKEN_PATTERN.findall((q or "").casefold())
        if query_tokens:
            indexed_sets.extend(self._tokens_to_ids.get(token, set()) for token in query_tokens)

        if not indexed_sets:
            return None
        return set.intersection(*(set(ids) for ids in indexed_sets))

    def get_page(
        self,
        *,
        q: str | None = None,
        model: str | None = None,
        language: str | None = None,
        country: str | None = None,
        toxic: bool | None = None,
        redacted: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Devuelve una página de coincidencias, cargando más datos si hace falta."""
        filters: dict[str, str | bool | None] = {
            "model": model,
            "language": language,
            "country": country,
            "toxic": toxic,
            "redacted": redacted,
        }
        normalized_query = (q or "").strip().casefold()
        with self._lock:
            matching_ids: list[int] = []
            scan_position = 0
            # Una coincidencia extra permite saber si existe una página siguiente.
            required = offset + limit + 1

            while True:
                candidate_ids = self._candidate_ids(normalized_query, filters)
                while scan_position < len(self._record_ids):
                    record_id = self._record_ids[scan_position]
                    scan_position += 1
                    if candidate_ids is not None and record_id not in candidate_ids:
                        continue
                    record = self._records[record_id]
                    if not all(
                        self._matches_value(record, field, value)
                        for field, value in filters.items()
                    ):
                        continue
                    if normalized_query and normalized_query not in self._text_by_id[record_id]:
                        continue
                    matching_ids.append(record_id)
                    if len(matching_ids) >= required:
                        break

                if len(matching_ids) >= required or self._exhausted:
                    break
                self._fetch_next_page()

            page_ids = matching_ids[offset : offset + limit]
            has_more = len(matching_ids) > offset + limit or not self._exhausted
            return {
                "items": [self._records[record_id] for record_id in page_ids],
                "offset": offset,
                "limit": limit,
                "has_more": has_more,
                "total": len(matching_ids) if self._exhausted else None,
                "loaded": len(self._record_ids),
                "complete": self._exhausted,
            }

    def get_filter_options(self) -> dict[str, Any]:
        """Obtiene opciones de filtros entre los registros cargados hasta ahora."""
        with self._lock:
            if not self._started:
                self._fetch_next_page()
            options: dict[str, Any] = {
                field: sorted(values.keys())
                for field, values in self._field_index.items()
                if field in ("model", "language", "country")
            }
            options["toxic"] = [False, True]
            options["redacted"] = [False, True]
            options["loaded"] = len(self._record_ids)
            options["complete"] = self._exhausted
            return options

    def get_record(self, record_id: int) -> dict[str, Any] | None:
        """Busca un ID paginando hasta encontrarlo o agotar el origen."""
        with self._lock:
            while record_id not in self._records and not self._exhausted:
                self._fetch_next_page()
            return self._records.get(record_id)
