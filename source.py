import os
import json
from pathlib import Path
import secrets
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Security, Query
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from typing import Annotated, Optional
from schemas import ConversationRecord # schemas.py es donde estan los modelos de pydantic
from verifications import check_acceso_chunks # verifications.py es donde esta la funciones de verificacion
import polars as pl
import random


app = FastAPI(title="Fuente Wildcaht", version="0.1.0")
load_dotenv(override=True)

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

    # Cada chunk tiene 50,000 filas
    num_chunk = ((id_buscado - 1) // 50000) + 1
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


# TODO: Hacer esto que no sea slop
def obtener_fila_general(is_admin: bool) -> ConversationRecord:
    while True:
        val_int = random.randint(1, 990372)
        record = obtener_registro_por_id(val_int, True)
        if record.verificacion_basica or is_admin:
            return record
        continue
    
def obtener_seccion(offset: int | None, is_admin: bool) -> list[ConversationRecord]:
    parquet_files = str(DATA_ROOT / parquet_path / "*.parquet")
    if offset == None: offset = 0
    
    if is_admin:        
        df_row = (
            pl.scan_parquet(parquet_files)
            .slice(offset=offset, length=20)
            .collect()
        )
    else:
        df_row = (
            pl.scan_parquet(parquet_files)
            .filter((pl.col("toxic") == False) & (pl.col("redacted") == False))
            .slice(offset=offset, length=20)
            .collect()
        )
    return [ConversationRecord.model_validate(row) for row in df_row.to_dicts()]



        
@app.get("/health")
def health() -> dict[str,str]:
    return {"status": "ok"}

@app.get("/v1/fila", response_model=ConversationRecord)
def get_fila(
    id: Optional[int] = Query(None, description="ID del registro a buscar"),
    key: str | None = Security(key_header)
):
    # Si se solicita un ID específico, se exige autenticación de administrador
    if id is not None:
        require_key(key)
        # TODO: Lógica para buscar por ID específico usando obtener_chunk_directo(id)
        return obtener_registro_por_id(id, check_es_admin(key))

    # Si no hay ID, se devuelve una fila estándar/aleatoria sin pedir API Key
    return obtener_fila_general(check_es_admin(key))

@app.get("/v1/seccion", response_model=list[ConversationRecord])
def get_seccion(
    offset: int | None = Query(None, description="ID del registro a buscar"),
    key: str | None = Security(key_header)
):
    return obtener_seccion(offset,check_es_admin(key))

#Endpoint para obtener un chunk completo, solo accesible para administradores
@app.get("/v1/chunk/{chunk_id}", response_model=list[ConversationRecord])
def get_chunk(
    chunk_id: int,
    key: str | None = Security(key_header)
):
    require_key(key)
    parquet_file = DATA_ROOT / parquet_path / f"procesado_train_chunk_{chunk_id:03d}.parquet"
    
    if not parquet_file.exists():
        raise HTTPException(status_code=404, detail=f"Chunk {chunk_id} no encontrado")
    
    df_chunk = pl.read_parquet(parquet_file)
    return [ConversationRecord.model_validate(row) for row in df_chunk.to_dicts()]
