import unittest
from unittest.mock import patch

import polars as pl

from procesado.embed import (
    _cached_embedding,
    _load_model,
    clear_embedding_cache,
    embed_row,
    embed_section,
)


class FakeModel:
    def __init__(self) -> None:
        self.encoded_texts: list[str] = []

    def encode(self, text: str, *, convert_to_numpy: bool) -> list[float]:
        self.encoded_texts.append(text)
        return [0.1, 0.2]


class EmbedTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_embedding_cache()
        self.model = FakeModel()
        self.model_patch = patch("procesado.embed._load_model", return_value=self.model)
        self.model_patch.start()
        _cached_embedding.cache_clear()

    def tearDown(self) -> None:
        self.model_patch.stop()
        _cached_embedding.cache_clear()
        _load_model.cache_clear()

    def test_section_embedding_is_cached(self) -> None:
        self.assertEqual(embed_section("texto"), [0.1, 0.2])
        self.assertEqual(embed_section("texto"), [0.1, 0.2])
        self.assertEqual(self.model.encoded_texts, ["texto"])

    def test_raw_row_uses_conversion_vector_fields(self) -> None:
        row = {
            "conversation": [
                {"role": "user", "content": "Hola"},
                {"role": "assistant", "content": "Qué tal"},
            ],
            "openai_moderation": [{"flagged": False}],
            "detoxify_moderation": [{}],
            "hashed_ip": "hash",
            "header": "header",
            "state": "state",
            "id": 1,
            "turn": 1,
            "model": "model",
            "language": "es",
            "country": "ES",
        }

        self.assertEqual(embed_row(row), [0.1, 0.2])
        self.assertEqual(
            self.model.encoded_texts,
            ["user: Hola\nassistant: Qué tal"],
        )

    def test_converted_dataframe_row_can_be_embedded(self) -> None:
        row = pl.DataFrame({"prompts": [["Hola"]], "responses": [["Qué tal"]]})

        self.assertEqual(embed_row(row), [0.1, 0.2])
        self.assertEqual(
            self.model.encoded_texts,
            ["user: Hola\nassistant: Qué tal"],
        )


if __name__ == "__main__":
    unittest.main()
