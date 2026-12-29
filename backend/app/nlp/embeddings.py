"""Sentence embeddings. Optional: without the model, semantic matching is reported as
unavailable and the other signals carry its weight."""

import logging
import threading
from collections import OrderedDict

import numpy as np

from app.nlp import resources

logger = logging.getLogger("resumeranker.nlp")


class Embedder:
    _CACHE_SIZE = 20_000

    def __init__(self) -> None:
        self._failed = False
        self._lock = threading.Lock()
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()

    @property
    def available(self) -> bool:
        return not self._failed and (resources.embedding_dir() / "config.json").exists()

    def encode(self, texts: list[str]) -> np.ndarray | None:
        """Unit-length vectors, one row per text, or None when embeddings are unavailable."""
        if not self.available:
            return None
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        with self._lock:
            missing = list(dict.fromkeys(t for t in texts if t not in self._cache))
            if missing:
                try:
                    vectors = resources.embedding_model().encode(
                        missing, batch_size=32, normalize_embeddings=True,
                        show_progress_bar=False, convert_to_numpy=True,
                    )
                except Exception:
                    logger.exception("Embedding model failed; semantic matching is disabled")
                    self._failed = True
                    return None
                # Rounded so that a vector read back from the database compares equal.
                self._cache.update(zip(missing, np.round(vectors.astype(np.float32), 6), strict=True))
            result = np.stack([self._cache[t] for t in texts])
            while len(self._cache) > self._CACHE_SIZE:
                self._cache.popitem(last=False)
            return result


embedder = Embedder()
