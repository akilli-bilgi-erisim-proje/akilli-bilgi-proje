"""Offline retrieval evaluation over graded query-document relevance labels.

Explicit assumptions: grades 0/1/2, binary relevance grade >= threshold
(default 1), unjudged documents treated as non-relevant. Recall is relative
to known judgments, not unknown relevant documents in the entire corpus.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import log2
from statistics import fmean


@dataclass(frozen=True)
class QueryMetrics:
    precision_at_k: float
    recall_at_k: float
    ndcg_at_10: float
    mrr: float


def _validate_cutoff(k: int) -> None:
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("cutoff must be a positive integer")


def _validate_qrels(qrels: Mapping[str, int], threshold: int) -> None:
    if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold not in (1, 2):
        raise ValueError("relevance threshold must be 1 or 2")
    for doc_id, grade in qrels.items():
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise ValueError("document IDs must be non-empty strings")
        if isinstance(grade, bool) or not isinstance(grade, int) or grade not in (0, 1, 2):
            raise ValueError("relevance grades must be integer 0, 1 or 2")


def _unique_ranking(ranking: Sequence[str]) -> list[str]:
    if isinstance(ranking, (str, bytes)):
        raise ValueError("a ranking must be a sequence of document IDs")
    seen: set[str] = set()
    unique: list[str] = []
    for doc_id in ranking:
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise ValueError("document IDs must be non-empty strings")
        if doc_id not in seen:
            seen.add(doc_id)
            unique.append(doc_id)
    return unique


def precision_at_k(
    ranking: Sequence[str], qrels: Mapping[str, int], k: int, *, threshold: int = 1
) -> float:
    """Relevant retrieved IDs / k, even when fewer than k are returned."""
    _validate_cutoff(k)
    _validate_qrels(qrels, threshold)
    return sum(qrels.get(doc, 0) >= threshold for doc in _unique_ranking(ranking)[:k]) / k


def recall_at_k(
    ranking: Sequence[str], qrels: Mapping[str, int], k: int, *, threshold: int = 1
) -> float:
    """Relevant retrieved IDs / all known relevant IDs; 0 if none known."""
    _validate_cutoff(k)
    _validate_qrels(qrels, threshold)
    relevant = {doc for doc, grade in qrels.items() if grade >= threshold}
    retrieved = set(_unique_ranking(ranking)[:k])
    return len(relevant & retrieved) / len(relevant) if relevant else 0.0


def _dcg(grades: Sequence[int]) -> float:
    return sum((2 ** grade - 1) / log2(i + 2) for i, grade in enumerate(grades))


def ndcg_at_k(ranking: Sequence[str], qrels: Mapping[str, int], k: int = 10) -> float:
    """Graded NDCG using gain 2**grade - 1 and log2(rank + 1) discount."""
    _validate_cutoff(k)
    _validate_qrels(qrels, 1)
    dcg = _dcg([qrels.get(doc, 0) for doc in _unique_ranking(ranking)[:k]])
    ideal = _dcg(sorted(qrels.values(), reverse=True)[:k])
    return dcg / ideal if ideal else 0.0


def reciprocal_rank(
    ranking: Sequence[str],
    qrels: Mapping[str, int],
    *,
    threshold: int = 1,
    k: int | None = None,
) -> float:
    """Reciprocal of first relevant rank, optionally truncated."""
    if k is not None:
        _validate_cutoff(k)
    _validate_qrels(qrels, threshold)
    for rank, doc in enumerate(_unique_ranking(ranking)[:k], start=1):
        if qrels.get(doc, 0) >= threshold:
            return 1.0 / rank
    return 0.0


def evaluate_query(
    ranking: Sequence[str],
    qrels: Mapping[str, int],
    *,
    k: int = 10,
    threshold: int = 1,
    mrr_cutoff: int | None = None,
) -> QueryMetrics:
    """Evaluate one query; its reciprocal rank is averaged by evaluate_run."""
    return QueryMetrics(
        precision_at_k(ranking, qrels, k, threshold=threshold),
        recall_at_k(ranking, qrels, k, threshold=threshold),
        ndcg_at_k(ranking, qrels, 10),
        reciprocal_rank(ranking, qrels, threshold=threshold, k=mrr_cutoff),
    )


def evaluate_run(
    rankings: Mapping[str, Sequence[str]],
    judgments: Mapping[str, Mapping[str, int]],
    *,
    k: int = 10,
    threshold: int = 1,
    mrr_cutoff: int | None = None,
) -> tuple[QueryMetrics, dict[str, QueryMetrics]]:
    """Macro-average over every judged query, including absent run queries.

    Reject a run containing unknown query IDs. Reject an empty evaluation
    set rather than silently reporting successful zero-valued experiments.
    No-relevant queries score zero; callers should report their count.
    """
    _validate_cutoff(k)
    _validate_qrels({}, threshold)
    if mrr_cutoff is not None:
        _validate_cutoff(mrr_cutoff)
    if not judgments:
        raise ValueError("at least one judged query is required")
    unknown = set(rankings) - set(judgments)
    if unknown:
        raise ValueError(f"run contains unknown query IDs: {sorted(unknown)}")
    per_query = {
        query_id: evaluate_query(
            rankings.get(query_id, ()), judgments[query_id],
            k=k, threshold=threshold, mrr_cutoff=mrr_cutoff,
        )
        for query_id in sorted(judgments)
    }
    values = list(per_query.values())
    return QueryMetrics(
        fmean(v.precision_at_k for v in values),
        fmean(v.recall_at_k for v in values),
        fmean(v.ndcg_at_10 for v in values),
        fmean(v.mrr for v in values),
    ), per_query
