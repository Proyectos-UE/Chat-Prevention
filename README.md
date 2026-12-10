# Chat Prevention

Chat Prevention permite consultar, analizar y visualizar conversaciones almacenadas en archivos Parquet. El proyecto contiene:

- una API REST que sirve los datos;
- un backend de visualización que consume esa API;
- una interfaz web estática;
- herramientas de embeddings y clustering.

## 1. Requisitos previos

Instala antes de comenzar:

- Python 3.10 o posterior;
- Git;
- el archivo `.env` facilitado directamente para el proyecto;
- la carpeta `data/wildchat_parquet_con_ids` con los datos proporcionados.

Comprueba Python:

```bash
python --version
```

En Linux o macOS, usa `python3` cuando `python` no esté disponible.

## 2. Colocar el proyecto y el archivo `.env`

El repositorio debe quedar con esta estructura mínima:

```text
Chat-Prevention/
├── .env
├── README.md
├── requirements.txt
├── api_externa_simulada/
├── data/
├── procesado/
├── trabajo_previo/
└── visual_app/
```

El `.env` se entrega directamente. Debes colocarlo en la raíz del proyecto, es decir, junto a `README.md` y `requirements.txt`. No lo copies dentro de `api_externa_simulada`, `visual_app` ni `data`.

No modifiques, renombres ni subas el `.env` al repositorio. Contiene claves y configuración privada.

## 3. Obtener el repositorio

Si todavía no tienes una copia local:

```bash
git clone <URL_DEL_REPOSITORIO>
cd Chat-Prevention
```

Si ya tienes el proyecto, abre una terminal en su carpeta raíz. Todos los comandos siguientes deben ejecutarse desde esa ubicación:

```bash
cd "<RUTA_LOCAL>/Chat-Prevention"
```

Comprueba la raíz antes de continuar:

```bash
ls
```

En Windows PowerShell puedes usar:

```powershell
Get-ChildItem
```

## 4. Crear y activar el entorno virtual

### Windows PowerShell

```powershell
python -m venv entorno
.\entorno\Scripts\Activate.ps1
```

### Windows CMD

```bat
python -m venv entorno
entorno\Scripts\activate.bat
```

### Linux o macOS

```bash
python3 -m venv entorno
source entorno/bin/activate
```

El entorno virtual está activo cuando el prompt comienza por `(entorno)`.

## 5. Instalar las dependencias

Con el entorno virtual activo:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 6. Arquitectura obligatoria de la carpeta `data`

Coloca los datos entregados exactamente en esta estructura:

```text
data/
└── wildchat_parquet_con_ids/
    ├── procesado_train-00000-of-00127.parquet
    ├── procesado_train-00001-of-00127.parquet
    ├── ...
    ├── procesado_train-00126-of-00127.parquet
    └── registro_rangos_ids.csv
```

Características de los datos:

- hay 127 archivos Parquet numerados de `00000` a `00126`;
- `registro_rangos_ids.csv` relaciona cada archivo con su intervalo de IDs;
- no uses otra ruta para los datos: la API está configurada para buscar
  `data/wildchat_parquet_con_ids`;
- no renombres los archivos ni muevas el CSV sin actualizar la configuración y los nombres del manifiesto.

El CSV debe incluir estas columnas:

| Columna | Descripción |
|---|---|
| `archivo_origen` | Nombre del archivo Parquet original |
| `archivo_destino` | Nombre del archivo procesado utilizado por la API |
| `total_filas` | Número de registros del archivo |
| `id_inicio` | Primer ID incluido |
| `id_fin` | Último ID incluido |

Comprueba los datos en Bash:

```bash
ls -la data/wildchat_parquet_con_ids
test -f data/wildchat_parquet_con_ids/registro_rangos_ids.csv
```

Comprueba los datos en Windows PowerShell:

```powershell
Get-ChildItem .\data\wildchat_parquet_con_ids
Test-Path .\data\wildchat_parquet_con_ids\registro_rangos_ids.csv
```

### Generar los datos procesados desde el repositorio

Si recibes los archivos originales sin IDs y están organizados en `data/wildchat_parquet`, puedes generar la carpeta final:

```bash
python trabajo_previo/creacion_ids.py
```

El script:

1. lee los archivos originales cuyo nombre contiene `chunk`;
2. les asigna IDs consecutivos;
3. escribe los Parquet procesados en `data/wildchat_parquet_con_ids`;
4. genera `registro_rangos_ids.csv`.

Este paso no es necesario si ya se ha recibido la carpeta `wildchat_parquet_con_ids` completa.

## 7. Configurar el `.env`

El `.env` entregado debe permanecer en la raíz del proyecto. La aplicación espera estas variables:

```dotenv
ADMIN_API_KEY=<clave-administrador>
EXTERNAL_API_KEY=<misma-clave-administrador>


- `ADMIN_API_KEY`: protege las operaciones administrativas de la API de datos;
- `EXTERNAL_API_KEY`: permite que el backend de visualización consulte la API de datos;

## 8. Ejecutar el proyecto

Necesitarás tres terminales. En todas activa primero el entorno virtual y cambia a la raíz del proyecto.

### Terminal 1: API de datos

```bash
python -m uvicorn api_externa_simulada.source:app --reload --port 8000
```

- API: `http://127.0.0.1:8000`
- Swagger: `http://127.0.0.1:8000/docs`
- Estado: `http://127.0.0.1:8000/health`

### Terminal 2: backend de visualización

```bash
python -m uvicorn visual_app.backend.server:app --reload --port 8001
```

- API: `http://127.0.0.1:8001`
- Swagger: `http://127.0.0.1:8001/docs`
- Estado: `http://127.0.0.1:8001/api/health`

# Estructura del proyecto

```text
Chat-Prevention/
├── .env
├── requirements.txt
├── README.md
├── api_externa_simulada/
│   ├── source.py
│   ├── schemas.py
│   ├── verifications.py
│   └── tests.py
├── data/
│   └── wildchat_parquet_con_ids/
├── procesado/
│   ├── conversion_vector.py
│   ├── embed.py
│   ├── clustering.py
│   ├── test_embed.py
│   └── test_clustering.py
├── trabajo_previo/
│   ├── checar.ipynb
│   ├── creacion_ids.py
│   └── read.md
└── visual_app/
    ├── backend/
    │   ├── server.py
    │   ├── motor_lectura.py
    │   ├── pipeline.py
    │   └── test_motor_lectura.py
    └── static/
        ├── index.html
        ├── chats.html
        ├── metricas.html
        ├── clusters.html
        ├── style.css
        └── js/
```

# API de datos

Comprobar el estado:

```bash
curl http://127.0.0.1:8000/health
```

Obtener una fila aleatoria:

```bash
curl "http://127.0.0.1:8000/v1/fila"
```

Obtener una fila por ID. Sustituye la clave por el valor de `ADMIN_API_KEY` del `.env`:

```bash
curl -H "X-API-Key: <ADMIN_API_KEY>" "http://127.0.0.1:8000/v1/fila?id=1"
```

Obtener una sección:

```bash
curl "http://127.0.0.1:8000/v1/seccion?offset=0"
```

Obtener una sección paginada por cursor:

```bash
curl "http://127.0.0.1:8000/v2/seccion?cursor=0&limit=20"
```

Puedes filtrar `v2/seccion` con `q`, `model`, `language`, `country`, `toxic` y `redacted`.

Obtener un chunk completo:

```bash
curl -H "X-API-Key: <ADMIN_API_KEY>" "http://127.0.0.1:8000/v1/chunk/1"
```

# API de visualización

Endpoints principales:

- `GET /api/health`
- `GET /api/filters`
- `GET /api/chats`
- `GET /api/chats/{record_id}`
- `GET /api/metrics`
- `GET /api/clusters?n_clusters=5`

Ejemplos:

```bash
curl "http://127.0.0.1:8001/api/chats?offset=0&limit=20"
curl "http://127.0.0.1:8001/api/metrics"
curl "http://127.0.0.1:8001/api/clusters?n_clusters=5"
```

# Procesamiento y embeddings

La carpeta `procesado` contiene:

- `conversion_vector.py`: convierte conversaciones al formato de prompts y respuestas;
- `embed.py`: genera embeddings con `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`;
- `clustering.py`: agrupa embeddings con KMeans y los representa mediante PCA.

La primera ejecución de embeddings puede tardar más porque descarga o carga el modelo.

# Pruebas

Pruebas de la API:

```bash
python -m unittest api_externa_simulada.tests
```

Pruebas del procesamiento:

```bash
python -m unittest procesado.test_embed procesado.test_clustering
```

Pruebas del cliente de lectura:

```bash
python -m unittest visual_app.backend.test_motor_lectura
```

Descubrir todas las pruebas:

```bash
python -m unittest discover -s . -p "test_*.py"
```

# Seguridad

- no publiques el `.env`;
- no añadas API Keys reales a ejemplos o commits;
- mantén fuera del control de versiones los datos que puedan contener conversaciones sensibles;
- utiliza claves diferentes en desarrollo y producción;
- valida el uso de los datos según las restricciones de la fuente.

# Solución de problemas

## `.env` no se carga

- comprueba que está en la raíz del proyecto;
- reinicia los tres servidores después de modificarlo;
- no añadas espacios alrededor de `=`.

## Falta `ADMIN_API_KEY`

La API de datos no arrancará si esta variable no existe. Comprueba el `.env` facilitado.

## No se encuentran los Parquet

Comprueba:

```text
data/wildchat_parquet_con_ids/registro_rangos_ids.csv
```

Los nombres de `archivo_destino` deben coincidir exactamente con los archivos Parquet existentes.

## La interfaz no se conecta

Comprueba en este orden:

1. la API de datos responde en `http://127.0.0.1:8000`;
2. el backend de visualización responde en `http://127.0.0.1:8001`;
3. `EXTERNAL_API_URL=http://127.0.0.1:8000`;
4. `EXTERNAL_API_KEY` coincide con `ADMIN_API_KEY`;
5. `VISUAL_APP_CORS_ORIGINS` permite `http://127.0.0.1:5500`.
