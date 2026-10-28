import importlib
import os
import unittest

from fastapi.testclient import TestClient


class TestSourceAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["ADMIN_API_KEY"] = "test-admin"

        import source
        cls.app_module = importlib.reload(source)
        cls.client = TestClient(cls.app_module.app)

    # /health
    def test_health_ok(self):
        # TODO: hacer GET /health
        # TODO: comprobar que devuelve 200
        # TODO: comprobar que el cuerpo es {"status": "ok"}
        pass

    # /v1/fila
    def test_get_fila_without_id_returns_record(self):
        # TODO: hacer GET /v1/fila
        # TODO: comprobar que devuelve 200
        # TODO: comprobar que el JSON tiene al menos "id"
        pass

    def test_get_fila_with_id_requires_admin(self):
        # TODO: hacer GET /v1/fila?id=1 sin cabecera X-API-Key
        # TODO: comprobar que devuelve 401
        pass

    def test_get_fila_invalid_id_returns_400(self):
        # TODO: hacer GET /v1/fila?id=0 con X-API-Key válido
        # TODO: comprobar que devuelve 400
        pass

    # /v1/seccion
    def test_get_seccion_returns_rows(self):
        # TODO: hacer GET /v1/seccion
        # TODO: comprobar que devuelve 200
        # TODO: comprobar que el resultado es una lista
        pass

    def test_get_seccion_without_admin_filters_unsafe_records(self):
        # TODO: hacer GET /v1/seccion sin clave
        # TODO: comprobar que devuelve 200
        # TODO: comprobar que solo aparecen registros con toxic == False y redacted == False
        pass

    def test_get_seccion_with_admin_returns_all_rows(self):
        # TODO: hacer GET /v1/seccion con X-API-Key válido
        # TODO: comprobar que devuelve 200
        # TODO: comprobar que incluye registros que no son seguros
        pass

    def test_get_seccion_negative_offset_returns_400(self):
        # TODO: hacer GET /v1/seccion?offset=-1
        # TODO: comprobar que devuelve 400
        pass

    # /v1/chunk/{chunk_id}
    def test_get_chunk_requires_admin(self):
        # TODO: hacer GET /v1/chunk/1 sin cabecera X-API-Key
        # TODO: comprobar que devuelve 401
        pass

    def test_get_chunk_returns_rows_for_admin(self):
        # TODO: hacer GET /v1/chunk/1 con X-API-Key válido
        # TODO: comprobar que devuelve 200
        # TODO: comprobar que el resultado es una lista
        pass

    def test_get_chunk_missing_returns_404(self):
        # TODO: hacer GET /v1/chunk/999 con X-API-Key válido
        # TODO: comprobar que devuelve 404
        pass


if __name__ == "__main__":
    unittest.main()
