import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import numpy as np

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

    def test_identical_selection_reuses_results(self):
        page1 = self.motor.get_page(q="contenido", toxic=True, limit=1)
        self.assertEqual([record["id"] for record in page1["items"]], [3])

        with patch.object(self.motor, "_fetch_next_page") as mock_fetch:
            page2 = self.motor.get_page(q="contenido", toxic=True, limit=1)

        mock_fetch.assert_not_called()
        self.assertEqual([record["id"] for record in page2["items"]], [3])

    def test_first_model_filter_does_not_filter_missing_column(self) -> None:
        page = self.motor.get_page(model="test-model", limit=20)

        self.assertEqual([record["id"] for record in page["items"]], [1, 2, 3])


class PipelineTests(unittest.TestCase):
    def test_metrics_include_counts_and_groupings(self) -> None:
        records = [_record(1, "hola"), _record(2, "adiós", toxic=True)]

        metrics = Pipeline().metrics(records, complete=True)

        self.assertEqual(metrics["sample_count"], 2)
        self.assertEqual(metrics["toxic_count"], 1)
        self.assertEqual(metrics["average_turns"], 1)
        self.assertEqual(metrics["by_language"], [{"label": "es", "count": 2}])
        self.assertTrue(metrics["complete"])

    def test_cluster_result_is_cached_for_same_sample(self) -> None:
        records = [_record(1, "hola"), _record(2, "adiós")]
        scatter = SimpleNamespace(collections=[SimpleNamespace(get_offsets=lambda: np.array([[0.1, 0.2], [0.3, 0.4]]))])
        figure = SimpleNamespace(axes=[scatter], clear=lambda: None)
        pipeline = Pipeline()

        with (
            patch.object(pipeline, "_embedding", return_value=[0.1, 0.2]),
            patch("procesado.clustering.visualize_clusters", return_value=(figure, np.array([0, 1]))) as visualize,
        ):
            first = pipeline.cluster(records, n_clusters=2)
            second = pipeline.cluster(records, n_clusters=2)

        self.assertEqual(first, second)
        visualize.assert_called_once()


if __name__ == "__main__":
    unittest.main()
