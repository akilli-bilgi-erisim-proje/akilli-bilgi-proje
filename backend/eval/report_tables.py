"""Build report-ready Markdown tables from a completed final experiment.

Recompute summary and paired statistics from per-query output; reject
missing/mixed/inconsistent runs. This is not an experiment runner.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from math import isclose, isfinite
from pathlib import Path
import re

from .run_experiments import GROUPS, METRICS, summarize, paired_wilcoxon
from ..retrieval.engine import MODES

EXPECTED_QIDS = {f"q{i:02d}" for i in range(1, 61)}
VARIANT_KEYS = ("name", "family", "mode", "rrf_k", "rerank_depth", "reranker_model", "reranker_revision")
EXPECTED_GROUP_COUNTS = {"all": 60, "lexical": 20, "semantic": 20,
                         "synonym": 10, "no_overlap": 10, "constrained": 20}


def _read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _num(row, key, *, lower=0, upper=None, integer=False):
    try:
        v = int(row[key]) if integer else float(row[key])
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError(f"invalid {key}") from exc
    if not isfinite(v) or v < lower or (upper is not None and v > upper):
        raise ValueError(f"out-of-range {key}")
    return v


def _same_table(expected, actual, key_fields):
    if len(expected) != len(actual):
        raise ValueError("table row count does not match per-query output")
    def key(row):
        return tuple(str(row[k]) for k in key_fields)
    by_key = {key(r): r for r in actual}
    if len(by_key) != len(actual):
        raise ValueError("duplicate table key")
    for row in expected:
        other = by_key.get(key(row))
        if other is None or set(other) != set(row):
            raise ValueError("table keys/columns do not match per-query output")
        for field, value in row.items():
            if isinstance(value, (float, int)) and not isinstance(value, bool):
                try:
                    matches = isclose(float(other[field]), float(value), rel_tol=1e-9, abs_tol=1e-10)
                except (ValueError, TypeError):
                    matches = False
            else:
                matches = other[field] == ("" if value is None else str(value))
            if not matches:
                raise ValueError(f"table mismatch: {key(row)} / {field}")


def load_verified_run(run_dir: Path):
    root = Path(run_dir)
    meta = json.loads((root / "run_metadata.json").read_text(encoding="utf-8"))
    decision = meta.get("dataset_decision", {})
    if decision.get("purpose") != "final" or decision.get("decision_status") != "confirmed":
        raise ValueError("report tables require an explicitly confirmed final dataset")
    required_hashes = {"docs", "chunks", "queries", "qrels", "bm25_index", "dense_index", "dataset_manifest"}
    hashes = meta.get("dataset_hashes", {})
    if (set(hashes) != required_hashes or
            any(not re.fullmatch(r"[0-9a-f]{64}", str(h)) for h in [*hashes.values(), meta.get("corpus_sha256")])):
        raise ValueError("missing experiment input fingerprints")
    specs = meta.get("variants", [])
    variants = {v["name"]: v for v in specs}
    if not specs or len(specs) != len(variants):
        raise ValueError("missing or duplicate variant metadata")
    main_modes = [v["mode"] for v in specs if v["family"] == "main"]
    if sorted(main_modes) != sorted(MODES):
        raise ValueError("main evaluation must include exactly four modes")
    for family in ("rrf_k", "rerank_depth", "reranker_model"):
        if sum(v["family"] == family for v in specs) < 2:
            raise ValueError("missing sensitivity/model comparison: " + family)
    k = _num(meta, "precision_recall_k", lower=1, integer=True)
    cutoff = _num(meta, "mrr_cutoff", lower=1, integer=True)
    _num(meta, "binary_relevance_threshold", lower=1, upper=2, integer=True)
    _num(meta, "document_count", lower=1, integer=True)
    _num(meta, "chunk_count", lower=1, integer=True)

    rows, per_variant, query_kinds = [], {v: set() for v in variants}, {}
    for raw in _read(root / "per_query.csv"):
        name, qid = raw.get("name"), raw.get("qid")
        if name not in variants or qid not in EXPECTED_QIDS or qid in per_variant[name]:
            raise ValueError("extra, unknown or duplicate query/variant")
        spec = variants[name]
        for field in VARIANT_KEYS:
            if raw.get(field) != ("" if spec[field] is None else str(spec[field])):
                raise ValueError("variant metadata mismatch: " + field)
        if raw.get("source_variant") not in variants:
            raise ValueError("unknown original run variant")
        kind = (raw.get("type"), raw.get("subtype", ""))
        if kind not in (("lexical",""), ("constrained",""), ("semantic","synonym"), ("semantic","no_overlap")):
            raise ValueError("invalid query group")
        if query_kinds.setdefault(qid, kind) != kind:
            raise ValueError("query group changed between variants")
        per_variant[name].add(qid)
        row = dict(raw)
        row.update({field: spec[field] for field in VARIANT_KEYS})
        for metric in METRICS:
            row[metric] = _num(raw, metric, upper=1)
        row["latency_ms"] = _num(raw, "latency_ms")
        row["known_relevant"] = _num(raw, "known_relevant", integer=True)
        row["unjudged_at_k"] = _num(raw, "unjudged_at_k", upper=k, integer=True)
        row["returned"] = _num(raw, "returned", upper=max(k, 10, cutoff), integer=True)
        ranked = json.loads(raw["ranking"])
        if (not isinstance(ranked, list) or not all(isinstance(d, str) and d.strip() for d in ranked)
                or len(ranked) != row["returned"] or len(set(ranked)) != len(ranked)):
            raise ValueError("invalid returned IDs")
        row["ranking"] = ranked
        rows.append(row)
    if any(ids != EXPECTED_QIDS for ids in per_variant.values()):
        raise ValueError("every variant must contain exactly the same 60 queries")
    counts = Counter(type_ for type_, subtype in query_kinds.values())
    subs = Counter(sub for _, sub in query_kinds.values() if sub)
    if counts != {"lexical":20,"semantic":20,"constrained":20} or subs != {"synonym":10,"no_overlap":10}:
        raise ValueError("wrong query group distribution")
    summary, stats = summarize(rows), paired_wilcoxon(rows)
    if any(row["n"] != EXPECTED_GROUP_COUNTS[row["query_group"]] for row in summary):
        raise ValueError("summary group size mismatch")
    _same_table(summary, _read(root / "summary.csv"), ("name", "query_group"))
    _same_table(stats, _read(root / "wilcoxon.csv"), ("a","b"))
    return meta, summary, stats


def _cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |",
                      *["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]])


def render_report(meta, summary, stats):
    k, mrr = meta["precision_recall_k"], meta["mrr_cutoff"]
    headers = ["Konfigürasyon", "n", f"P@{k}", f"R@{k}", "NDCG@10", f"MRR@{mrr}",
               "Ort. ms", "Medyan ms", "İlgili etiketi olmayan sorgu", f"Etiketsiz@{k} ort."]
    def row(r, label):
        return [label, r["n"], *[f"{r[m]:.4f}" for m in METRICS],
                f"{r['mean_latency_ms']:.2f}", f"{r['median_latency_ms']:.2f}",
                r["zero_known_relevant_queries"], f"{r['mean_unjudged_at_k']:.2f}"]
    doc = [
        "# TenderAI — Nihai deneyden üretilen tablolar",
        "Bu tablolar kayıtlı per-query sonuçlarıyla yeniden karşılaştırıldı; veri ve model "
        "kurulumunun doğruluğuna ilişkin bağımsız bir yeni deney değildir.",
        f"- Veri sürümü: {_cell(meta['dataset_decision']['dataset_id'])}; {meta['document_count']} ilan, {meta['chunk_count']} parça.",
        f"- Korpus SHA-256: `{meta['corpus_sha256']}`",
        f"- E5: {_cell(meta['e5_model'])} ({_cell(meta.get('e5_revision') or 'revizyon belirtilmemiş')})",
        f"- Cihaz: {_cell(meta['device_requested'])}; Python {_cell(meta['python'])}.",
        f"- İkili uygunluk eşiği: {meta['binary_relevance_threshold']}; süreler model yükleme hariç.",
        "Model revizyonları tam sabitlenmemişse sonuçlarda yeniden üretilebilirlik sınırlaması vardır."
        if meta.get("unpinned_model_revision") else "Model revizyonları deney kaydında belirtilmiştir.",
    ]
    for group in GROUPS:
        doc.extend(["", f"## Ana karşılaştırma — {group} (n={EXPECTED_GROUP_COUNTS[group]})",
                    _table(headers, [row(r, r["mode"]) for r in summary if r["family"]=="main" and r["query_group"]==group])])
    for family, title in (("rrf_k","RRF k"), ("rerank_depth","Yeniden sıralama derinliği"), ("reranker_model","Reranker modeli")):
        subset = [r for r in summary if r["family"]==family and r["query_group"]=="all"]
        def label(r):
            if family == "rrf_k": return f"k={r['rrf_k']}"
            if family == "rerank_depth": return f"derinlik={r['rerank_depth']}"
            return f"{r['reranker_model']}@{r['reranker_revision'] or 'unspecified'}"
        doc.extend(["", "## " + title, _table(headers, [row(r, label(r)) for r in subset])])
    doc.extend(["", "## Eşli Wilcoxon (NDCG@10)",
                _table(["A", "B", "n", "Sıfır olmayan çift", "Ort. B−A", "W", "p", "Holm p", "Not"],
                       [[r["a"],r["b"],r["n"],r["nonzero_pairs"],f"{r['mean_b_minus_a']:.4f}",
                         f"{r['statistic']:.4g}", f"{r['p_raw']:.4g}", f"{r['p_holm']:.4g}",r["note"]] for r in stats]),
                "", "Alt grup tabloları betimseldir. Skor farkları pratik önem ve etiketsiz aday kapsamı ile birlikte yorumlanmalıdır.",
                "Test setinde sonradan parametre seçildiyse tarama keşifsel olarak belirtilmelidir.",
                "Yöntem bölümündeki hipotez ve deney protokolü ile birlikte kullanın. Otomatik tablolar sonuç yorumunun yerine geçmez."])
    return "\n".join(doc) + "\n"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    meta, summary, stats = load_verified_run(args.run_dir)
    with args.output.open("x", encoding="utf-8") as f:
        f.write(render_report(meta, summary, stats))
    print("Report tables written:", args.output)


if __name__ == "__main__":
    main()
