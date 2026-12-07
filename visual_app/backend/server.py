"""API HTTP del backend para la aplicación de visualización."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Path as PathParam, Query
from fastapi.middleware.cors import CORSMiddleware

from visual_app.backend.motor_lectura import ExternalAPIError, MotorLectura
from visual_app.backend.pipeline import Pipeline


PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = PROJECT_ROOT / "visual_app" / "static"
# Carga la configuración del proyecto sin acoplarla al directorio de ejecución.
load_dotenv(PROJECT_ROOT / ".env")

motor = MotorLectura()
pipeline = Pipeline()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    motor.close()


app = FastAPI(
    title="Chat Prevention - Visualización",
    version="1.0.0",
    description="API para consultar chats, métricas y clusters.",
    lifespan=lifespan,
)

origins = [
    origin.strip()
    for origin in os.getenv(
        "VISUAL_APP_CORS_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500,"
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)


def _read_page(
    *,
    q: str | None,
    model: str | None,
    language: str | None,
    country: str | None,
    toxic: bool | None,
    redacted: bool | None,
    offset: int,
    limit: int,
) -> dict[str, Any]:
    try:
        return motor.get_page(
            q=q,
            model=model,
            language=language,
            country=country,
            toxic=toxic,
            redacted=redacted,
            offset=offset,
            limit=limit,
        )
    except ExternalAPIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _public_record(record: dict[str, Any]) -> dict[str, Any]:
    """Retira identificadores de red y cabeceras que la interfaz no necesita."""
    public = {
        key: value
        for key, value in record.items()
        if key not in {"hashed_ip", "header"}
    }
    if isinstance(public.get("conversation"), list):
        public["conversation"] = [
            {
                key: value
                for key, value in turn.items()
                if key not in {"hashed_ip", "header", "state"}
            }
            if isinstance(turn, dict)
            else turn
            for turn in public["conversation"]
        ]
    return public


FilterQuery = Annotated[str | None, Query(max_length=200)]


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/filters")
def get_filters() -> dict[str, Any]:
    try:
        return motor.get_filter_options()
    except ExternalAPIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/chats")
def get_chats(
    q: FilterQuery = None,
    model: FilterQuery = None,
    language: FilterQuery = None,
    country: FilterQuery = None,
    toxic: bool | None = None,
    redacted: bool | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict[str, Any]:
    page = _read_page(
        q=q,
        model=model,
        language=language,
        country=country,
        toxic=toxic,
        redacted=redacted,
        offset=offset,
        limit=limit,
    )
    page["items"] = [_public_record(record) for record in page["items"]]
    return page


@app.get("/api/chats/{record_id}")
def get_chat(
    record_id: Annotated[int, PathParam(ge=1, le=990372)]
) -> dict[str, Any]:
    try:
        record = motor.get_record(record_id)
    except ExternalAPIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Conversación no encontrada.")
    return _public_record(record)


@app.get("/api/metrics")
def get_metrics(
    q: FilterQuery = None,
    model: FilterQuery = None,
    language: FilterQuery = None,
    country: FilterQuery = None,
    toxic: bool | None = None,
    redacted: bool | None = None,
    sample_size: Annotated[int, Query(ge=1, le=2000)] = 500,
) -> dict[str, Any]:
    page = _read_page(
        q=q,
        model=model,
        language=language,
        country=country,
        toxic=toxic,
        redacted=redacted,
        offset=0,
        limit=sample_size,
    )
    result = pipeline.metrics(page["items"], complete=not page["has_more"])
    result["has_more"] = page["has_more"]
    result["loaded"] = page["loaded"]
    return result


@app.get("/api/clusters")
def get_clusters(
    q: FilterQuery = None,
    model: FilterQuery = None,
    language: FilterQuery = None,
    country: FilterQuery = None,
    toxic: bool | None = None,
    redacted: bool | None = None,
    sample_size: Annotated[int, Query(ge=2, le=1000)] = 250,
    n_clusters: Annotated[int, Query(ge=1, le=20)] = 5,
) -> dict[str, Any]:
    page = _read_page(
        q=q,
        model=model,
        language=language,
        country=country,
        toxic=toxic,
        redacted=redacted,
        offset=0,
        limit=sample_size,
    )
    try:
        result = pipeline.cluster(page["items"], n_clusters=n_clusters)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result["has_more"] = page["has_more"]
    result["loaded"] = page["loaded"]
    return result


if (STATIC_DIR / "index.html").is_file():
    from fastapi.staticfiles import StaticFiles

    # El backend puede servir el frontend cuando se agreguen sus archivos estáticos.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
