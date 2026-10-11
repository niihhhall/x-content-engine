"""Local text embeddings with fastembed (no API key). The model downloads on first use."""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from ..config import load_settings


@lru_cache(maxsize=2)
def _model(name: str):
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=name)


def embed(texts: list[str], model_name: str | None = None) -> list[np.ndarray]:
    name = model_name or load_settings()["voice"]["embedding_model"]
    return [np.asarray(v, dtype=np.float32) for v in _model(name).embed(texts)]
