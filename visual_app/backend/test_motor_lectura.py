import unittest

import httpx

from visual_app.backend.motor_lectura import MotorLectura
from visual_app.backend.pipeline import Pipeline


def _record(record_id: int, content: str, toxic: bool = False) -> dict:
    return {
        "id": record_id,
        "conversation": [{"role": "user", "content": content}],
        "model": "test-model",
        "language": "es",
        "country": "ES",
        "turn": 1,
        "toxic": toxic,
        "redacted": False,
    }


class MotorLecturaTests(unittest.TestCase):
    def setUp(self) -> None:
        # Simula dos páginas del contrato externo sin hacer llamadas de red.
        pages = {
            None: {
                "items": [_record(1, "hola"), _record(2, "contenido útil")],
                "next_cursor": 2,
                "has_more": True,
            },
            2: {
                "items": [_record(3, "contenido de prueba", toxic=True)],
                "next_cursor": None,
                "has_more": False,
            },
        }

        def handler(request: httpx.Request) -> httpx.Response:
            cursor = request.url.params.get("cursor")
            return httpx.Response(200, json=pages[int(cursor) if cursor else None])

        self.motor = MotorLectura(base_url="http://external.test", page_size=2)
        self.motor._client.close()
        self.motor._client = httpx.Client(transport=httpx.MockTransport(handler))

    def tearDown(self) -> None:
        self.motor.close()

    def test_paginates_and_filters_by_text_and_flags(self) -> None:
        page = self.motor.get_page(q="contenido", toxic=True, limit=1)

        self.assertEqual([record["id"] for record in page["items"]], [3])
        self.assertFalse(page["has_more"])
        self.assertEqual(page["total"], 1)
        self.assertTrue(page["complete"])

    def test_filter_options_are_indexed_from_loaded_records(self) -> None:
        self.motor.get_page(limit=1)

        options = self.motor.get_filter_options()

        self.assertEqual(options["model"], ["test-model"])
        self.assertEqual(options["language"], ["es"])


class PipelineTests(unittest.TestCase):
    def test_metrics_include_counts_and_groupings(self) -> None:
        records = [_record(1, "hola"), _record(2, "adiós", toxic=True)]

        metrics = Pipeline().metrics(records, complete=True)

        self.assertEqual(metrics["sample_count"], 2)
        self.assertEqual(metrics["toxic_count"], 1)
        self.assertEqual(metrics["average_turns"], 1)
        self.assertEqual(metrics["by_language"], [{"label": "es", "count": 2}])
        self.assertTrue(metrics["complete"])


if __name__ == "__main__":
    unittest.main()
