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

app = FastAPI(title="Fuente Wildcaht", version="0.1.0")
load_dotenv(override=True)

DATA_ROOT = Path(__file__).parent
parquet_path = "data/wildchat_parquet"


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
        
@app.get("/health")
def health() -> dict[str,str]:
    return {"status": "ok"}

@app.get("/v1/fila", response_model=ConversationRecord)
def get_fila(
    id: Optional[str] = Query(None, description="ID del registro a buscar (solo admins)"),
):
    return 
