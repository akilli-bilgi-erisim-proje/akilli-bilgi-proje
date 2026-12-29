"""Gövdeleme deneyi: BM25 ve hibrit aramada none, snowball ve prefix5 karşılaştırması.

Üç seçenek aynı veri, sorgu, puan ve dense indeksle ölçülür; yalnızca BM25 indeksi değişir.
Ölçümler Hikmet'in run_experiments modülünden gelir, böylece ana deneyle aynı biçimde hesaplanır.

Çıktı (--output-dir):
    per_query.csv        her sorgunun sonucu
    summary.csv          sorgu gruplarına göre ortalamalar
    wilcoxon.csv         seçeneklerin NDCG@10 farkları için eşleştirilmiş test
    run_metadata.json    girdilerin özetleri ve ayarlar

Kesinlik, duyarlılık ve MRR iki eşikle verilir: 1 (1 ve 2 puanı ilgili) ve 2 (yalnızca 2 puanı ilgili).
NDCG puanların derecesini kullandığı için eşikten etkilenmez.

Girdiler etiketleme havuzuyla uyuşmuyorsa veya ilk 10 sonuçta puansız ihale varsa sonuç yazılmaz.
Yazılan çıktı `labeling check` ile de denetlenebilir.

Kullanım:
    uv run python -m backend.eval.run_stemming --output-dir docs/results/govdeleme
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from statistics import fmean

from backend import config
from backend.eval.dataset_gate import validate_final_dataset
from backend.eval.labeling import STEM_MODES, file_sha256, find_problems, load_pool, load_qrels
from backend.eval.query_checks import validate_no_overlap_queries
from backend.eval.run_experiments import (Variant, _packages, _read_jsonl, _sha, _write_csv, evaluate_variant,
                                          summarize, validate_final_inputs)
from backend.retrieval.dense import DenseRetriever  # FAISS'ten önce yüklenmelidir (macOS)
from backend.retrieval.bm25 import BM25Retriever
from backend.retrieval.engine import Corpus, SearchEngine
from backend.retrieval.text_tr import analyze

MODES = ("bm25", "hybrid")
THRESHOLDS = (1, 2)


def variants(engines: dict[str, SearchEngine]) -> dict[str, list[Variant]]:
    """Gövdeleme seçeneği başına ölçülen ayarlar. Yeniden sıralama kullanılmadığı için modeli boştur."""
    return {stem: [Variant(f"{mode}_{stem}", "stem", mode, engine.rrf_k, engine.rerank_depth, "") for mode in MODES]
            for stem, engine in engines.items()}


def run_stemming(engines: dict[str, SearchEngine], queries: list[dict], qrels: dict) -> tuple[list[dict], list[dict]]:
    """Her gövdeleme seçeneğini iki yöntem ve iki eşikle ölçer; sorgu bazında ve özet satırları döndürür."""
    per_query, summary = [], []
    for threshold in THRESHOLDS:
        rows = []
        for stem, specs in variants(engines).items():
            for spec in specs:
                rows += [{**row, "stem": stem} for row in
                         evaluate_variant(engines[stem], spec, queries, qrels, threshold=threshold, warmup=False)]
        stems = {row["name"]: row["stem"] for row in rows}
        per_query += [{"threshold": threshold, **row} for row in rows]
        summary += [{"threshold": threshold, "stem": stems[row["name"]], **row} for row in summarize(rows)]
    return per_query, summary


def compare_stems(per_query: list[dict]) -> list[dict]:
    """Seçenekleri her yöntemde ikişer ikişer karşılaştırır (iki yönlü Wilcoxon, altı test için Holm düzeltmesi)."""
    from scipy.stats import wilcoxon

    ndcg: dict[tuple[str, str], dict[str, float]] = {}
    for row in per_query:
        ndcg.setdefault((row["mode"], row["stem"]), {})[row["qid"]] = row["ndcg_at_10"]
    result = []
    for mode in MODES:
        for a, b in combinations([stem for m, stem in ndcg if m == mode], 2):
            first, second = ndcg[mode, a], ndcg[mode, b]
            # Yuvarlama, hesap hatasından doğan çok küçük farkların gerçek fark sayılmasını önler.
            differences = [round(second[qid] - first[qid], 12) for qid in sorted(first)]
            changed = sum(d != 0 for d in differences)
            p = float(wilcoxon(differences, zero_method="wilcox").pvalue) if changed else 1.0
            result.append({"mode": mode, "a": a, "b": b, "n": len(differences), "changed_queries": changed,
                           "b_better": sum(d > 0 for d in differences), "mean_b_minus_a": fmean(differences), "p_raw": p})
    largest = 0.0
    for i, row in enumerate(sorted(result, key=lambda row: row["p_raw"])):
        largest = max(largest, min(1.0, (len(result) - i) * row["p_raw"]))
        row["p_holm"] = largest
    return result


def build_metadata(engines: dict[str, SearchEngine], dense, hashes: dict, device: str) -> dict:
    """Girdilerin ve ayarların kaydı. Alan adları run_experiments çıktısıyla aynıdır, `labeling check` ikisini de okur."""
    return {"dataset_hashes": hashes, "corpus_sha256": dense.fingerprint, "e5_model": dense.model_name,
            "e5_revision": dense.revision, "variants": [asdict(v) for specs in variants(engines).values() for v in specs],
            "bm25_k1": config.BM25_K1, "bm25_b": config.BM25_B, "candidate_depth_chunks": config.CHUNK_DEPTH,
            "precision_recall_k": 10, "thresholds": THRESHOLDS, "device_requested": device, "packages": _packages()}


def to_markdown(summary: list[dict]) -> str:
    """Rapordaki gövdeleme tablosu: bütün sorgular, eşik 1 ve 2."""
    rows = {(row["mode"], row["stem"], row["threshold"]): row for row in summary if row["query_group"] == "all"}
    lines = ["| Yöntem | Gövdeleme | NDCG@10 | MRR (≥1) | MRR (=2) | Kesinlik@10 (≥1) | Kesinlik@10 (=2) |",
             "|---|---|---|---|---|---|---|"]
    for (mode, stem, threshold), row in sorted(rows.items(), key=lambda item: MODES.index(item[0][0])):
        if threshold == 1:
            strict = rows[mode, stem, 2]
            values = (row["ndcg_at_10"], row["mrr"], strict["mrr"], row["precision_at_k"], strict["precision_at_k"])
            lines.append(f"| {mode} | `{stem}` | " + " | ".join(f"{v:.3f}".replace(".", ",") for v in values) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gövdeleme seçeneklerini karşılaştırır.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--qrels-dir", type=Path, default=config.QRELS_DIR)
    parser.add_argument("--index-dir", type=Path, default=config.INDEX_DIR)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    if args.output_dir.exists():
        parser.error("çıktı klasörü zaten var, farklı deneyler karışmasın diye üzerine yazılmaz")

    manifest = config.PROCESSED / "dataset_manifest.json"
    inputs = {"docs": config.DOCS_FILE, "chunks": config.CHUNKS_FILE, "dataset_manifest": manifest,
              "queries": args.qrels_dir / "queries.jsonl", "qrels": args.qrels_dir / "qrels.json",
              "dense_index": args.index_dir / "dense_e5"}
    bm25_paths = {stem: args.index_dir / f"bm25_{stem}" for stem in STEM_MODES}

    def input_hashes() -> dict:
        return {**{name: _sha(path) for name, path in inputs.items()},
                "bm25_index": {stem: _sha(path) for stem, path in bm25_paths.items()}}

    hashes = input_hashes()
    load_pool(args.qrels_dir)  # Veri veya sorgular havuzdan sonra değiştiyse hata verir.
    pool_info = json.loads((args.qrels_dir / "pool.json").read_text(encoding="utf-8"))
    validate_final_dataset(manifest, config.DOCS_FILE, config.CHUNKS_FILE)
    corpus = Corpus.from_jsonl(config.DOCS_FILE, config.CHUNKS_FILE)
    queries, qrels = _read_jsonl(inputs["queries"]), load_qrels(args.qrels_dir)
    validate_final_inputs(queries, qrels, set(corpus.docs))
    validate_no_overlap_queries(queries, list(corpus.chunks.values()), analyze)

    dense = DenseRetriever.load(inputs["dense_index"], corpus.chunk_ids, corpus.texts, device=args.device)
    engines = {}
    for stem in STEM_MODES:
        bm25 = BM25Retriever.load(bm25_paths[stem], corpus.chunk_ids, texts=corpus.texts)
        if bm25.stem_mode != stem:
            raise ValueError(f"bm25_{stem} klasöründe {bm25.stem_mode} indeksi var")
        # Yeniden sıralama bu deneyde kullanılmaz.
        engines[stem] = SearchEngine(corpus, bm25, dense, reranker=None)
    per_query, summary = run_stemming(engines, queries, qrels)
    tests = compare_stems(per_query)
    if hashes != input_hashes():
        raise RuntimeError("girdiler deney sırasında değişti, sonuçlar yazılmadı")
    metadata = build_metadata(engines, dense, hashes, args.device)
    files = {name: file_sha256(inputs[name]) for name in ("queries", "qrels")}
    if problems := find_problems(pool_info, metadata, per_query, files):
        raise SystemExit("Sonuçlar yazılmadı, deney etiketleme havuzuyla uyumlu değil:\n- " + "\n- ".join(problems))

    args.output_dir.mkdir(parents=True)
    _write_csv(args.output_dir / "per_query.csv", per_query)
    _write_csv(args.output_dir / "summary.csv", summary)
    _write_csv(args.output_dir / "wilcoxon.csv", tests)
    (args.output_dir / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(to_markdown(summary))
    print(f"\nKaydedildi: {args.output_dir}")


if __name__ == "__main__":
    main()
