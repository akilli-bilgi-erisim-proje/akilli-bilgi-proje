"""Reciprocal Rank Fusion (RRF) over independent ranked document IDs.

The retrieval engines own their original scores; RRF deliberately uses ranks
instead. IDs must identify the same retrieval unit in every input ranking.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import fsum

from .. import config


@dataclass(frozen=True)
class FusedHit:
    """Fused result, with one-based ranks from the contributing methods."""

    doc_id: str
    score: float
    ranks: dict[str, int]


def reciprocal_rank_fusion(
    rankings: Mapping[str, Sequence[str]],
    *,
    k: int = config.RRF_K,
    top_k: int | None = None,
) -> list[FusedHit]:
    """Return documents ordered by the sum of 1 / (k + rank).

    A document absent from a method contributes zero for that method.
    Within each input, repeated IDs are ignored after their first occurrence
    (unique IDs are ranked consecutively). Equal scores are resolved by best
    contributing rank, then lexicographic document ID, independently of the
    input mapping's insertion order. Input rankings should be supplied with
    sufficient candidate depth; the final cutoff is applied only after fusion.
    """
    if isinstance(k, bool) or not isinstance(k, int) or k < 0:
        raise ValueError("k must be a non-negative integer")
    if top_k is not None and (
        isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 0
    ):
        raise ValueError("top_k must be a non-negative integer or None")
    by_doc: dict[str, dict[str, int]] = {}
    if any(not isinstance(method, str) or not method.strip() for method in rankings):
        raise ValueError("method names must be non-empty strings")
    for method in sorted(rankings):
        ranking = rankings[method]
        if isinstance(ranking, (str, bytes)):
            raise ValueError("a ranking must be a sequence of document IDs")
        seen: set[str] = set()
        for doc_id in ranking:
            if not isinstance(doc_id, str) or not doc_id.strip():
                raise ValueError("document IDs must be non-empty strings")
            if doc_id in seen:
                continue
            seen.add(doc_id)
            by_doc.setdefault(doc_id, {})[method] = len(seen)

    hits = [
        FusedHit(doc_id, fsum(1.0 / (k + rank) for rank in ranks.values()), ranks)
        for doc_id, ranks in by_doc.items()
    ]
    hits.sort(key=lambda hit: (-hit.score, min(hit.ranks.values()), hit.doc_id))
    return hits if top_k is None else hits[:top_k]
