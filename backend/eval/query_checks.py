"""Validate query allocation and no_overlap using Enes's exact analyzer."""
from collections.abc import Callable, Iterable, Mapping, Sequence


def no_overlap_terms(query: str, target_passages: Iterable[str],
                     tokenize: Callable[[str], Iterable[str]]) -> set[str]:
    """Return terms shared with ANY passage of the intended target.

    An empty tokenized query is invalid, not a successful no-overlap query.
    """
    qterms = set(tokenize(query))
    if not qterms:
        raise ValueError("query has no terms after preprocessing")
    target_terms = set()
    seen_passage = False
    for passage in target_passages:
        seen_passage = True
        target_terms.update(tokenize(passage))
    if not seen_passage or not target_terms:
        raise ValueError("target document has no tokenized passages")
    return qterms & target_terms


def no_overlap_by_mode(query: str, target_passages: Iterable[str],
                       analyze: Callable) -> dict[str, set[str]]:
    """Require disjoint terms according to BOTH agreed stemming modes.

    The supplied callable must be backend.retrieval.text_tr.analyze in real
    evaluation. Convert the passage iterable once, as both modes need it.
    """
    passages = list(target_passages)
    return {
        mode: no_overlap_terms(query, passages, lambda text: analyze(text, mode=mode))
        for mode in ("snowball", "prefix5")
    }


def validate_no_overlap_queries(rows: Sequence[Mapping], chunks: Sequence[Mapping],
                                analyze: Callable) -> None:
    by_doc: dict[str, list[str]] = {}
    for c in chunks:
        by_doc.setdefault(c["doc_id"], []).append(c["text"])
    for row in rows:
        if row.get("type") != "semantic" or row.get("subtype") != "no_overlap":
            continue
        target = row.get("target_doc_id")
        if target not in by_doc:
            raise ValueError(f"unknown semantic target: {row['qid']}")
        overlaps = no_overlap_by_mode(row["query"], by_doc[target], analyze)
        if any(overlaps.values()):
            labels = {mode: sorted(terms) for mode, terms in overlaps.items() if terms}
            raise ValueError(f"{row['qid']}: overlapping terms {labels}")


def validate_hikmet_queries(rows: Sequence[Mapping], chunks: Sequence[Mapping],
                             analyze: Callable) -> None:
    """Validate q21–q40 structure and four no_overlap queries.

    Mere token disjointness does not prove semantic relevance. The target
    must still be checked by a human and must not be used as a qrels label.
    """
    expected = {f"q{i:02d}" for i in range(21, 41)}
    ids = [r.get("qid") for r in rows]
    if len(rows) != 20 or set(ids) != expected or len(set(ids)) != 20:
        raise ValueError("exactly q21–q40 are required, with no duplicates")
    counts = {"lexical": 0, "constrained": 0, "synonym": 0, "no_overlap": 0}
    doc_ids = {c["doc_id"] for c in chunks}
    seen_queries = set()
    for row in rows:
        q = row.get("query")
        if not isinstance(q, str) or not q.strip() or q.strip().casefold() in seen_queries:
            raise ValueError(f"empty/duplicate query: {row['qid']}")
        seen_queries.add(q.strip().casefold())
        kind = row.get("type")
        if kind in ("lexical", "constrained"):
            if "subtype" in row or "target_doc_id" in row:
                raise ValueError(f"unexpected semantic fields: {row['qid']}")
            counts[kind] += 1
        elif kind == "semantic":
            subtype = row.get("subtype")
            target = row.get("target_doc_id")
            if subtype not in ("synonym", "no_overlap") or target not in doc_ids:
                raise ValueError(f"invalid semantic subtype/target: {row['qid']}")
            counts[subtype] += 1
        else:
            raise ValueError(f"invalid query type: {row['qid']}")
    if counts != {"lexical": 6, "constrained": 7, "synonym": 3, "no_overlap": 4}:
        raise ValueError(f"incorrect Hikmet query distribution: {counts}")
    validate_no_overlap_queries(rows, chunks, analyze)


def main():
    import argparse
    import json
    from pathlib import Path
    from ..retrieval.text_tr import analyze

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", required=True, type=Path)
    parser.add_argument("--chunks", required=True, type=Path)
    parser.add_argument("--hikmet-only", action="store_true")
    args = parser.parse_args()
    def read(path):
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    rows, chunks = read(args.queries), read(args.chunks)
    if args.hikmet_only:
        validate_hikmet_queries(rows, chunks, analyze)
    else:
        validate_no_overlap_queries(rows, chunks, analyze)
    count = sum(r.get("type") == "semantic" and r.get("subtype") == "no_overlap" for r in rows)
    print(f"Checked {count} no_overlap queries with snowball AND prefix5.")


if __name__ == "__main__":
    main()
