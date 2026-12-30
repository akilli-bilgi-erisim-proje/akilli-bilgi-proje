"""Büyük harf denemesi: modeller ihale metinlerini küçük harfle okusaydı sıralama nasıl değişirdi?

İhale başlıklarının çoğu büyük harflidir. BM25 metni küçük harfe çevirir; E5 ve yeniden sıralama modeli ise metni
veride yazıldığı gibi okur. Burada yalnızca modellerin okuduğu metnin yazımı değişir, diğer her şey ana deneydeki gibidir.

Bu, ana deneyden sonra yapılan bir ek denemedir. Küçük harfli indeks yalnızca bellekte kurulur; projenin indeksleri ve
ana sonuçlar değişmez. Yeni sıralamalarda etiketleme havuzuna girmemiş, puansız ihaleler çıkar. Bunlar ilgisiz sayılır
ve sayıları yazılır. Değerler bu yüzden yaklaşıktır ve istatistik testi yapılmaz.

Çıktı: docs/results/buyuk_harf.json

Kullanım (iki indeks de nihai veriyle kurulmuş olmalı):
    uv run python -m backend.eval.run_casing --output <yeni dosya>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import fmean

from backend import config
from backend.eval.labeling import file_sha256, load_pool, load_qrels, write_atomic
from backend.eval.run_experiments import Variant, _packages, evaluate_variant
from backend.retrieval.bm25 import BM25Retriever
from backend.retrieval.dense import DenseRetriever
from backend.retrieval.engine import Corpus, SearchEngine
from backend.retrieval.rerank import CrossEncoderReranker
from backend.retrieval.text_tr import tr_lower

TEXTS = {"original": "olduğu gibi", "e5_lower": "E5'e küçük harfle", "both_lower": "iki modele de küçük harfle"}
EXAMPLE_TITLE = "KESİNTİSİZ GÜÇ KAYNAĞI ALIMI"
EXAMPLES = {  # raporun 8.2 bölümündeki sorgular ve onlara uyan ihaleler (sorguların hedef ihaleleri de bunların içindedir)
    "q09": ["1350", "1731", "3114", "3466", "3761", "6055"],
    "q29": ["1547", "3798", "3818"],
    "q30": ["57", "1880", "6493"],
}


def is_uppercase(title: str) -> bool:
    """Harflerinin %90'ından fazlası büyükse başlık büyük harfli sayılır."""
    letters = [char for char in title if char.isalpha()]
    return sum(char.isupper() for char in letters) > 0.9 * len(letters)


def lowercase(corpus: Corpus) -> Corpus:
    """Aynı ihaleler; yalnızca modellerin okuduğu parça metinleri küçük harflidir."""
    return Corpus(list(corpus.docs.values()), [{**chunk, "text": tr_lower(chunk["text"])} for chunk in corpus.chunks.values()])


def make_engines(corpus: Corpus, bm25, dense: DenseRetriever, reranker) -> dict[tuple[str, str], SearchEngine]:
    """(metin, yöntem) başına bir arama motoru. BM25 metni zaten küçük harfe çevirdiği için hep aynı indeksi kullanır."""
    lower = lowercase(corpus)
    lower_dense = DenseRetriever.build(lower.chunk_ids, lower.texts, model_name=dense.model_name, revision=dense.revision,
                                       encoder=dense.encoder)
    original = SearchEngine(corpus, bm25, dense, reranker)
    e5_lower = SearchEngine(corpus, bm25, lower_dense, reranker)  # yeniden sıralama modeli metni olduğu gibi okur
    both_lower = SearchEngine(lower, bm25, lower_dense, reranker)
    modes = ("dense", "hybrid", "hybrid_rerank")
    return {**{("original", mode): original for mode in modes}, **{("e5_lower", mode): e5_lower for mode in modes},
            ("both_lower", "hybrid_rerank"): both_lower}


def measure(engines: dict[tuple[str, str], SearchEngine], queries: list[dict], qrels: dict) -> list[dict]:
    """Her ayarın NDCG@10 ortalamasını ve ilk 10 sonuçlarındaki puansız ihale sayısını verir."""
    results = []
    for (text, mode), engine in engines.items():
        spec = Variant(f"{mode}_{text}", "casing", mode, engine.rrf_k, engine.rerank_depth, config.RERANK_MODEL)
        rows = evaluate_variant(engine, spec, queries, qrels, warmup=False)  # puansız ihaleyi 0 sayar
        results.append({"text": text, "mode": mode, "ndcg_at_10": fmean(row["ndcg_at_10"] for row in rows),
                        "unjudged": sum(row["unjudged_at_k"] for row in rows), "returned": sum(row["returned"] for row in rows),
                        "per_query": {row["qid"]: round(row["ndcg_at_10"], 6) for row in rows}})
    return results


def docs_to_rank(queries: dict[str, dict]) -> dict[str, list[str]]:
    """Anlamsal sırası yazılacak ihaleler: rapordaki örneklerde uyan bütün ihaleler, diğer sorgularda hedef ihale."""
    return {qid: EXAMPLES.get(qid, [query["target_doc_id"]]) for qid, query in queries.items() if query.get("target_doc_id")}


def dense_ranks(engine: SearchEngine, query: str, doc_ids: list[str]) -> dict[str, int]:
    """İhalelerin anlamsal aramadaki sırası. Arama 200 adayda durduğu için burada bütün ihaleler sıralanır."""
    chunks = engine.corpus.chunks
    order = list(dict.fromkeys(chunks[chunk_id]["doc_id"] for chunk_id, _ in engine.dense.search(query, k=len(chunks))))
    return {doc_id: order.index(doc_id) + 1 for doc_id in doc_ids}


def to_markdown(result: dict) -> str:
    lines = ["| Modellerin okuduğu metin | Yöntem | NDCG@10 | Puansız sonuç |", "|---|---|---|---|"]
    lines += [f"| {TEXTS[row['text']]} | {row['mode']} | {row['ndcg_at_10']:.3f} | {row['unjudged']}/{row['returned']} |"
              for row in result["results"]]
    lines += ["", "| Sorgu | İhale | Anlamsal sıra (olduğu gibi) | Anlamsal sıra (küçük harfle) |", "|---|---|---|---|"]
    lines += [f"| {qid} | {doc_id} | {rank} | {ranks['e5_lower'][doc_id]} |"
              for qid, ranks in result["dense_ranks"].items() for doc_id, rank in ranks["original"].items()]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Modellere küçük harfli metin vermenin etkisini ölçer.")
    parser.add_argument("--output", type=Path, default=config.RESULTS_DIR / "buyuk_harf.json")
    parser.add_argument("--device", default="cpu", help="cpu, mps (Apple işlemcili Mac) veya cuda")
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f"{args.output} zaten var. Üzerine yazılmaz, --output ile yeni bir dosya adı verin.")

    # Veri, sorgular veya puanlar etiketlemeden sonra değiştiyse ilk iki satır hata verir.
    queries, docs, _ = load_pool(config.QRELS_DIR)
    qrels = load_qrels(config.QRELS_DIR)
    revisions = json.loads((config.QRELS_DIR / "pool.json").read_text(encoding="utf-8"))["reranker_revisions"]
    corpus = Corpus.from_jsonl(config.DOCS_FILE, config.CHUNKS_FILE)
    dense = DenseRetriever.load(config.INDEX_DIR / "dense_e5", corpus.chunk_ids, corpus.texts, device=args.device)
    bm25 = BM25Retriever.load(config.INDEX_DIR / f"bm25_{config.STEM_MODE}", corpus.chunk_ids, texts=corpus.texts)
    reranker = CrossEncoderReranker(revision=revisions[config.RERANK_MODEL], device=args.device)
    engines = make_engines(corpus, bm25, dense, reranker)

    result = {
        "settings": {"e5_model": dense.model_name, "e5_revision": dense.revision, "reranker_model": config.RERANK_MODEL,
                     "reranker_revision": reranker.revision, "corpus_sha256": dense.fingerprint,
                     "qrels_sha256": file_sha256(config.QRELS_DIR / "qrels.json"), "device": args.device, "packages": _packages()},
        "titles": {"uppercase": sum(is_uppercase(doc["title"]) for doc in docs.values()), "total": len(docs)},
        "tokens": {title: len(dense.encoder.tokenizer.tokenize(title)) for title in (EXAMPLE_TITLE, tr_lower(EXAMPLE_TITLE))},
        "results": measure(engines, list(queries.values()), qrels),
        "dense_ranks": {qid: {text: dense_ranks(engines[text, "dense"], queries[qid]["query"], doc_ids)
                              for text in ("original", "e5_lower")} for qid, doc_ids in docs_to_rank(queries).items()},
    }
    write_atomic(args.output, json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    print(to_markdown(result))
    print(f"\nKaydedildi: {args.output}")


if __name__ == "__main__":
    main()
