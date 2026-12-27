"""Document-level search orchestration over chunk-level retrievers.

No ingestion, BM25 implementation, API routes, or RAG logic lives here.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import json
from math import isfinite
from pathlib import Path
from time import perf_counter
from typing import Protocol

from .. import config
from .fusion import reciprocal_rank_fusion

MODES = ("bm25", "dense", "hybrid", "hybrid_rerank")
FIELDS = ("title", "institution", "city", "tender_type", "procedure",
          "tender_date", "ikn", "url")


class Retriever(Protocol):
    def search(self, query: str, k: int = config.CHUNK_DEPTH) -> list[tuple[str, float]]: ...


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class Corpus:
    def __init__(self, docs: list[dict], chunks: list[dict]):
        self.docs = self._index(docs, "doc_id")
        self.chunks = self._index(chunks, "chunk_id")
        for row in self.docs.values():
            if any(not isinstance(row.get(field), str) for field in FIELDS):
                raise ValueError(f"missing/invalid document metadata: {row['doc_id']}")
        for row in self.chunks.values():
            if row.get("doc_id") not in self.docs:
                raise ValueError(f"orphan chunk: {row['chunk_id']}")
            if not isinstance(row.get("text"), str) or not row["text"].strip():
                raise ValueError(f"missing chunk text: {row['chunk_id']}")

    @staticmethod
    def _index(rows: list[dict], key: str) -> dict[str, dict]:
        out = {}
        for row in rows:
            value = row.get(key)
            if not isinstance(value, str) or not value.strip() or value in out:
                raise ValueError(f"invalid/duplicate {key}: {value}")
            out[value] = dict(row)
        if not out:
            raise ValueError(f"empty corpus: {key}")
        return out

    @classmethod
    def from_jsonl(cls, docs_path: Path, chunks_path: Path) -> Corpus:
        def read(path):
            with Path(path).open(encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]
        return cls(read(docs_path), read(chunks_path))

    @property
    def chunk_ids(self) -> list[str]:
        return list(self.chunks)

    @property
    def texts(self) -> list[str]:
        return [row["text"] for row in self.chunks.values()]


@dataclass(frozen=True)
class _DocHit:
    doc_id: str
    chunk_id: str
    score: float
    bm25_rank: int | None = None
    dense_rank: int | None = None


def _ms(start):
    return (perf_counter() - start) * 1000


class SearchEngine:
    def __init__(self, corpus: Corpus, bm25: Retriever, dense: Retriever,
                 reranker: Reranker, *, candidate_depth: int = config.CHUNK_DEPTH,
                 rrf_k: int = config.RRF_K, rerank_depth: int = config.RERANK_DEPTH):
        if type(candidate_depth) is not int or candidate_depth <= 0:
            raise ValueError("candidate_depth must be positive")
        if type(rrf_k) is not int or rrf_k < 0:
            raise ValueError("rrf_k must be non-negative")
        if type(rerank_depth) is not int or rerank_depth <= 0:
            raise ValueError("rerank_depth must be positive")
        self.corpus, self.bm25, self.dense, self.reranker = corpus, bm25, dense, reranker
        self.candidate_depth, self.rrf_k, self.rerank_depth = candidate_depth, rrf_k, rerank_depth

    @classmethod
    def from_indexes(cls, *, docs_path: Path, chunks_path: Path,
                     bm25_index_path: Path, dense_index_path: Path,
                     device: str | None = None, reranker_model: str | None = None,
                     reranker_revision: str | None = None, candidate_depth: int = config.CHUNK_DEPTH,
                     rrf_k: int = config.RRF_K, rerank_depth: int = config.RERANK_DEPTH) -> SearchEngine:
        """Load a shared corpus plus both checked indexes once at API startup."""
        from .bm25 import BM25Retriever
        from .dense import DenseRetriever
        from .rerank import CrossEncoderReranker, DEFAULT_MODEL
        corpus = Corpus.from_jsonl(docs_path, chunks_path)
        # Both loaders verify the same exact ordered IDs and texts.
        bm25 = BM25Retriever.load(bm25_index_path, corpus.chunk_ids, texts=corpus.texts)
        dense = DenseRetriever.load(dense_index_path, corpus.chunk_ids, corpus.texts, device=device)
        reranker = CrossEncoderReranker(reranker_model or DEFAULT_MODEL,
                                      revision=reranker_revision, device=device)
        return cls(corpus, bm25, dense, reranker, candidate_depth=candidate_depth,
                   rrf_k=rrf_k, rerank_depth=rerank_depth)

    def _retrieve(self, method: str, query: str) -> tuple[list[_DocHit], float]:
        started = perf_counter()
        retriever = self.bm25 if method == "bm25" else self.dense
        raw = retriever.search(query, k=self.candidate_depth)
        seen = set()
        hits = []
        previous_score = float("inf")
        for chunk_id, score in raw:
            if chunk_id not in self.corpus.chunks:
                raise ValueError(f"{method} returned unknown chunk: {chunk_id}")
            score = float(score)
            if not isfinite(score) or score > previous_score:
                raise ValueError(f"{method} returned invalid/unsorted scores")
            previous_score = score
            doc_id = self.corpus.chunks[chunk_id]["doc_id"]
            if doc_id in seen:
                continue
            seen.add(doc_id)
            rank = len(hits) + 1
            hits.append(_DocHit(doc_id, chunk_id, score,
                                rank if method == "bm25" else None,
                                rank if method == "dense" else None))
        return hits, _ms(started)

    def _fuse(self, bm25: list[_DocHit], dense: list[_DocHit]) -> list[_DocHit]:
        by_bm25 = {hit.doc_id: hit for hit in bm25}
        by_dense = {hit.doc_id: hit for hit in dense}
        fused = reciprocal_rank_fusion(
            {"bm25": list(by_bm25), "dense": list(by_dense)}, k=self.rrf_k
        )
        hits = []
        for item in fused:
            b, d = by_bm25.get(item.doc_id), by_dense.get(item.doc_id)
            # Representative passage: better document rank; tie goes to BM25.
            # Raw scores are never compared across methods.
            representative = b if d is None or (b is not None and b.bm25_rank <= d.dense_rank) else d
            hits.append(_DocHit(item.doc_id, representative.chunk_id, item.score,
                                item.ranks.get("bm25"), item.ranks.get("dense")))
        return hits

    def _rerank(self, query: str, hits: list[_DocHit]) -> list[_DocHit]:
        candidates = hits[:self.rerank_depth]
        if not candidates:
            return []
        scores = self.reranker.score(
            query, [self.corpus.chunks[hit.chunk_id]["text"] for hit in candidates]
        )
        if len(scores) != len(candidates) or any(not isfinite(float(s)) for s in scores):
            raise ValueError("reranker returned invalid scores")
        # Stable sort: equal CE scores keep the hybrid order.
        scored = [replace(hit, score=float(score)) for hit, score in zip(candidates, scores)]
        return sorted(scored, key=lambda hit: -hit.score)

    def _serialize(self, hits: list[_DocHit], k: int) -> list[dict]:
        out = []
        for rank, hit in enumerate(hits[:k], start=1):
            doc = self.corpus.docs[hit.doc_id]
            chunk = self.corpus.chunks[hit.chunk_id]
            out.append({
                "rank": rank, "doc_id": hit.doc_id, "score": hit.score,
                **{key: doc[key] for key in FIELDS},
                "chunk_id": hit.chunk_id, "passage": chunk["text"],
                "bm25_rank": hit.bm25_rank, "dense_rank": hit.dense_rank,
            })
        return out

    def _search(self, query: str, mode: str, k: int) -> tuple[dict, list[_DocHit]]:
        if mode not in MODES:
            raise ValueError(f"unsupported mode: {mode}")
        if type(k) is not int or k <= 0:
            raise ValueError("k must be positive")
        if mode == "hybrid_rerank" and k > self.rerank_depth:
            raise ValueError("k cannot exceed rerank_depth")
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty")
        started = perf_counter()
        timings = {}
        if mode in ("bm25", "dense"):
            hits, timings[mode + "_ms"] = self._retrieve(mode, query)
        else:
            # Independent search tasks actually run concurrently.
            with ThreadPoolExecutor(max_workers=2) as pool:
                b = pool.submit(self._retrieve, "bm25", query)
                d = pool.submit(self._retrieve, "dense", query)
                bm25, timings["bm25_ms"] = b.result()
                dense, timings["dense_ms"] = d.result()
            stage = perf_counter()
            hits = self._fuse(bm25, dense)
            timings["fusion_ms"] = _ms(stage)
            if mode == "hybrid_rerank":
                stage = perf_counter()
                hits = self._rerank(query, hits)
                timings["rerank_ms"] = _ms(stage)
        results = self._serialize(hits, k)
        timings["total_ms"] = _ms(started)
        return {"query": query, "mode": mode, "results": results, "timings": timings}, hits

    def search(self, query: str, mode: str = "hybrid", k: int = 10) -> dict:
        """Single method; ranks for methods not executed are None."""
        return self._search(query, mode, k)[0]

    def candidate_rankings(self, query: str, k: int = 10) -> dict[str, list[str]]:
        """Return the four document-ID rankings for Enes's pooling module.

        BM25 and dense are each evaluated just once and in parallel; hybrid
        and rerank reuse those rankings. No judgment/pooling logic is performed
        here and no per-mode independent latency is claimed. For benchmark
        timings use search() separately instead. The four rankings refer to
        the same per-query candidate snapshot.
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty")
        if type(k) is not int or k <= 0 or k > self.rerank_depth:
            raise ValueError("k must be positive and <= rerank_depth")
        with ThreadPoolExecutor(max_workers=2) as pool:
            b = pool.submit(self._retrieve, "bm25", query)
            d = pool.submit(self._retrieve, "dense", query)
            bm25, _ = b.result()
            dense, _ = d.result()
        hybrid = self._fuse(bm25, dense)
        reranked = self._rerank(query, hybrid)
        all_hits = {"bm25": bm25, "dense": dense, "hybrid": hybrid, "hybrid_rerank": reranked}
        return {mode: [hit.doc_id for hit in all_hits[mode][:k]] for mode in MODES}

    def compare(self, query: str, k: int = 10) -> dict:
        """Independent mode runs; timings are actual wall-clock per mode.

        Every result includes both document-level method ranks if found in
        that method's full candidate list, even outside the displayed top k.
        None still means not retrieved within configured candidate depth.
        """
        runs = {mode: self._search(query, mode, k) for mode in MODES}
        bm25_ranks = {hit.doc_id: hit.bm25_rank for hit in runs["bm25"][1]}
        dense_ranks = {hit.doc_id: hit.dense_rank for hit in runs["dense"][1]}
        for mode in ("bm25", "dense"):
            for row in runs[mode][0]["results"]:
                if mode == "bm25":
                    row["dense_rank"] = dense_ranks.get(row["doc_id"])
                else:
                    row["bm25_rank"] = bm25_ranks.get(row["doc_id"])
        return {"query": query, "modes": {mode: result[0] for mode, result in runs.items()}}
