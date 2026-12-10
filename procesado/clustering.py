"""Agrupa embeddings y prepara una visualización 2D para la aplicación."""

import matplotlib

# Los servidores web no tienen bucle de Tkinter. Usar Agg evita crear ventanas
# o recursos gráficos asociados al hilo principal de Tk.
matplotlib.use("Agg", force=True)

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import ArrayLike
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA

__all__ = ["visualize_clusters"]


def visualize_clusters(
    embeddings: ArrayLike,
    n_clusters: int = 5,
) -> tuple[Figure, np.ndarray]:
    """Agrupa embeddings y devuelve la figura PCA y la etiqueta de cada fila."""
    vectors = np.asarray(embeddings, dtype=np.float64)
    if vectors.ndim != 2:
        raise ValueError("embeddings debe ser una matriz bidimensional.")
    if vectors.shape[0] < 2 or vectors.shape[1] < 2:
        raise ValueError("Se necesitan al menos dos filas y dos dimensiones.")
    if not np.isfinite(vectors).all():
        raise ValueError("embeddings no puede contener valores NaN o infinitos.")
    if not isinstance(n_clusters, int) or isinstance(n_clusters, bool):
        raise TypeError("n_clusters debe ser un entero.")
    if not 1 <= n_clusters <= vectors.shape[0]:
        raise ValueError("n_clusters debe estar entre 1 y el número de filas.")

    # Normaliza los vectores para que la distancia euclídea refleje mejor el coseno.
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if np.any(norms == 0):
        raise ValueError("Los embeddings no pueden ser vectores nulos.")
    normalized = vectors / norms

    # Calcula los grupos en el espacio original y reduce a 2D solo para dibujar.
    labels = KMeans(n_clusters=n_clusters, random_state=42, n_init=10).fit_predict(
        normalized
    )
    points = PCA(n_components=2).fit_transform(normalized)

    figure = Figure(figsize=(8, 6))
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_subplot(111)
    scatter = axes.scatter(
        points[:, 0],
        points[:, 1],
        c=labels,
        cmap="tab10",
        alpha=0.8,
    )
    axes.set_title("Agrupación de embeddings")
    axes.set_xlabel("Componente principal 1")
    axes.set_ylabel("Componente principal 2")
    axes.legend(*scatter.legend_elements(), title="Grupo")
    canvas.draw()

    return figure, labels