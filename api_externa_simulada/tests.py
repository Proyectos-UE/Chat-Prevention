import importlib
import os
import unittest

from fastapi.testclient import TestClient


class TestSourceAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["ADMIN_API_KEY"] = "test-admin" # Llamarlo como lo llamaste en el .env

        import api_externa_simulada.source as source
        cls.app_module = importlib.reload(source)
        cls.client = TestClient(cls.app_module.app)

    # /health
    def test_health_ok(self):
        response = self.client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    # /v1/fila
    def test_get_fila_without_id_returns_record(self):
        response = self.client.get("/v1/fila")
        assert response.status_code == 200
        assert "id" in response.json()

    def test_get_fila_with_id_requires_admin(self):
        response = self.client.get("/v1/fila?id=1")
        assert response.status_code == 401

    def test_get_fila_with_id_rejects_incorrect_api_key(self):
        response = self.client.get(
            "/v1/fila?id=1", headers={"X-API-Key": "incorrect-key"}
        )
        assert response.status_code == 401

    def test_get_fila_with_malformed_id_returns_422(self):
        response = self.client.get("/v1/fila?id=not-an-integer")
        assert response.status_code == 422

    def test_get_fila_invalid_id_returns_400(self):
        response = self.client.get(
            "/v1/fila?id=0", headers={"X-API-Key": "test-admin"}
            )
        assert response.status_code == 400

    # /v1/seccion
    def test_get_seccion_returns_rows(self):
        response = self.client.get("/v1/seccion")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_get_seccion_without_admin_filters_unsafe_records(self):
        response = self.client.get("/v1/seccion")
        assert response.status_code == 200
        records = response.json()
        assert isinstance(records, list)
        assert len(records) > 0
        for record in records:
            assert record.get("toxic") is False
            assert record.get("redacted") is False

    def test_get_seccion_with_admin_returns_all_rows(self):
        response = self.client.get(
            "/v1/seccion", headers={"X-API-Key": "test-admin"}
        )
        assert response.status_code == 200
        records = response.json()
        assert isinstance(records, list)
        has_unsafe = any(
            record.get("toxic") or record.get("redacted") for record in records
        )
        assert has_unsafe == True

    def test_get_seccion_negative_offset_returns_400(self):
        response = self.client.get("/v1/seccion?offset=-1")
        assert response.status_code == 400

    # /v1/chunk/{chunk_id}
    def test_get_chunk_requires_admin(self):
        response = self.client.get("/v1/chunk/1")
        assert response.status_code == 401

    def test_get_chunk_rejects_incorrect_api_key(self):
        response = self.client.get(
            "/v1/chunk/1", headers={"X-API-Key": "incorrect-key"}
        )
        assert response.status_code == 401

    def test_get_chunk_with_malformed_id_returns_422(self):
        response = self.client.get("/v1/chunk/not-an-integer")
        assert response.status_code == 422

    # Falla si los chunks no estan particionarios pequeños, puede fallar se arreglara luego
    def test_get_chunk_returns_rows_for_admin(self):
        response = self.client.get(
            "/v1/chunk/1", headers={"X-API-Key": "test-admin"}
        )
        assert response.status_code == 200
        records = response.json()
        assert isinstance(records, list)

    def test_get_chunk_missing_returns_404(self):
        response = self.client.get(
            "/v1/chunk/999", headers={"X-API-Key": "test-admin"}
        )
        assert response.status_code == 404

if __name__ == "__main__":
    unittest.main()
