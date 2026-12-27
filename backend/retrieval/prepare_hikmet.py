"""Build the dense index or run the real integrated four-mode smoke test."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .. import config

from .dense import DenseRetriever, DEFAULT_MODEL
from .engine import Corpus, SearchEngine, MODES
from .rerank import DEFAULT_MODEL as DEFAULT_RERANKER


def _corpus_flags(parser):
    parser.add_argument("--docs", type=Path, required=True)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--dense-index", type=Path, required=True)
    parser.add_argument("--device", default="cpu")


def main():
    parser = ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    build = cmds.add_parser("build", help="Build actual E5+FAISS from frozen chunks")
    _corpus_flags(build)
    build.add_argument("--model", default=DEFAULT_MODEL)
    build.add_argument("--revision")
    build.add_argument("--batch-size", type=int, default=32)
    verify = cmds.add_parser("verify", help="Use actual BM25, FAISS and reranker")
    _corpus_flags(verify)
    verify.add_argument("--bm25-index", type=Path, required=True)
    verify.add_argument("--reranker-model", default=DEFAULT_RERANKER)
    verify.add_argument("--reranker-revision")
    verify.add_argument("--query", action="append", required=True)
    verify.add_argument("--k", type=int, default=10)
    verify.add_argument("--rerank-depth", type=int, default=config.RERANK_DEPTH)
    verify.add_argument("--candidate-depth", type=int, default=config.CHUNK_DEPTH)
    verify.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "build":
        if args.dense_index.exists():
            parser.error("dense-index directory must not exist (keep different corpus versions separate)")
        corpus = Corpus.from_jsonl(args.docs, args.chunks)
        dense = DenseRetriever.build(corpus.chunk_ids, corpus.texts, model_name=args.model,
                                     revision=args.revision, device=args.device,
                                     batch_size=args.batch_size)
        dense.save(args.dense_index)
        print(json.dumps({"docs": len(corpus.docs), "chunks": len(corpus.chunks),
                          "corpus_sha256": dense.fingerprint, "index": str(args.dense_index)}))
        return
    # Real loader verifies both indexes against the same exact texts and IDs.
    engine = SearchEngine.from_indexes(
        docs_path=args.docs, chunks_path=args.chunks, bm25_index_path=args.bm25_index,
        dense_index_path=args.dense_index, device=args.device,
        reranker_model=args.reranker_model, reranker_revision=args.reranker_revision,
        candidate_depth=args.candidate_depth, rerank_depth=args.rerank_depth,
    )
    results = [engine.compare(query, args.k) for query in args.query]
    if not any(all(r["modes"][mode]["results"] for mode in MODES) for r in results):
        raise RuntimeError("none of the smoke queries returned results in all four modes; choose a known lexical match and investigate")
    fingerprint = engine.dense.fingerprint
    payload = {"real_integrated_smoke": True, "not_benchmark": True,
               "corpus_sha256": fingerprint, "docs": len(engine.corpus.docs),
               "chunks": len(engine.corpus.chunks), "query_count": len(results),
               "e5_model": engine.dense.model_name, "e5_revision": engine.dense.revision,
               "reranker_model": engine.reranker.model_name,
               "reranker_revision": engine.reranker.revision, "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Never overwrite an earlier trace inadvertently.
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
    print(f"Integrated smoke saved: {args.output} ({fingerprint})")


if __name__ == "__main__":
    main()
