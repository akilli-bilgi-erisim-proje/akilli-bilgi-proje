"""E5 + exact FAISS cosine search over the shared ordered chunks.

The encoder and FAISS module can be injected for isolated adapter tests.
Normal use imports sentence-transformers and faiss, with no fallback model.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np

from .. import config

DEFAULT_MODEL = config.EMBED_MODEL
HASH_SCHEME = "ordered-json-utf8-lf-v1"


def _validate_chunks(chunk_ids: list[str], texts: list[str]) -> None:
    if not chunk_ids or len(chunk_ids) != len(texts):
        raise ValueError("non-empty and equally sized chunk IDs and texts required")
    for value in chunk_ids + texts:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("chunk IDs and texts must be non-empty strings")
    if len(set(chunk_ids)) != len(chunk_ids):
        raise ValueError("duplicate chunk IDs")


def corpus_fingerprint(chunk_ids: list[str], texts: list[str]) -> str:
    """Hash ordered IDs AND their exact text, not only number of chunks."""
    _validate_chunks(chunk_ids, texts)
    h = hashlib.sha256()
    for chunk_id, text in zip(chunk_ids, texts):
        h.update((json.dumps([chunk_id, text], ensure_ascii=False) + "\n").encode("utf-8"))
    return h.hexdigest()


def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _encode(encoder: Any, inputs: list[str], batch_size: int) -> np.ndarray:
    vectors = np.asarray(encoder.encode(
        inputs, batch_size=batch_size, normalize_embeddings=True,
        convert_to_numpy=True, show_progress_bar=False,
    ), dtype=np.float32)
    if vectors.ndim != 2 or vectors.shape[0] != len(inputs) or not vectors.shape[1]:
        raise ValueError("unexpected embedding dimensions")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.isfinite(vectors).all() or not np.isfinite(norms).all() or (norms <= 0).any():
        raise ValueError("invalid embedding vector")
    return np.ascontiguousarray(vectors / norms, dtype=np.float32)


def _dependencies(model_name: str, revision: str | None, device: str | None,
                  encoder: Any, faiss_module: Any) -> tuple[Any, Any]:
    if encoder is None:
        from sentence_transformers import SentenceTransformer
        kwargs = {}
        if revision is not None:
            kwargs["revision"] = revision
        if device is not None:
            kwargs["device"] = device
        encoder = SentenceTransformer(model_name, **kwargs)
        encoder.max_seq_length = 512
    # Initialize the encoder first; FAISS-first loading has caused macOS crashes.
    if faiss_module is None:
        import faiss as faiss_module
    return encoder, faiss_module


class DenseRetriever:
    def __init__(self, chunk_ids, fingerprint, encoder, index, faiss_module,
                 model_name, revision, batch_size):
        self.chunk_ids = tuple(chunk_ids)
        self.fingerprint = fingerprint
        self.encoder = encoder
        self.index = index
        self._faiss = faiss_module
        self.model_name = model_name
        self.revision = revision
        self.batch_size = batch_size
        self._lock = Lock()

    @classmethod
    def build(cls, chunk_ids: list[str], texts: list[str], *,
              model_name: str = DEFAULT_MODEL, revision: str | None = None,
              device: str | None = None, batch_size: int = 32,
              encoder: Any = None, faiss_module: Any = None) -> DenseRetriever:
        fingerprint = corpus_fingerprint(chunk_ids, texts)
        if type(batch_size) is not int or batch_size <= 0:
            raise ValueError("batch_size must be positive")
        encoder, faiss_module = _dependencies(model_name, revision, device, encoder, faiss_module)
        vectors = _encode(encoder, ["passage: " + text for text in texts], batch_size)
        index = faiss_module.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        return cls(chunk_ids, fingerprint, encoder, index, faiss_module,
                   model_name, revision, batch_size)

    def search(self, query: str, k: int = config.CHUNK_DEPTH) -> list[tuple[str, float]]:
        if type(k) is not int or k < 0:
            raise ValueError("k must be a non-negative integer")
        if not isinstance(query, str):
            raise ValueError("query must be a string")
        if not query.strip() or not k:
            return []
        # Serialize access to shared neural resources across concurrent requests.
        with self._lock:
            q = _encode(self.encoder, ["query: " + query], self.batch_size)
            if q.shape[1] != self.index.d:
                raise ValueError("query embedding dimension does not match index")
            scores, positions = self.index.search(q, min(k, len(self.chunk_ids)))
        hits = [(self.chunk_ids[int(pos)], float(score))
                for pos, score in zip(positions[0], scores[0]) if 0 <= pos < len(self.chunk_ids)]
        if any(not np.isfinite(score) for _, score in hits):
            raise ValueError("non-finite FAISS score")
        return sorted(hits, key=lambda hit: (-hit[1], hit[0]))

    def save(self, path: Path) -> None:
        """Write index and sidecar. Only load trusted locally produced indexes."""
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        tmp_index = path / "index.faiss.tmp"
        # NumPy writes the file: faiss.write_index/read_index use C fopen, which cannot open
        # non-ASCII paths on Windows, e.g. "OneDrive\Masaüstü" on a Turkish system.
        self._faiss.serialize_index(self.index).tofile(tmp_index)
        manifest = {
            "format": 2, "hash_scheme": HASH_SCHEME, "model": self.model_name, "revision": self.revision,
            "corpus_sha256": self.fingerprint, "index_sha256": _file_hash(tmp_index),
            "count": len(self.chunk_ids), "dimension": int(self.index.d),
        }
        tmp_manifest = path / "manifest.json.tmp"
        tmp_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        tmp_index.replace(path / "index.faiss")
        tmp_manifest.replace(path / "manifest.json")

    @classmethod
    def load(cls, path: Path, chunk_ids: list[str], texts: list[str], *,
             device: str | None = None, batch_size: int = 32,
             encoder: Any = None, faiss_module: Any = None) -> DenseRetriever:
        path = Path(path)
        fingerprint = corpus_fingerprint(chunk_ids, texts)
        if type(batch_size) is not int or batch_size <= 0:
            raise ValueError("batch_size must be positive")
        meta = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        if (meta.get("format") != 2 or meta.get("hash_scheme") != HASH_SCHEME
                or meta.get("corpus_sha256") != fingerprint):
            raise ValueError("FAISS index corpus/order does not match supplied chunks")
        if meta.get("count") != len(chunk_ids):
            raise ValueError("FAISS index chunk count mismatch")
        index_path = path / "index.faiss"
        if _file_hash(index_path) != meta.get("index_sha256"):
            raise ValueError("FAISS index checksum mismatch")
        encoder, faiss_module = _dependencies(meta["model"], meta.get("revision"),
                                               device, encoder, faiss_module)
        index = faiss_module.deserialize_index(np.fromfile(index_path, dtype=np.uint8))
        if index.ntotal != len(chunk_ids) or index.d != meta.get("dimension"):
            raise ValueError("FAISS index shape mismatch")
        return cls(chunk_ids, fingerprint, encoder, index, faiss_module,
                   meta["model"], meta.get("revision"), batch_size)
