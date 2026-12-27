"""Cross-encoder relevance scores for query-passage pairs."""
from __future__ import annotations

from threading import Lock
from typing import Any
import numpy as np

from .. import config

DEFAULT_MODEL = config.RERANK_MODEL


class CrossEncoderReranker:
    def __init__(self, model_name: str = DEFAULT_MODEL, *,
                 device: str | None = None, revision: str | None = None,
                 batch_size: int = 16, model: Any = None):
        if type(batch_size) is not int or batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if model is None:
            from sentence_transformers import CrossEncoder
            kwargs = {"max_length": 512}
            if device is not None:
                kwargs["device"] = device
            if revision is not None:
                kwargs["revision"] = revision
            model = CrossEncoder(model_name, **kwargs)
        self.model = model
        self.model_name = model_name
        self.revision = revision
        self.batch_size = batch_size
        self._lock = Lock()

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty")
        if any(not isinstance(p, str) or not p.strip() for p in passages):
            raise ValueError("passages must be non-empty strings")
        if not passages:
            return []
        with self._lock:
            raw = self.model.predict([(query, p) for p in passages],
                                     batch_size=self.batch_size,
                                     show_progress_bar=False, convert_to_numpy=True)
        scores = np.asarray(raw, dtype=float)
        if scores.shape == (len(passages), 1):
            scores = scores[:, 0]
        if scores.shape != (len(passages),) or not np.isfinite(scores).all():
            raise ValueError("cross-encoder must return one finite score per passage")
        return scores.tolist()
