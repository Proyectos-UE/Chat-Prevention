"""Cálculo de métricas y clusters a partir de conversaciones consultadas."""

from __future__ import annotations

import threading
from collections import Counter
from typing import Any


class Pipeline:
    """Orquesta embeddings, métricas y agrupación sin cargar datos por adelantado."""

    def __init__(self) -> None:
        self._embedding_cache: dict[int, tuple[str, list[float]]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _record_text(record: dict[str, Any]) -> str:
        return "\n".join(
            f"{turn.get('role') or 'unknown'}: {turn.get('content') or ''}"
            for turn in record.get("conversation") or []
            if isinstance(turn, dict) and turn.get("content")
        )

    def _embedding(self, record: dict[str, Any]) -> list[float]:
        from procesado.embed import embed_section

        record_id = record["id"]
        text = self._record_text(record)
        with self._lock:
            cached = self._embedding_cache.get(record_id)
            if cached is not None and cached[0] == text:
                return cached[1]
            # Reutiliza el vector mientras el texto del registro no haya cambiado.
            vector = embed_section(text)
            self._embedding_cache[record_id] = (text, vector)
            return vector

    def metrics(self, records: list[dict[str, Any]], complete: bool) -> dict[str, Any]:
        model_counts = Counter(
            str(record["model"])
            for record in records
            if record.get("model") is not None
        )
        language_counts = Counter(
            str(record["language"])
            for record in records
            if record.get("language") is not None
        )
        country_counts = Counter(
            str(record["country"])
            for record in records
            if record.get("country") is not None
        )
        turns = [
            int(record["turn"])
            for record in records
            if isinstance(record.get("turn"), (int, float))
        ]
        return {
            "sample_count": len(records),
            "complete": complete,
            "toxic_count": sum(bool(record.get("toxic")) for record in records),
            "redacted_count": sum(bool(record.get("redacted")) for record in records),
            "average_turns": sum(turns) / len(turns) if turns else 0.0,
            "by_model": [
                {"label": label, "count": count}
                for label, count in model_counts.most_common()
            ],
            "by_language": [
                {"label": label, "count": count}
                for label, count in language_counts.most_common()
            ],
            "by_country": [
                {"label": label, "count": count}
                for label, count in country_counts.most_common()
            ],
        }

    def cluster(
        self, records: list[dict[str, Any]], n_clusters: int
    ) -> dict[str, Any]:
        if len(records) < 2:
            raise ValueError("Se necesitan al menos dos conversaciones para agrupar.")
        if n_clusters > len(records):
            raise ValueError(
                "El número de clusters no puede superar el tamaño de la muestra."
            )

        from procesado.clustering import visualize_clusters
        import matplotlib.pyplot as plt
        import numpy as np

        embeddings = [self._embedding(record) for record in records]
        figure, labels = visualize_clusters(embeddings, n_clusters=n_clusters)
        try:
            # Extrae las coordenadas del scatter para devolverlas como JSON.
            points = figure.axes[0].collections[0].get_offsets()
            return {
                "sample_count": len(records),
                "points": [
                    {
                        "id": record["id"],
                        "x": float(point[0]),
                        "y": float(point[1]),
                        "cluster": int(label),
                    }
                    for record, point, label in zip(records, np.asarray(points), labels)
                ],
            }
        finally:
            plt.close(figure)
