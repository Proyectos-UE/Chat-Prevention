import os
import json
from pathlib import Path
import secrets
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


app = FastAPI(title="Fuente Wildcaht", version="0.1.0")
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

DATA_ROOT = Path(__file__).parent
parquet_path = "data/wildchat_parquet_con_ids" # TODO: Cambiar cuando acabe preprocesado


# Verificacion de archivos
es_valido, mensaje, ErrorClass = check_acceso_chunks(parquet_path)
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
        
def obtener_chunk_directo(id_buscado: int, total_ids: int = 990372) -> tuple[str,bool]:
    if id_buscado < 1 or id_buscado > total_ids:
        return f"ID {id_buscado} fuera de rango (1 - {total_ids})", False

    # Cada chunk tiene 10,000 filas
    num_chunk = ((id_buscado - 1) // 10000) + 1
    return f"procesado_train_chunk_{num_chunk:03d}.parquet", True # TODO: modificar en caso de cambio de nombre
    
        
def obtener_registro_por_id(id: int, is_admin: bool) -> ConversationRecord:
    res, code = obtener_chunk_directo(id)
    if not code:
        # Regresar Error
        raise HTTPException(status_code=404, detail="Record not found")
    
    parquet_file = DATA_ROOT / parquet_path / res
    df_row = (
        pl.scan_parquet(parquet_file)
        .filter(pl.col("id") == id)
        .collect()
    )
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
        candidate_id = random.randint(1, 990372)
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
        if id < 1 or id > 990372:
            raise HTTPException(status_code=400, detail="ID fuera de rango (1 - 990372)")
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
    if offset is not None and offset > 990372:
        raise HTTPException(status_code=400, detail="Offset fuera de rango (0 - 990372)")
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

    parquet_file = DATA_ROOT / parquet_path / f"procesado_train_chunk_{chunk_id:03d}.parquet"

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

# Esta variables luego se deberan trasladar a .env
TOTAL_IDS = 990372
CHUNK_SIZE = 10000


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


def obtener_seccion_cursor(
    cursor: int | None,
    limit: int,
    is_admin: bool,
    total_ids: int = TOTAL_IDS,
) -> SeccionCursorResponse:
    start_id = 1 if cursor is None else cursor + 1

    # Si el cursor ya alcanzó o superó el último ID, devolvemos página vacía válida
    if start_id > total_ids:
        return SeccionCursorResponse(items=[], next_cursor=None, has_more=False)

    start_chunk = ((start_id - 1) // CHUNK_SIZE) + 1
    end_chunk = ((total_ids - 1) // CHUNK_SIZE) + 1

    # Construimos la lista ordenada solo desde el chunk donde empieza el cursor
    base_dir = DATA_ROOT / parquet_path
    archivos_candidatos = [
        base_dir / f"procesado_train_chunk_{c:03d}.parquet"
        for c in range(start_chunk, end_chunk + 1)
    ]
    archivos_existentes = [f for f in archivos_candidatos if f.is_file()]

    if not archivos_existentes:
        return SeccionCursorResponse(items=[], next_cursor=None, has_more=False)

    query = pl.scan_parquet(archivos_existentes).filter(pl.col("id") >= start_id)

    if not is_admin:
        query = query.filter((pl.col("toxic") == False) & (pl.col("redacted") == False))

    # Pedimos limit + 1 para saber si hay página siguiente sin escanear el resto
    rows_df = query.limit(limit + 1).collect()
    raw_dicts = rows_df.to_dicts()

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
    )