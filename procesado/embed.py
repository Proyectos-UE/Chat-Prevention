"""Funciones para convertir texto procesado en embeddings."""

from collections.abc import Mapping, Sequence
from functools import lru_cache
from typing import Any

import polars as pl

if __package__:
    from .conversion_vector import conversion_vector
else:
    from conversion_vector import conversion_vector

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
_EMBEDDING_CACHE_SIZE = 256

__all__ = ["embed_section", "embed_row", "clear_embedding_cache"]


# Carga el modelo una sola vez y solo cuando se solicita un embedding.
@lru_cache(maxsize=1)
def _load_model() -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL_NAME)


# Guarda vectores por texto para evitar repetir la inferencia durante la sesión.
@lru_cache(maxsize=_EMBEDDING_CACHE_SIZE)
def _cached_embedding(text: str) -> tuple[float, ...]:
    vector = _load_model().encode(text, convert_to_numpy=True)
    return tuple(float(value) for value in vector)


def embed_section(text: str) -> list[float]:
    """Devuelve el embedding de una sección de texto."""
    if not isinstance(text, str):
        raise TypeError("La sección debe ser texto.")
    return list(_cached_embedding(text))


def _converted_row(row: Mapping[str, object] | pl.DataFrame) -> dict[str, object]:
    """Aplica conversion_vector a una fila original o lee una ya convertida."""
    if isinstance(row, pl.DataFrame):
        if row.height != 1:
            raise ValueError("embed_row requiere un DataFrame con una sola fila.")
        frame = row
    else:
        frame = pl.DataFrame([dict(row)])

    if "conversation" in frame.columns:
        frame = conversion_vector(frame)

    if "prompts" not in frame.columns or "responses" not in frame.columns:
        raise ValueError(
            "La fila debe contener 'conversation' o las columnas "
            "'prompts' y 'responses'."
        )

    return frame.row(0, named=True)


def _text_segments(value: object, column: str) -> list[str]:
    """Valida y extrae los textos de una columna procesada."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if not isinstance(value, Sequence):
        raise TypeError(f"'{column}' debe ser texto o una secuencia de textos.")

    segments: list[str] = []
    for item in value:
        if item is None:
            continue
        if not isinstance(item, str):
            raise TypeError(f"Los valores de '{column}' deben ser texto.")
        segments.append(item)
    return segments


def embed_row(row: Mapping[str, object] | pl.DataFrame) -> list[float]:
    """Convierte una fila del dataset y genera un embedding de sus turnos."""
    converted = _converted_row(row)
    prompts = _text_segments(converted["prompts"], "prompts")
    responses = _text_segments(converted["responses"], "responses")

    parts = [f"user: {text}" for text in prompts]
    parts.extend(f"assistant: {text}" for text in responses)
    if not parts:
        raise ValueError("La fila no contiene texto para generar un embedding.")

    return embed_section("\n".join(parts))


def clear_embedding_cache() -> None:
    """Vacía los embeddings guardados y libera el modelo cargado."""
    _cached_embedding.cache_clear()
    _load_model.cache_clear()