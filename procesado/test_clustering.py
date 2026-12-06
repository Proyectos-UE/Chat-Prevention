import unittest

import matplotlib.pyplot as plt
import numpy as np

from procesado.clustering import visualize_clusters


class ClusteringTests(unittest.TestCase):
    def test_returns_figure_and_one_label_per_embedding(self) -> None:
        embeddings = np.array(
            [
                [1.0, 0.1, 0.0],
                [0.9, 0.2, 0.0],
                [0.0, 1.0, 0.1],
                [0.1, 0.9, 0.2],
            ]
        )

        figure, labels = visualize_clusters(embeddings, n_clusters=2)

        self.assertEqual(labels.shape, (4,))
        self.assertEqual(set(labels), {0, 1})
        plt.close(figure)

    def test_rejects_non_matrix_embeddings(self) -> None:
        with self.assertRaisesRegex(ValueError, "bidimensional"):
            visualize_clusters([0.1, 0.2, 0.3])

    def test_rejects_more_clusters_than_embeddings(self) -> None:
        embeddings = np.array([[1.0, 0.0], [0.0, 1.0]])

        with self.assertRaisesRegex(ValueError, "n_clusters"):
            visualize_clusters(embeddings, n_clusters=3)


if __name__ == "__main__":
    unittest.main()
