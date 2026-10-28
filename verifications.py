import os
from pathlib import Path
from typing import Optional

def check_acceso_chunks(rootpath: str) -> tuple[bool, str, Optional[type[Exception]]]: # Leemos como str en caso de usos alternativos
    w_dir = Path(rootpath)
    
    # 1. No existe o no es un directorio
    if not w_dir.exists():
        return False, f"La ruta '{rootpath}' no existe", FileNotFoundError
        
    if not w_dir.is_dir():
        return False, f"La ruta '{rootpath}' no es un directorio", NotADirectoryError
    
    # 2. Permisos de lectura y acceso 
    if not os.access(w_dir, os.R_OK | os.X_OK):
        return False, "No se tienen permiso de leer o acceder al directorio", PermissionError
    
    
    lista_chunks = list(w_dir.glob("*.parquet"))
    
    # 3. Contiene archivos .parquet
    if not lista_chunks:
        return False, "No se encontraron archivos .parquet en el directorio", FileNotFoundError
    
    
    # 4. Permisos de lectura para cada archivo
    no_access_files = [f.name for f in lista_chunks if not os.access(f, os.R_OK)]
    
    if no_access_files:
        return False, f"No se puede leer los siguientes archivos: {', '.join(no_access_files)}", PermissionError
    
    return True, "El directorio y los archivos son accesibles", None