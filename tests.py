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
        response = self.client.get("/v1/seccion")
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.json(), list)

    def test_get_seccion_without_admin_filters_unsafe_records(self):
        response = self.client.get("/v1/seccion")
        self.assertEqual(response.status_code, 200)
        records = response.json()
        self.assertIsInstance(records, list)
        self.assertTrue(len(records) > 0)
        for record in records:
            self.assertFalse(record.get("toxic"))
            self.assertFalse(record.get("redacted"))

    def test_get_seccion_with_admin_returns_all_rows(self):
        response = self.client.get(
            "/v1/seccion", headers={"X-API-Key": "test-admin"}
        )
        self.assertEqual(response.status_code, 200)
        records = response.json()
        self.assertIsInstance(records, list)
        has_unsafe = any(
            record.get("toxic") or record.get("redacted") for record in records
        )
        self.assertTrue(has_unsafe)

    def test_get_seccion_negative_offset_returns_400(self):
        response = self.client.get("/v1/seccion?offset=-1")
        self.assertEqual(response.status_code, 400)

    # /v1/chunk/{chunk_id}
    def test_get_chunk_requires_admin(self):
        response = self.client.get("/v1/chunk/1")
        self.assertEqual(response.status_code, 401)

    def test_get_chunk_returns_rows_for_admin(self):
        response = self.client.get(
            "/v1/chunk/1", headers={"X-API-Key": "test-admin"}
        )
        self.assertEqual(response.status_code, 200)
        records = response.json()
        self.assertIsInstance(records, list)

    def test_get_chunk_missing_returns_404(self):
        response = self.client.get(
            "/v1/chunk/999", headers={"X-API-Key": "test-admin"}
        )
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
