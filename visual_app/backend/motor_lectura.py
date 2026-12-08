"""Cliente paginado de la API externa con caché e índices en memoria."""

from __future__ import annotations

import os
import threading
from typing import Any

import httpx
import polars as pl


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
        self._frames: dict[tuple[Any, ...], pl.DataFrame] = {}
        self._started: dict[tuple[Any, ...], bool] = {}
        self._exhausted: dict[tuple[Any, ...], bool] = {}
        self._next_cursor: dict[tuple[Any, ...], int | None] = {}
        self._records: dict[int, dict[str, Any]] = {}

    @property
    def loaded_count(self) -> int:
        with self._lock:
            return sum(frame.height for frame in self._frames.values())

    @property
    def is_fully_loaded(self) -> bool:
        with self._lock:
            empty_key = (None, None, None, None, None, None)
            return bool(self._exhausted.get(empty_key, False))

    def close(self) -> None:
        self._client.close()

    @staticmethod
    def _filter_key(
        q: str | None,
        model: str | None,
        language: str | None,
        country: str | None,
        toxic: bool | None,
        redacted: bool | None,
    ) -> tuple[Any, ...]:
        return (
            (q or "").strip().casefold(),
            (model or "").strip().casefold() or None,
            (language or "").strip().casefold() or None,
            (country or "").strip().casefold() or None,
            toxic,
            redacted,
        )

    def _fetch_next_page(
        self,
        key: tuple[Any, ...],
        *,
        q: str | None,
        model: str | None,
        language: str | None,
        country: str | None,
        toxic: bool | None,
        redacted: bool | None,
    ) -> None:
        if self._exhausted.get(key, False):
            return

        params: dict[str, Any] = {"limit": self.page_size}
        if self._started.get(key, False):
            params["cursor"] = self._next_cursor.get(key) or 0
        for name, value in (
            ("q", q),
            ("model", model),
            ("language", language),
            ("country", country),
            ("toxic", toxic),
            ("redacted", redacted),
        ):
            if value is not None:
                params[name] = value

        headers = {"X-API-Key": self.api_key} if self.api_key else {}
        try:
            response = self._client.get(
                f"{self.base_url}/v2/seccion", params=params, headers=headers
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ExternalAPIError(f"No se pudo consultar la API externa: {exc}") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ExternalAPIError("La API externa devolvió una página inválida.")

        items = payload["items"]
        has_more = payload.get("has_more")
        next_cursor = payload.get("next_cursor")
        if not isinstance(has_more, bool):
            raise ExternalAPIError("La API externa no indicó si hay más registros.")

        valid_items: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), int):
                raise ExternalAPIError("La API externa devolvió un registro inválido.")
            valid_items.append(item)
            self._records[item["id"]] = item

        page = pl.DataFrame(valid_items) if valid_items else pl.DataFrame({"id": []})
        existing = self._frames.get(key)
        if existing is not None:
            page = pl.concat([existing, page], how="diagonal_relaxed")
        self._frames[key] = page

        self._started[key] = True
        self._next_cursor[key] = next_cursor
        self._exhausted[key] = not has_more
        if has_more and (not items or next_cursor is None):
            raise ExternalAPIError(
                "La API externa indicó más registros sin proporcionar un cursor."
            )

    @staticmethod
    def _apply_local_filters(
        frame: pl.DataFrame,
        *,
        q: str | None,
        model: str | None,
        language: str | None,
        country: str | None,
        toxic: bool | None,
        redacted: bool | None,
    ) -> pl.DataFrame:
        filtered = frame
        if model and "model" in filtered.columns:
            filtered = filtered.filter(
                pl.col("model").is_not_null()
                & (pl.col("model").cast(pl.String).str.to_lowercase() == model.strip().lower())
            )
        if language and "language" in filtered.columns:
            filtered = filtered.filter(
                pl.col("language").is_not_null()
                & (pl.col("language").cast(pl.String).str.to_lowercase() == language.strip().lower())
            )
        if country and "country" in filtered.columns:
            filtered = filtered.filter(
                pl.col("country").is_not_null()
                & (pl.col("country").cast(pl.String).str.to_lowercase() == country.strip().lower())
            )
        if toxic is not None and "toxic" in filtered.columns:
            filtered = filtered.filter(pl.col("toxic").fill_null(False) == toxic)
        if redacted is not None and "redacted" in filtered.columns:
            filtered = filtered.filter(pl.col("redacted").fill_null(False) == redacted)

        normalized_query = (q or "").strip()
        if normalized_query and "conversation" in filtered.columns:
            search_text = (
                pl.col("conversation")
                .list.eval(pl.element().struct.field("content"))
                .list.join(" ")
                .fill_null("")
                .str.to_lowercase()
            )
            filtered = (
                filtered.with_columns(search_text.alias("_search_text"))
                .filter(pl.col("_search_text").str.contains(normalized_query.lower(), literal=True))
                .drop("_search_text")
            )
        return filtered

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
        """Devuelve una página consultando primero la API externa y luego Polars."""
        key = self._filter_key(q, model, language, country, toxic, redacted)
        required = offset + limit + 1

        with self._lock:
            while True:
                frame = self._frames.get(key)
                if frame is None:
                    frame = pl.DataFrame({"id": []})
                frame = self._apply_local_filters(
                    frame,
                    q=q,
                    model=model,
                    language=language,
                    country=country,
                    toxic=toxic,
                    redacted=redacted,
                )
                self._frames[key] = frame

                if frame.height >= required or self._exhausted.get(key, False):
                    break
                self._fetch_next_page(
                    key,
                    q=q,
                    model=model,
                    language=language,
                    country=country,
                    toxic=toxic,
                    redacted=redacted,
                )

            frame = self._frames[key]
            page_frame = frame.slice(offset, limit)
            page_items = page_frame.to_dicts()
            has_more = frame.height > offset + limit or not self._exhausted.get(key, False)
            complete = self._exhausted.get(key, False)

            for item in page_items:
                if isinstance(item.get("id"), int):
                    self._records[item["id"]] = item

            return {
                "items": page_items,
                "offset": offset,
                "limit": limit,
                "has_more": has_more,
                "total": frame.height if complete else None,
                "loaded": frame.height,
                "complete": complete,
            }

    def get_filter_options(self) -> dict[str, Any]:
        """Obtiene opciones distintas usando Polars sobre los registros cargados."""
        key = self._filter_key(None, None, None, None, None, None)
        with self._lock:
            if key not in self._started:
                self._fetch_next_page(
                    key,
                    q=None,
                    model=None,
                    language=None,
                    country=None,
                    toxic=None,
                    redacted=None,
                )
            frame = self._frames.get(key, pl.DataFrame({"id": []}))
            options: dict[str, Any] = {}
            for field in ("model", "language", "country"):
                if field in frame.columns:
                    options[field] = sorted(
                        str(value)
                        for value in frame.get_column(field).drop_nulls().unique().to_list()
                    )
                else:
                    options[field] = []
            options["toxic"] = [False, True]
            options["redacted"] = [False, True]
            options["loaded"] = frame.height
            options["complete"] = self._exhausted.get(key, False)
            return options

    def get_record(self, record_id: int) -> dict[str, Any] | None:
        """Busca un registro en caché Polars o carga páginas hasta encontrarlo."""
        key = self._filter_key(None, None, None, None, None, None)
        with self._lock:
            cached = self._records.get(record_id)
            if cached is not None:
                return cached

            while not self._exhausted.get(key, False):
                frame = self._frames.get(key)
                if frame is not None and "id" in frame.columns:
                    matches = frame.filter(pl.col("id") == record_id)
                    if not matches.is_empty():
                        record = matches.row(0, named=True)
                        self._records[record_id] = record
                        return record
                self._fetch_next_page(
                    key,
                    q=None,
                    model=None,
                    language=None,
                    country=None,
                    toxic=None,
                    redacted=None,
                )

            frame = self._frames.get(key)
            if frame is not None and "id" in frame.columns:
                matches = frame.filter(pl.col("id") == record_id)
                if not matches.is_empty():
                    record = matches.row(0, named=True)
                    self._records[record_id] = record
                    return record
            return None
