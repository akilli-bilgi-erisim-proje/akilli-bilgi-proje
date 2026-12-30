"""Reproducible, document-level TenderAI retrieval experiments.

Run only on the frozen corpus and judgments. The development sample is not
an experimental dataset. See docs/VERI-FORMATI.md for the input contract.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from itertools import combinations
from math import isfinite
import csv
import json
from pathlib import Path
import platform
from statistics import fmean, median
from typing import Callable

from .. import config
from .metrics import evaluate_query
from .query_checks import validate_no_overlap_queries
from .dataset_gate import validate_final_dataset
from ..retrieval.engine import Corpus, SearchEngine, MODES
from ..retrieval.dense import DenseRetriever
from ..retrieval.rerank import CrossEncoderReranker, DEFAULT_MODEL

ALTERNATE_RERANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
GROUPS = ("all", "lexical", "semantic", "synonym", "no_overlap", "constrained")
METRICS = ("precision_at_k", "recall_at_k", "ndcg_at_10", "mrr")


@dataclass(frozen=True)
class Variant:
    name: str
    family: str
    mode: str
    rrf_k: int
    rerank_depth: int
    reranker_model: str
    reranker_revision: str | None = None


def make_variants(*, rrf_k=config.RRF_K, depth=config.RERANK_DEPTH, rrf_values=(10, 30, 60, 100),
                  depths=(10, 20, 30, 50), models=((DEFAULT_MODEL, None), (ALTERNATE_RERANKER, None))):
    if not models or len(set(models)) != len(models):
        raise ValueError("at least one unique reranker model/revision is required")
    base_model, rev = models[0]
    def spec(name, family, mode, k=rrf_k, d=depth, model=base_model, revision=rev):
        return Variant(name, family, mode, k, d, model, revision)
    result = [spec(mode, "main", mode) for mode in MODES]
    result += [spec(f"rrf_k_{k}", "rrf_k", "hybrid", k=k) for k in sorted(set(rrf_values) | {rrf_k})]
    result += [spec(f"rerank_depth_{d}", "rerank_depth", "hybrid_rerank", d=d)
               for d in sorted(set(depths) | {depth})]
    result += [spec(f"reranker_model_{i+1}", "reranker_model", "hybrid_rerank",
                    model=m, revision=r) for i, (m, r) in enumerate(models)]
    return result


def _read_jsonl(path):
    with Path(path).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def validate_final_inputs(queries, qrels, corpus_doc_ids):
    """Reject incomplete, inconsistent or development-only evaluation data."""
    ids = [q.get("qid") for q in queries]
    if len(ids) != 60 or set(ids) != {f"q{i:02}" for i in range(1, 61)}:
        raise ValueError("final experiments require exactly q01–q60")
    if set(qrels) != set(ids):
        raise ValueError("qrels must contain exactly the 60 query IDs")
    counts = Counter()
    seen_text = set()
    for q in queries:
        text = q.get("query")
        if not isinstance(text, str) or not text.strip() or text.strip().casefold() in seen_text:
            raise ValueError(f"empty/duplicate query: {q['qid']}")
        seen_text.add(text.strip().casefold())
        kind = q.get("type")
        if kind == "semantic":
            subtype, target = q.get("subtype"), q.get("target_doc_id")
            if subtype not in ("synonym", "no_overlap") or target not in corpus_doc_ids:
                raise ValueError(f"invalid semantic subtype/target: {q['qid']}")
            counts[subtype] += 1
        elif kind in ("lexical", "constrained"):
            if "subtype" in q or "target_doc_id" in q:
                raise ValueError(f"unexpected semantic fields: {q['qid']}")
        else:
            raise ValueError(f"invalid query type: {q['qid']}")
        counts[kind] += 1
        labels = qrels[q["qid"]]
        if not isinstance(labels, dict) or not labels:
            raise ValueError(f"missing judgments: {q['qid']}")
        for doc, grade in labels.items():
            if doc not in corpus_doc_ids or type(grade) is not int or grade not in (0, 1, 2):
                raise ValueError(f"invalid qrels entry: {q['qid']}/{doc}")
    expected = {"lexical": 20, "semantic": 20, "constrained": 20, "synonym": 10, "no_overlap": 10}
    if counts != expected:
        raise ValueError(f"wrong query distribution: {dict(counts)}")


def evaluate_variant(engine, spec, queries, qrels, *, k=10, mrr_cutoff=10,
                     threshold=1, repeats=1, warmup=True):
    if not queries or type(repeats) is not int or repeats < 1:
        raise ValueError("non-empty queries and a positive repeat count required")
    if type(k) is not int or k <= 0 or type(mrr_cutoff) is not int or mrr_cutoff <= 0:
        raise ValueError("k and mrr_cutoff must be positive")
    if threshold not in (1, 2) or isinstance(threshold, bool):
        raise ValueError("threshold must be 1 or 2")
    return_depth = max(k, 10, mrr_cutoff)
    if spec.mode == "hybrid_rerank" and spec.rerank_depth < return_depth:
        raise ValueError(f"{spec.name}: rerank depth must cover evaluated cutoffs")
    ordered = sorted(queries, key=lambda q: q["qid"])
    if warmup:
        engine.search(ordered[0]["query"], spec.mode, return_depth)
    rows = []
    for q in ordered:
        qid = q["qid"]
        durations = []
        rank_ids = None
        for _ in range(repeats):
            result = engine.search(q["query"], spec.mode, return_depth)
            ids = [r["doc_id"] for r in result["results"]]
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate document IDs in {spec.name}/{qid}")
            if rank_ids is None:
                rank_ids = ids
            elif rank_ids != ids:
                raise ValueError(f"ranking changed between repeats: {spec.name}/{qid}")
            duration = float(result["timings"]["total_ms"])
            if duration < 0 or not isfinite(duration):
                raise ValueError(f"invalid latency: {spec.name}/{qid}")
            durations.append(duration)
        judgments = qrels[qid]
        metrics = evaluate_query(rank_ids, judgments, k=k, threshold=threshold,
                                 mrr_cutoff=mrr_cutoff)
        rows.append({
            **asdict(spec), "qid": qid, "type": q["type"], "subtype": q.get("subtype", ""),
            **asdict(metrics), "latency_ms": median(durations),
            "known_relevant": sum(g >= threshold for g in judgments.values()),
            "unjudged_at_k": sum(doc not in judgments for doc in rank_ids[:k]),
            "returned": len(rank_ids), "ranking": rank_ids,
        })
    return rows


def _group_match(row, group):
    return group == "all" or group == row["type"] or group == row["subtype"]


def summarize(rows):
    result = []
    for variant in dict.fromkeys(row["name"] for row in rows):
        subset = [row for row in rows if row["name"] == variant]
        for group in GROUPS:
            grouped = [row for row in subset if _group_match(row, group)]
            if not grouped:
                continue
            first = grouped[0]
            result.append({
                **{field: first[field] for field in Variant.__dataclass_fields__},
                "source_variant": first.get("source_variant", first["name"]),
                "query_group": group, "n": len(grouped),
                **{metric: fmean(row[metric] for row in grouped) for metric in METRICS},
                "mean_latency_ms": fmean(row["latency_ms"] for row in grouped),
                "median_latency_ms": median(row["latency_ms"] for row in grouped),
                "zero_known_relevant_queries": sum(row["known_relevant"] == 0 for row in grouped),
                "mean_unjudged_at_k": fmean(row["unjudged_at_k"] for row in grouped),
            })
    return result


def paired_wilcoxon(rows):
    """Two-sided Wilcoxon signed-rank on paired per-query NDCG@10.

    Main four modes only; Holm adjust over all six pairwise hypotheses.
    No subgroup significance claim. All-zero differences are explicitly
    flagged as non-informative rather than silently emitted as NaN.
    """
    from scipy.stats import wilcoxon
    by_mode = {}
    for mode in MODES:
        subset = [r for r in rows if r["family"] == "main" and r["mode"] == mode]
        if not subset or len({r["qid"] for r in subset}) != len(subset):
            raise ValueError(f"invalid main evaluation rows: {mode}")
        by_mode[mode] = {r["qid"]: r["ndcg_at_10"] for r in subset}
    result = []
    for a, b in combinations(MODES, 2):
        if set(by_mode[a]) != set(by_mode[b]):
            raise ValueError("Wilcoxon comparison requires identical query IDs")
        # Round machine-noise differences; don't spuriously rank near-zero ties.
        d = [round(by_mode[b][qid] - by_mode[a][qid], 12) for qid in sorted(by_mode[a])]
        nonzero = sum(diff != 0 for diff in d)
        if not nonzero:
            statistic, p, note = 0.0, 1.0, "all differences zero; no evidence of difference"
        else:
            test = wilcoxon(d, zero_method="wilcox", alternative="two-sided", method="auto")
            statistic, p, note = float(test.statistic), float(test.pvalue), ""
            if not isfinite(statistic) or not isfinite(p):
                raise ValueError("non-finite Wilcoxon result")
        result.append({"a": a, "b": b, "metric": "ndcg_at_10", "n": len(d),
                       "nonzero_pairs": nonzero, "mean_b_minus_a": fmean(d),
                       "statistic": statistic, "p_raw": p, "note": note})
    running = 0.0
    for i, row in enumerate(sorted(result, key=lambda x: x["p_raw"])):
        running = max(running, min(1.0, (len(result)-i) * row["p_raw"]))
        row["p_holm"] = running
    return result


def run_suite(engine_factory: Callable, variants, queries, qrels, **options):
    rows, cache = [], {}
    for spec in variants:
        # The same baseline occurs in multiple ablations. Reuse identical
        # configurations rather than spend time measuring the same run again.
        key = (spec.mode,
               spec.rrf_k if spec.mode.startswith("hybrid") else None,
               spec.rerank_depth if spec.mode == "hybrid_rerank" else None,
               spec.reranker_model if spec.mode == "hybrid_rerank" else None,
               spec.reranker_revision if spec.mode == "hybrid_rerank" else None)
        if key not in cache:
            produced = evaluate_variant(engine_factory(spec), spec, queries, qrels, **options)
            cache[key] = [{**row, "source_variant": spec.name} for row in produced]
        rows.extend({**row, **asdict(spec)} for row in cache[key])
    return rows, summarize(rows), paired_wilcoxon(rows)



def rescore_rankings(rows, qrels, *, k=10, mrr_cutoff=10, threshold=2):
    """Recalculate threshold-dependent metrics without executing retrieval again."""
    if threshold not in (1, 2) or isinstance(threshold, bool):
        raise ValueError("threshold must be 1 or 2")
    if not rows:
        raise ValueError("missing rankings")
    # Report every missing query/document pair in one failure. Do not publish
    # partial metric tables and do not make the team repeat retrieval just to
    # discover which judgments are missing.
    missing = {}
    for row in rows:
        qid = row["qid"]
        for doc in row["ranking"][:max(k, 10, mrr_cutoff)]:
            if doc not in qrels[qid]:
                missing.setdefault((qid, doc), set()).add(row["name"])
    if missing:
        details = "\n".join(
            f"- {qid}/{doc}: {', '.join(sorted(variants))}"
            for (qid, doc), variants in sorted(missing.items())
        )
        raise ValueError(f"unjudged results ({len(missing)} query/document pairs):\n{details}")
    result = []
    for row in rows:
        judgments = qrels[row["qid"]]
        ranking = row["ranking"]
        metrics = evaluate_query(ranking, judgments, k=k, threshold=threshold,
                                 mrr_cutoff=mrr_cutoff)
        result.append({**row, **asdict(metrics),
                       "known_relevant": sum(g >= threshold for g in judgments.values())})
    return result


def _sha(path):
    path = Path(path)
    h = sha256()
    files = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
    for file in files:
        if path.is_dir():
            h.update(str(file.relative_to(path)).encode())
            h.update(b"\x00")
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(1024*1024), b""):
                h.update(block)
    return h.hexdigest()


def _write_csv(path, rows):
    if not rows:
        raise ValueError("refusing to write empty experiment table")
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        for r in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                             for k, v in r.items()})


def _packages():
    result = {}
    for package in ("numpy", "scipy", "faiss-cpu", "torch", "sentence-transformers"):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def _model_arg(value):
    name, sep, rev = value.partition("@")
    if not name or (sep and not rev):
        raise ValueError("use MODEL or MODEL@REVISION")
    return name, rev or None


def main():
    parser = ArgumentParser(description=__doc__)
    for key in ("docs", "chunks", "queries", "qrels", "bm25-index", "dense-index", "dataset-manifest", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--candidate-depth", type=int, default=config.CHUNK_DEPTH)
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--mrr-cutoff", type=int, default=10)
    parser.add_argument("--threshold", type=int, choices=(1, 2), default=1)
    parser.add_argument("--both-thresholds", action="store_true",
                        help="retrieve once; save separate threshold_1 and threshold_2 outputs")
    parser.add_argument("--rrf-k", type=int, default=config.RRF_K)
    parser.add_argument("--rerank-depth", type=int, default=config.RERANK_DEPTH)
    parser.add_argument("--rrf-values", type=int, nargs="+", default=[10,30,60,100])
    parser.add_argument("--rerank-depths", type=int, nargs="+", default=[10,20,30,50])
    parser.add_argument("--reranker", action="append", help="MODEL@REVISION; repeat for model ablation, first is baseline")
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if args.both_thresholds and args.threshold != 1:
        parser.error("--both-thresholds starts with threshold 1")
    if args.output_dir.exists():
        parser.error("output-dir must not exist; avoid mixing experiment runs")
    models = tuple(_model_arg(x) for x in (args.reranker or [DEFAULT_MODEL, ALTERNATE_RERANKER]))
    if len(models) < 2:
        parser.error("model comparison needs at least two --reranker configurations")
    variants = make_variants(rrf_k=args.rrf_k, depth=args.rerank_depth,
                             rrf_values=args.rrf_values, depths=args.rerank_depths, models=models)
    cutoff = max(args.k, 10, args.mrr_cutoff)
    if args.candidate_depth < cutoff or args.repeats < 1 or args.k < 1 or args.mrr_cutoff < 1:
        parser.error("invalid cutoffs, candidate-depth or repeats")
    if any(v.rrf_k < 0 or v.rerank_depth <= 0 or
           (v.mode == "hybrid_rerank" and v.rerank_depth < cutoff) for v in variants):
        parser.error("invalid RRF/rerank configuration")
    input_paths = {key: getattr(args, key) for key in ("docs", "chunks", "queries", "qrels", "bm25_index", "dense_index", "dataset_manifest")}
    hashes = {key: _sha(path) for key, path in input_paths.items()}
    decision = validate_final_dataset(args.dataset_manifest, args.docs, args.chunks)
    corpus = Corpus.from_jsonl(args.docs, args.chunks)
    queries, qrels = _read_jsonl(args.queries), json.loads(args.qrels.read_text(encoding="utf-8"))
    validate_final_inputs(queries, qrels, set(corpus.docs))
    # This is Enes's public index contract, not a copied implementation.
    from ..retrieval.bm25 import BM25Retriever
    from ..retrieval.text_tr import analyze
    validate_no_overlap_queries(queries, list(corpus.chunks.values()), analyze)
    bm25 = BM25Retriever.load(args.bm25_index, corpus.chunk_ids, texts=corpus.texts)
    dense = DenseRetriever.load(args.dense_index, corpus.chunk_ids, corpus.texts, device=args.device)
    # Keep only the currently needed cross-encoder in memory. This matters on
    # CPU and modest GPUs when model comparison is requested.
    current_key = None
    current_reranker = None
    def factory(spec):
        nonlocal current_key, current_reranker
        if spec.mode == "hybrid_rerank":
            key = (spec.reranker_model, spec.reranker_revision)
            if current_key != key:
                current_reranker = None
                current_reranker = CrossEncoderReranker(key[0], revision=key[1], device=args.device)
                current_key = key
        return SearchEngine(corpus, bm25, dense, current_reranker,
                            candidate_depth=args.candidate_depth, rrf_k=spec.rrf_k,
                            rerank_depth=spec.rerank_depth)
    rows, summary, tests = run_suite(factory, variants, queries, qrels, k=args.k,
                                    mrr_cutoff=args.mrr_cutoff, threshold=args.threshold,
                                    repeats=args.repeats)
    strict_rows = None
    if args.both_thresholds:
        strict_rows = rescore_rankings(rows, qrels, k=args.k, mrr_cutoff=args.mrr_cutoff)
    if hashes != {key: _sha(path) for key, path in input_paths.items()}:
        raise RuntimeError("experiment inputs changed during execution; discard results and rerun")
    meta = {
        "dataset_hashes": hashes, "dataset_decision": decision, "corpus_sha256": dense.fingerprint,
        "document_count": len(corpus.docs), "chunk_count": len(corpus.chunks),
        "e5_model": dense.model_name, "e5_revision": dense.revision,
        "variants": [asdict(v) for v in variants],
        "identical_ablation_configs": "reused; source_variant identifies original run",
        "candidate_depth_chunks": args.candidate_depth, "precision_recall_k": args.k,
        "mrr_cutoff": args.mrr_cutoff, "binary_relevance_threshold": args.threshold,
        "repeats_per_query": args.repeats, "warmup": "first query once per variant",
        "latency_definition": "median of wall-clock total_ms repeats, model/index loading excluded",
        "unjudged_policy": "treated as zero for metric calculation; not proven irrelevant",
        "significance": "paired two-sided Wilcoxon, six main-mode NDCG@10 comparisons, Holm correction",
        "device_requested": args.device, "platform": platform.platform(), "python": platform.python_version(),
        "processor": platform.processor(), "packages": _packages(),
        "unpinned_model_revision": not dense.revision or any(not r for _, r in models),
    }
    def save_run(out, run_rows, run_summary, run_tests, run_meta):
        out.mkdir(parents=True, exist_ok=False)
        _write_csv(out / "per_query.csv", run_rows)
        _write_csv(out / "summary.csv", run_summary)
        _write_csv(out / "wilcoxon.csv", run_tests)
        (out / "run_metadata.json").write_text(json.dumps(run_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved {len(run_rows)} per-query rows to {out}")

    out = args.output_dir
    if strict_rows is None:
        save_run(out, rows, summary, tests, meta)
    else:
        strict_summary, strict_tests = summarize(strict_rows), paired_wilcoxon(strict_rows)
        if strict_tests != tests:
            raise RuntimeError("graded NDCG significance must not depend on threshold")
        out.mkdir(parents=True, exist_ok=False)
        shared = {"ranking_measurement": "same measured rankings and latency for both thresholds"}
        save_run(out / "threshold_1", rows, summary, tests, {**meta, **shared})
        save_run(out / "threshold_2", strict_rows, strict_summary, strict_tests,
                 {**meta, **shared, "binary_relevance_threshold": 2})


if __name__ == "__main__":
    main()
