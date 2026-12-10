from bisect import bisect_right
from collections import OrderedDict
import csv
from dataclasses import dataclass
import os
import json
from pathlib import Path
import secrets
import threading
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Security, Query
from fastapi.security import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from typing import Annotated, Optional
from api_externa_simulada.schemas import ConversationRecord # schemas.py es donde estan los modelos de pydantic
from api_externa_simulada.verifications import check_acceso_chunks # verifications.py es donde esta la funciones de verificacion
import polars as pl
import random


app = FastAPI(title="Fuente Wildchat", version="0.1.0")
load_dotenv(override=True)

raw_cors_origins = os.getenv("CORS_ORIGINS", "")
allowed_origins = [
    origin.strip()
    for origin in raw_cors_origins.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
)

DATA_ROOT = Path(__file__).resolve().parents[1]
parquet_path = "data/wildchat_parquet_con_ids" # TODO: Cambiar cuando acabe preprocesado


# Verificacion de archivos
es_valido, mensaje, ErrorClass = check_acceso_chunks(str(DATA_ROOT / parquet_path))
if not es_valido:
    # Lanza exactamente la excepción correspondiente (PermissionError, FileNotFoundError, etc.)
    raise ErrorClass(mensaje)

print(mensaje)

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")
if not ADMIN_API_KEY:
    raise RuntimeError("ADMIN_API_KEY es requerida")

key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_key(key: str | None = Security(key_header)) -> None:
    """Rechaza vacios y invalidadps"""
    if key is None or not secrets.compare_digest(
        key.encode(), ADMIN_API_KEY.encode()
    ):
        raise HTTPException(
            401, "Invalid credentials",
            headers={"WWW-Authenticate": "APIKey"},
        )

def check_es_admin(key: str | None = Security(key_header)) -> bool:
    """Verifica si la API Key es válida sin lanzar excepciones (retorna booleano)."""
    if key is None:
        return False
    return secrets.compare_digest(key.encode(), ADMIN_API_KEY.encode())
        
CHUNK_SIZE = 10000


@dataclass(frozen=True)
class ShardInfo:
    id_inicio: int
    id_fin: int
    filename: str


def _cargar_manifiesto_shards(base_dir: Path) -> list[ShardInfo]:
    manifest_csv = base_dir / "registro_rangos_ids.csv"
    if manifest_csv.is_file():
        shards: list[ShardInfo] = []
        with manifest_csv.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                filename = (row.get("archivo_destino") or "").strip()
                if not filename or not (base_dir / filename).is_file():
                    continue
                shards.append(
                    ShardInfo(
                        id_inicio=int(row["id_inicio"]),
                        id_fin=int(row["id_fin"]),
                        filename=filename,
                    )
                )
        shards.sort(key=lambda shard: shard.id_inicio)
        if shards:
            return shards

    legacy_files = sorted(base_dir.glob("procesado_train_chunk_*.parquet"))
    if legacy_files:
        shards = []
        for path in legacy_files:
            stem_num = path.stem.rsplit("_", 1)[-1]
            if not stem_num.isdigit():
                continue
            num_chunk = int(stem_num)
            shards.append(
                ShardInfo(
                    id_inicio=(num_chunk - 1) * CHUNK_SIZE + 1,
                    id_fin=num_chunk * CHUNK_SIZE,
                    filename=path.name,
                )
            )
        shards.sort(key=lambda shard: shard.id_inicio)
        if shards:
            return shards

    return []


SHARD_MANIFEST = _cargar_manifiesto_shards(DATA_ROOT / parquet_path)
SHARD_STARTS = [shard.id_inicio for shard in SHARD_MANIFEST]
TOTAL_IDS = SHARD_MANIFEST[-1].id_fin if SHARD_MANIFEST else 990372


def _buscar_shard(id_buscado: int) -> ShardInfo | None:
    if not SHARD_MANIFEST:
        return None
    pos = bisect_right(SHARD_STARTS, id_buscado) - 1
    if pos >= 0:
        shard = SHARD_MANIFEST[pos]
        if shard.id_inicio <= id_buscado <= shard.id_fin:
            return shard
    return None


def obtener_chunk_directo(id_buscado: int, total_ids: int = TOTAL_IDS) -> tuple[str, bool]:
    if id_buscado < 1 or id_buscado > total_ids:
        return f"ID {id_buscado} fuera de rango (1 - {total_ids})", False

    if SHARD_MANIFEST:
        shard = _buscar_shard(id_buscado)
        if shard is not None:
            return shard.filename, True
        return f"Archivo no encontrado para ID {id_buscado}", False

    # Fallback clásico si no hubo manifiesto al arrancar
    num_chunk = ((id_buscado - 1) // CHUNK_SIZE) + 1
    return f"procesado_train_chunk_{num_chunk:03d}.parquet", True


CACHE_BLOCK_ROWS = 5000
CACHE_MAX_BYTES = int(os.getenv("SOURCE_CACHE_MAX_MB", "500")) * 1024 * 1024


class _ShardBlockCache:
    """Caché LRU de bloques de filas con presupuesto estricto de RAM."""

    def __init__(self, max_bytes: int) -> None:
        self._max_bytes = max(max_bytes, 0)
        self._total_bytes = 0
        self._entries: OrderedDict[tuple[str, int, int], tuple[pl.DataFrame, int]] = OrderedDict()
        self._lock = threading.RLock()

    def get_block(self, shard_path: str, block_start: int, block_end: int) -> pl.DataFrame:
        key = (shard_path, block_start, block_end)
        with self._lock:
            hit = self._entries.get(key)
            if hit is not None:
                self._entries.move_to_end(key)
                return hit[0]

        df = (
            pl.scan_parquet(shard_path)
            .filter((pl.col("id") >= block_start) & (pl.col("id") <= block_end))
            .collect()
        )
        size_bytes = int(df.estimated_size())

        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
                return self._entries[key][0]

            # Si un único bloque supera el tope configurado, se devuelve sin retenerlo en RAM.
            if size_bytes > self._max_bytes:
                return df

            while self._entries and (self._total_bytes + size_bytes > self._max_bytes):
                _, (_, evicted_bytes) = self._entries.popitem(last=False)
                self._total_bytes -= evicted_bytes

            self._entries[key] = (df, size_bytes)
            self._total_bytes += size_bytes
            return df


_BLOCK_CACHE = _ShardBlockCache(CACHE_MAX_BYTES)


def _rango_bloque(id_buscado: int, shard: ShardInfo | None) -> tuple[int, int]:
    if shard is not None:
        offset = (id_buscado - shard.id_inicio) // CACHE_BLOCK_ROWS
        block_start = shard.id_inicio + offset * CACHE_BLOCK_ROWS
        block_end = min(block_start + CACHE_BLOCK_ROWS - 1, shard.id_fin)
        return block_start, block_end
    offset = (id_buscado - 1) // CACHE_BLOCK_ROWS
    block_start = offset * CACHE_BLOCK_ROWS + 1
    return block_start, block_start + CACHE_BLOCK_ROWS - 1


def obtener_registro_por_id(id: int, is_admin: bool) -> ConversationRecord:
    res, code = obtener_chunk_directo(id)
    if not code:
        # Regresar Error
        raise HTTPException(status_code=404, detail="Record not found")
    
    parquet_file = DATA_ROOT / parquet_path / res
    block_start, block_end = _rango_bloque(id, _buscar_shard(id))
    df_row = _BLOCK_CACHE.get_block(str(parquet_file), block_start, block_end).filter(pl.col("id") == id)
    if df_row.is_empty():
        raise ValueError(f"Fila {id} no encontrada en {parquet_file}")
    
    raw_dict = df_row.to_dicts()[0]
    
    # Pydantic v2 se encarga de parsear y mapear con los alias automáticamente
    try:
        obj = ConversationRecord.model_validate(raw_dict)
        if not is_admin and not obj.verificacion_basica:
            raise HTTPException(status_code=401, detail="No tienes permisos de ver este registro")
        return obj
            
            
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error de validación al mapear el ID {id} a ConversationRecord: {str(e)}"
        )


def obtener_fila_general(is_admin: bool) -> ConversationRecord:
    while True:
        candidate_id = random.randint(1, TOTAL_IDS)
        record = obtener_registro_por_id(candidate_id, True)
        if record.verificacion_basica or is_admin:
            return record


def obtener_seccion(offset: int | None, is_admin: bool) -> list[ConversationRecord]:
    parquet_files = str(DATA_ROOT / parquet_path / "*.parquet")
    if offset is None:
        offset = 0

    query = pl.scan_parquet(parquet_files)
    if not is_admin:
        query = query.filter((pl.col("toxic") == False) & (pl.col("redacted") == False))

    rows = query.slice(offset=offset, length=20).collect()
    return [ConversationRecord.model_validate(row) for row in rows.to_dicts()]



#Endpoint de salud    
@app.get("/health")
def health() -> dict[str,str]:
    return {"status": "ok"}

#Endpoint para obtener un registro específico o una fila aleatoria, dependiendo de si se proporciona un ID
@app.get("/v1/fila", response_model=ConversationRecord)
def get_fila(
    id: Optional[int] = Query(None, description="ID del registro a buscar"),
    key: str | None = Security(key_header)
):
    # Si se solicita un ID específico, se exige autenticación de administrador
    if id is not None:
        if id < 1 or id > TOTAL_IDS:
            raise HTTPException(status_code=400, detail=f"ID fuera de rango (1 - {TOTAL_IDS})")
        require_key(key)
        return obtener_registro_por_id(id, check_es_admin(key))

    if not parquet_path:
        raise HTTPException(status_code=500, detail="Ruta de parquet no configurada")
    if not (DATA_ROOT / parquet_path).exists():
        raise HTTPException(status_code=500, detail=f"Ruta de parquet {DATA_ROOT / parquet_path} no encontrada")

    # Si no hay ID, se devuelve una fila estándar/aleatoria sin pedir API Key
    return obtener_fila_general(check_es_admin(key))

#Endpoint para obtener una sección de 20 registros, accesible para todos
@app.get("/v1/seccion", response_model=list[ConversationRecord])
def get_seccion(
    offset: int | None = Query(None, description="ID del registro a buscar"),
    key: str | None = Security(key_header)
):  
    if offset is not None and offset < 0:
        raise HTTPException(status_code=400, detail="Offset no puede ser negativo")
    if offset is not None and offset > TOTAL_IDS:
        raise HTTPException(status_code=400, detail=f"Offset fuera de rango (0 - {TOTAL_IDS})")
    if offset is None:
        offset = 0  # Valor por defecto si no se proporciona offset
    if not parquet_path:
        raise HTTPException(status_code=500, detail="Ruta de parquet no configurada")
    if not (DATA_ROOT / parquet_path).exists():
        raise HTTPException(status_code=500, detail=f"Ruta de parquet {DATA_ROOT / parquet_path} no encontrada")

    return obtener_seccion(offset,check_es_admin(key))

#Endpoint para obtener un chunk completo, solo accesible para administradores
@app.get("/v1/chunk/{chunk_id}", response_model=list[ConversationRecord])
def get_chunk(
    chunk_id: int,
    key: str | None = Security(key_header)
):
    if chunk_id < 1:
        raise HTTPException(status_code=400, detail="chunk_id debe ser un entero positivo")

    require_key(key)

    if not parquet_path:
        raise HTTPException(status_code=500, detail="Ruta de parquet no configurada")
    if not (DATA_ROOT / parquet_path).exists():
        raise HTTPException(status_code=500, detail=f"Ruta de parquet {DATA_ROOT / parquet_path} no encontrada")

    base_dir = DATA_ROOT / parquet_path
    parquet_file = base_dir / f"procesado_train_chunk_{chunk_id:03d}.parquet"
    if not parquet_file.exists() and SHARD_MANIFEST and 1 <= chunk_id <= len(SHARD_MANIFEST):
        parquet_file = base_dir / SHARD_MANIFEST[chunk_id - 1].filename

    if not parquet_file.exists():
        raise HTTPException(status_code=404, detail=f"Chunk {chunk_id} no encontrado")
    if not parquet_file.is_file():
        raise HTTPException(status_code=400, detail=f"Chunk {chunk_id} no es un archivo válido")

    try:
        df_chunk = pl.read_parquet(parquet_file)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"No tienes permisos para leer el chunk {chunk_id}") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Chunk {chunk_id} no encontrado") from exc
    except OSError as exc:
        raise HTTPException(status_code=503, detail=f"El almacenamiento del chunk {chunk_id} no está disponible") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al leer el chunk {chunk_id}: {str(exc)}") from exc

    return [ConversationRecord.model_validate(row) for row in df_chunk.to_dicts()]




# Endpoint v2 para conseguir una seccion con logica de cursor


class SeccionCursorResponse(BaseModel):
    items: list[ConversationRecord]
    next_cursor: Optional[int] = Field(
        None,
        description="Último ID de esta página. Envíalo como 'cursor' en la siguiente petición.",
    )
    has_more: bool = Field(
        ...,
        description="True si existen más registros disponibles después de esta página.",
    )


def aplicar_filtros_polars(
    frame: pl.DataFrame,
    *,
    q: str | None,
    model: str | None,
    language: str | None,
    country: str | None,
    toxic: bool | None,
    redacted: bool | None,
) -> pl.DataFrame:
    """Filtra un bloque de registros antes de convertirlo a JSON."""
    filtered = frame

    if model:
        filtered = filtered.filter(
            pl.col("model").is_not_null()
            & (pl.col("model").cast(pl.String).str.to_lowercase() == model.strip().lower())
        )
    if language:
        filtered = filtered.filter(
            pl.col("language").is_not_null()
            & (pl.col("language").cast(pl.String).str.to_lowercase() == language.strip().lower())
        )
    if country:
        filtered = filtered.filter(
            pl.col("country").is_not_null()
            & (pl.col("country").cast(pl.String).str.to_lowercase() == country.strip().lower())
        )
    if toxic is not None:
        filtered = filtered.filter(pl.col("toxic").fill_null(False) == toxic)
    if redacted is not None:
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


def obtener_seccion_cursor(
    cursor: int | None,
    limit: int,
    is_admin: bool,
    *,
    q: str | None = None,
    model: str | None = None,
    language: str | None = None,
    country: str | None = None,
    toxic: bool | None = None,
    redacted: bool | None = None,
    total_ids: int = TOTAL_IDS,
) -> SeccionCursorResponse:
    start_id = 1 if cursor is None else cursor + 1

    # Si el cursor ya alcanzó o superó el último ID, devolvemos página vacía válida
    if start_id > total_ids or not SHARD_MANIFEST:
        return SeccionCursorResponse(items=[], next_cursor=None, has_more=False)

    base_dir = DATA_ROOT / parquet_path
    start_pos = max(bisect_right(SHARD_STARTS, start_id) - 1, 0)
    raw_dicts: list[dict] = []

    for shard in SHARD_MANIFEST[start_pos:]:
        if shard.id_fin < start_id:
            continue
        shard_file = base_dir / shard.filename
        if not shard_file.is_file():
            continue

        block_start, block_end = _rango_bloque(max(start_id, shard.id_inicio), shard)
        while block_start <= shard.id_fin:
            remaining = (limit + 1) - len(raw_dicts)
            df_block = _BLOCK_CACHE.get_block(str(shard_file), block_start, block_end).filter(
                pl.col("id") >= start_id
            )
            if not is_admin:
                df_block = df_block.filter(
                    (pl.col("toxic").fill_null(False) == False)
                    & (pl.col("redacted").fill_null(False) == False)
                )
            df_block = aplicar_filtros_polars(
                df_block,
                q=q,
                model=model,
                language=language,
                country=country,
                toxic=toxic,
                redacted=redacted,
            )

            # Pedimos limit + 1 en total para saber si hay página siguiente sin leer bloques extra.
            rows_df = df_block.head(remaining)
            if not rows_df.is_empty():
                raw_dicts.extend(rows_df.to_dicts())
            if len(raw_dicts) > limit:
                break

            block_start = block_end + 1
            block_end = min(block_start + CACHE_BLOCK_ROWS - 1, shard.id_fin)

        if len(raw_dicts) > limit:
            break

    has_more = len(raw_dicts) > limit
    page_dicts = raw_dicts[:limit]

    try:
        items = [ConversationRecord.model_validate(row) for row in page_dicts]
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error de validación al mapear registros a ConversationRecord: {str(e)}",
        )

    # Extraemos el 'id' directamente del diccionario de Polars por si el modelo usa alias
    next_cursor = page_dicts[-1]["id"] if (has_more and page_dicts) else None

    return SeccionCursorResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
    )


@app.get("/v2/seccion", response_model=SeccionCursorResponse)
def get_seccion_v2(
    cursor: Optional[int] = Query(
        None,
        description="ID del último registro recibido (exclusivo). Omitir para empezar desde el principio.",
    ),
    limit: int = Query(
        20,
        ge=1,
        le=100,
        description="Número de registros a devolver por página (1 - 100).",
    ),
    q: Optional[str] = Query(None, max_length=200),
    model: Optional[str] = Query(None, max_length=200),
    language: Optional[str] = Query(None, max_length=200),
    country: Optional[str] = Query(None, max_length=200),
    toxic: Optional[bool] = Query(None),
    redacted: Optional[bool] = Query(None),
    key: str | None = Security(key_header),
):
    if cursor is not None and (cursor < 0 or cursor > TOTAL_IDS):
        raise HTTPException(
            status_code=400, detail=f"Cursor fuera de rango (0 - {TOTAL_IDS})"
        )

    if not parquet_path:
        raise HTTPException(status_code=500, detail="Ruta de parquet no configurada")
    if not (DATA_ROOT / parquet_path).exists():
        raise HTTPException(
            status_code=500, detail=f"Ruta de parquet {DATA_ROOT / parquet_path} no encontrada"
        )

    return obtener_seccion_cursor(
        cursor=cursor,
        limit=limit,
        is_admin=check_es_admin(key),
        q=q,
        model=model,
        language=language,
        country=country,
        toxic=toxic,
        redacted=redacted,
    )