"""Sparse arama: BM25 (bm25s kütüphanesi) + Türkçe ön işleme."""
from __future__ import annotations

import json
from pathlib import Path

import bm25s
import numpy as np

from backend import config
from backend.retrieval.fingerprint import data_fingerprints, fingerprint
from backend.retrieval.text_tr import analyze

FINGERPRINT_FILE = "fingerprint.json"


class BM25Retriever:
    def __init__(self, chunk_ids: list[str], model: bm25s.BM25, stem_mode: str,
                 fingerprints: dict):
        self.chunk_ids = chunk_ids
        self.model = model
        self.stem_mode = stem_mode
        self.fingerprints = fingerprints

    @classmethod
    def build(cls, chunk_ids: list[str], texts: list[str], stem_mode: str = config.STEM_MODE,
              k1: float = config.BM25_K1, b: float = config.BM25_B) -> "BM25Retriever":
        fingerprints = data_fingerprints(chunk_ids, texts)
        tokens = [analyze(t, stem_mode) for t in texts]
        model = bm25s.BM25(k1=k1, b=b)
        model.index(tokens, show_progress=False)
        return cls(chunk_ids, model, stem_mode, fingerprints)

    def save(self, path: Path) -> None:
        self.model.save(str(path))
        (path / "meta.txt").write_text(self.stem_mode)
        (path / FINGERPRINT_FILE).write_text(json.dumps(self.fingerprints, indent=1))

    @classmethod
    def load(cls, path: Path, chunk_ids: list[str], texts: list[str] | None = None) -> "BM25Retriever":
        """ID'leri ve sırasını her zaman, `texts` verilirse metinleri de indeksle karşılaştırır."""
        fp_file = path / FINGERPRINT_FILE
        if not fp_file.exists():
            raise ValueError(f"{path}: parmak izi yok, indeksi yeniden oluşturun (backend.retrieval.build_bm25)")
        saved = json.loads(fp_file.read_text())
        if saved["ids_sha256"] != fingerprint(chunk_ids):
            raise ValueError(f"{path}: parça ID'leri veya sırası değişmiş, indeksi yeniden oluşturun")
        if texts is not None and saved != data_fingerprints(chunk_ids, texts):
            raise ValueError(f"{path}: parça metinleri değişmiş, indeksi yeniden oluşturun")
        model = bm25s.BM25.load(str(path))
        return cls(chunk_ids, model, (path / "meta.txt").read_text().strip(), saved)

    def search(self, query: str, k: int = config.CHUNK_DEPTH) -> list[tuple[str, float]]:
        if type(k) is not int or k < 0:
            raise ValueError("k negatif olmayan bir tam sayı olmalı")
        if k == 0:
            return []
        vocab = self.model.vocab_dict
        q = [t for t in analyze(query, self.stem_mode) if t in vocab]
        if not q:
            return []
        scores = self.model.get_scores(q)
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [(self.chunk_ids[i], float(scores[i])) for i in top if scores[i] > 0]
