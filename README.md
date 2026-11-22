# CP — Chat Prevention API

API REST desarrollada con **FastAPI** para consultar registros de conversaciones almacenados en archivos Parquet.

La API permite consultar registros individuales, obtener secciones de datos y recuperar chunks completos. Determinadas operaciones requieren autenticación mediante API Key.

## Tecnologías utilizadas

- **Python:** lenguaje de programación.
- **FastAPI:** desarrollo de la API REST.
- **Uvicorn:** servidor para ejecutar la API.
- **Polars:** lectura y procesamiento de archivos Parquet.
- **Pydantic:** validación de los datos y de las respuestas.
- **python-dotenv:** gestión de variables de entorno.
- **Requests:** realización de peticiones HTTP desde Python.
- **Pytest:** ejecución de pruebas automatizadas, si está incluido en el proyecto.

## Estructura del proyecto

La estructura siguiente es orientativa y debe ajustarse a los archivos reales del repositorio.

```text
CP/
├── source.py
├── schemas.py
├── verifications.py
├── requirements.txt
├── .env
├── .gitignore
├── readme.md
├── trabajo_previo/
│   └── checar.ipynb
│   └── creacion_ids.py
│   └── readme.py


## Requisitos previos

- Python instalado en el equipo.
- Git para clonar el repositorio.
- Los datos Parquet generados por el proceso de ingesta.
- Una API Key válida para los endpoints protegidos.

## Instalación y configuración local

### 1. Clonar el repositorio

```bash
git clone <URL_DEL_REPOSITORIO>
cd CP
```

### 2. Crear el entorno virtual

En Windows:

```bash
python -m venv entorno
entorno\Scripts\activate
```

En PowerShell:

```powershell
.\entorno\Scripts\Activate.ps1
```

En Linux o macOS:

```bash
python3 -m venv entorno
source entorno/bin/activate
```

### 3. Instalar las dependencias

```bash
python -m pip install -r requirements.txt
```

### 4. Configurar las variables de entorno

Crea el archivo `.env` en la raíz del proyecto si la aplicación utiliza este mecanismo de configuración.

Incluye las variables de autenticación y las rutas de datos que espera el código de la API. Por ejemplo, si la aplicación utiliza `ADMIN_API_KEY`:

```dotenv
ADMIN_API_KEY=tu_clave_local
```

No publiques claves reales en el repositorio. El archivo `.env` debe estar incluido en `.gitignore`.

La ruta de los archivos Parquet debe coincidir con la configuración utilizada por la aplicación (`DATA_ROOT` y `parquet_path`, según la implementación actual).

## Proceso de ingesta de datos

La API utiliza archivos Parquet como fuente de datos. Antes de iniciar las consultas, es necesario generar o disponer de los archivos procesados.

El proceso de ingesta debe documentar las siguientes etapas:

1. **Obtención de los datos originales:** indicar su procedencia y cómo descargarlos o acceder a ellos.
2. **Preparación del entorno de ingesta:** instalar las dependencias y herramientas necesarias.
3. **Transformación de los datos:** documentar las operaciones de limpieza, transformación y validación realizadas.
4. **Generación de los archivos Parquet:** especificar el comando que ejecuta el proceso y el directorio de salida.
5. **División en chunks:** documentar cómo se generan los archivos `procesado_train_chunk_001.parquet`, `procesado_train_chunk_002.parquet`, etc., si el proceso utiliza esta estructura.
6. **Verificación:** comprobar que los archivos se han generado correctamente y que la API puede leerlos.

### Reproducir la ingesta

```bash
# Ejecutar desde la raíz del repositorio.
# Sustituir por el comando real del proceso de ingesta.
python <script_de_ingesta>.py
```

**Importante:** el comando anterior es una plantilla. Para que el proceso sea reproducible, deben indicarse el script real, sus argumentos, la ubicación de los datos de entrada, las dependencias y el directorio final de salida.

Antes de arrancar la API, verifica que los archivos Parquet esperados existen en la ruta configurada.

## Ejecución de la API

Desde la raíz del proyecto y con el entorno virtual activado:

```bash
uvicorn source:app --reload
```

Este comando supone que el archivo principal se llama `API.py` y que la instancia de FastAPI se llama `app`.

Por defecto, la API estará disponible en:

- Base URL: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Endpoints disponibles

### 1. Comprobar el estado de la API

`GET /health`

Comprueba si la API está operativa. No requiere autenticación según la implementación mostrada.

Ejemplo:

```bash
curl http://127.0.0.1:8000/health
```

Respuesta esperada:

```json
{
  "status": "ok"
}
```

### 2. Obtener un registro individual o una fila general

`GET /v1/fila`

Este endpoint tiene dos comportamientos:

- **Sin `id`:** devuelve una fila general o aleatoria, sin exigir API Key.
- **Con `id`:** consulta un registro específico y exige autenticación.

Ejemplo de consulta general:

```bash
curl http://127.0.0.1:8000/v1/fila
```

Ejemplo de consulta por ID:

```bash
curl -H "X-API-Key: TU_CLAVE" \
  "http://127.0.0.1:8000/v1/fila?id=1"
```

El identificador admitido debe encontrarse entre 1 y 990372.

### 3. Obtener una sección de registros

`GET /v1/seccion`

Devuelve una sección de 20 registros a partir de la posición indicada mediante `offset`. Si no se especifica, se utiliza el valor 0.

Ejemplo:

```bash
curl "http://127.0.0.1:8000/v1/seccion?offset=0"
```

Ejemplo con otro desplazamiento:

```bash
curl "http://127.0.0.1:8000/v1/seccion?offset=20"
```

El parámetro `offset` no puede ser negativo ni superior a 990372. La petición no exige una API Key, aunque una clave válida puede influir en la información devuelta según los permisos del usuario.

### 4. Obtener un chunk completo

`GET /v1/chunk/{chunk_id}`

Devuelve todos los registros del chunk solicitado. Requiere autenticación mediante API Key.

Ejemplo:

```bash
curl -H "X-API-Key: TU_CLAVE" \
  http://127.0.0.1:8000/v1/chunk/1
```

La API busca un archivo con el patrón `procesado_train_chunk_NNN.parquet`, donde `NNN` es el identificador con tres cifras.

Por ejemplo:

```text
procesado_train_chunk_001.parquet
```

El identificador debe ser un entero positivo. Si el chunk no existe, la API devuelve un error 404.

## Autenticación

Los endpoints protegidos reciben la clave a través de la cabecera HTTP `X-API-Key`.

Ejemplo:

```http
X-API-Key: TU_CLAVE
```

Las claves deben configurarse de forma segura y no incluirse directamente en el código fuente ni en ejemplos con credenciales reales.

## Validación y errores

La API contempla, entre otros, los siguientes casos:

| Código HTTP | Significado |
|---|---|
| 200 | Petición correcta |
| 400 | Parámetros o identificadores no válidos |
| 401 | Falta la API Key o es incorrecta en una operación protegida. |
| 403 | No se puede leer un archivo del chunk por falta de permisos; se devuelve en `GET /v1/chunk/{chunk_id}`. |
| 404 | Recurso o chunk no encontrado |
| 422 | Entrada malformada o incompatible con el tipo esperado, por ejemplo un ID no entero. |
| 500 | Error de configuración o fallo interno |
| 503 | Almacenamiento no disponible |

El 401 se devuelve para una clave ausente o inválida en los endpoints que exigen autenticación. El 422 corresponde a errores de validación de FastAPI antes de ejecutar el endpoint. El 403 es distinto: indica que la autenticación ya pasó, pero el servidor no tiene permiso para leer el archivo del chunk.

## Pruebas manuales

Se recomienda comprobar, como mínimo:

- Que `/health` devuelve un estado correcto.
- Que `/v1/fila` devuelve un registro sin especificar un ID.
- Que `/v1/fila?id=1` funciona con una clave válida.
- Que `/v1/fila?id=0` devuelve un error de validación.
- Que `/v1/seccion?offset=0` devuelve una lista de registros.
- Que `/v1/seccion?offset=-1` devuelve un error.
- Que `/v1/chunk/1` funciona con una clave autorizada.
- Que las peticiones protegidas rechazan las credenciales ausentes o incorrectas.
- Que la API responde correctamente cuando falta un archivo Parquet o un chunk.

## Seguridad

- No subir el archivo `.env` al repositorio.
- No publicar API Keys reales.
- Validar las entradas recibidas por la API.
- Mantener los datos fuente fuera del control de versiones si contienen información sensible.
- Utilizar credenciales de prueba para las pruebas automatizadas.

## Pruebas automatizadas

Desde la raíz del repositorio, ejecuta las pruebas con:

```bash
python -m unittest api_externa_simulada.tests
```

La suite comprueba, entre otros casos, que una API Key incorrecta en un endpoint protegido devuelve 401, que los IDs malformados devuelven 422 y que los errores de rango devuelven 400. El 403 documentado corresponde a la falta de permisos de lectura de un archivo de chunk.