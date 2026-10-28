# CP — Test Suite

## Objetivo

Esta rama contiene las pruebas de validación de la API de Chat Prevention (CP).

Su finalidad es verificar que los endpoints responden correctamente ante peticiones válidas, entradas inválidas y solicitudes sin autorización.

Las pruebas deben permitir detectar errores de funcionamiento, validación de parámetros, lectura de datos y control de acceso.

## Requisitos previos

- Python instalado.
- El repositorio CP clonado.
- Las dependencias definidas en `requirements.txt`.
- Los archivos Parquet de prueba o fixtures necesarios.
- Una configuración de autenticación específica para pruebas.

## Preparación del entorno

Desde la raíz del repositorio:

```bash
python -m venv entorno
entorno\Scripts\activate
python -m pip install -r requirements.txt
```

Si `pytest` no está incluido en las dependencias, instálalo:

```bash
python -m pip install pytest
```

Para realizar pruebas HTTP desde Python, también debe estar disponible `requests` si las pruebas lo utilizan.

## Configuración de pruebas

Configura las variables de entorno necesarias y prepara los datos que requieren los endpoints.

Se recomienda utilizar archivos Parquet pequeños y datos de prueba controlados para que los resultados sean reproducibles.

Las claves utilizadas en las pruebas deben ser ficticias o específicas del entorno de pruebas.

No se deben utilizar credenciales de producción.

## Ejecutar las pruebas

Si el proyecto utiliza `pytest` y las pruebas están ubicadas en el directorio `tests/`:

```bash
python -m pytest
```

Para mostrar el detalle de cada prueba:

```bash
python -m pytest -v
```

Para ejecutar un archivo concreto:

```bash
python -m pytest tests/test_api.py -v
```

Los comandos anteriores presuponen que existe `tests/test_api.py`. Deben adaptarse al nombre real de los archivos de prueba.

## Casos de prueba

### 1. Casos correctos

| Endpoint | Prueba | Resultado esperado |
|---|---|---|
| `GET /health` | Comprobar el estado | HTTP 200 y `status: ok` |
| `GET /v1/fila` | Solicitar una fila general | HTTP 200 |
| `GET /v1/fila?id=1` | Consultar un ID válido con clave autorizada | HTTP 200 |
| `GET /v1/seccion?offset=0` | Consultar una sección válida | HTTP 200 y una lista de registros |
| `GET /v1/chunk/1` | Consultar un chunk existente con clave autorizada | HTTP 200 |

Los casos que leen datos necesitan disponer de los archivos Parquet correspondientes.

### 2. Casos inválidos

| Endpoint | Entrada | Resultado esperado |
|---|---|---|
| `GET /v1/fila?id=0` | ID inferior al mínimo | HTTP 400 |
| `GET /v1/fila?id=990373` | ID superior al máximo | HTTP 400 |
| `GET /v1/seccion?offset=-1` | Offset negativo | HTTP 400 |
| `GET /v1/seccion?offset=990373` | Offset superior al máximo | HTTP 400 |
| `GET /v1/chunk/0` | Identificador no positivo | HTTP 400 |
| `GET /v1/chunk/999` | Chunk inexistente | HTTP 404, si no existe ese archivo |

### 3. Casos de acceso no autorizado

| Endpoint | Prueba | Resultado esperado |
|---|---|---|
| `GET /v1/fila?id=1` | Sin API Key | Petición rechazada |
| `GET /v1/fila?id=1` | API Key incorrecta | Petición rechazada |
| `GET /v1/chunk/1` | Sin API Key | Petición rechazada |
| `GET /v1/chunk/1` | API Key incorrecta | Petición rechazada |

El código HTTP concreto de los casos de autenticación debe comprobarse con la implementación real de `require_key()` y `check_es_admin()`.

**Importante:** `/v1/seccion` y `/v1/fila` sin `id` son endpoints públicos según el código actual. No deben considerarse fallos de seguridad por aceptar peticiones sin clave.

## Ejemplos de peticiones HTTP

Con la API ejecutándose en local:

```bash
curl http://127.0.0.1:8000/health
```

Consulta protegida:

```bash
curl -H "X-API-Key: CLAVE_DE_PRUEBA" \
  "http://127.0.0.1:8000/v1/fila?id=1"
```

Consulta sin autenticación para comprobar el rechazo:

```bash
curl -i "http://127.0.0.1:8000/v1/fila?id=1"
```

La respuesta de esta última petición debe ser un error de autenticación, no un registro.

## Criterios de aceptación

Las pruebas se considerarán satisfactorias cuando:

1. Los endpoints públicos respondan correctamente.
2. Las consultas con parámetros válidos devuelvan la estructura de datos esperada.
3. Los parámetros fuera de rango sean rechazados.
4. Las rutas protegidas rechacen las claves ausentes o inválidas.
5. Los chunks inexistentes produzcan el error correspondiente.
6. La API gestione adecuadamente los errores de acceso a los archivos Parquet.

## Limitaciones conocidas

Los resultados de las pruebas dependen de la configuración de la API, de las claves utilizadas y de la disponibilidad de los archivos de datos.

La documentación de cada prueba debe reflejar el comportamiento observado y no únicamente el esperado.

## Cómo contribuir

Antes de integrar cambios en la rama principal:

- Ejecutar la batería de pruebas.
- Revisar los errores de validación y autenticación.
- Confirmar que los endpoints existentes mantienen su comportamiento.
- No incluir claves, datos sensibles ni archivos locales innecesarios en los commits.
