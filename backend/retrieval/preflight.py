"""Read-only backend readiness check before real model smoke testing.

No model downloads, no label creation, no inference, no final experiments.
A green check means ready to attempt real integrated smoke, not that it passed.
"""
from __future__ import annotations

from argparse import ArgumentParser
from hashlib import sha256
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import platform
import sys

from ..eval.dataset_gate import file_sha256, validate_dataset_decision
from .engine import Corpus

DEPENDENCIES = {
    "numpy": "numpy", "scipy": "scipy", "torch": "torch",
    "sentence_transformers": "sentence-transformers", "faiss": "faiss-cpu",
}


def ordered_hash(corpus: Corpus) -> str:
    h = sha256()
    for cid, text in zip(corpus.chunk_ids, corpus.texts):
        h.update((json.dumps([cid, text], ensure_ascii=False) + "\n").encode("utf-8"))
    return h.hexdigest()


def check_dense_manifest(index_dir: Path, corpus: Corpus) -> dict:
    index_dir = Path(index_dir)
    meta = json.loads((index_dir / "manifest.json").read_text(encoding="utf-8"))
    if (meta.get("format") != 2 or meta.get("hash_scheme") != "ordered-json-utf8-lf-v1"
            or meta.get("corpus_sha256") != ordered_hash(corpus)):
        raise ValueError("dense index has wrong corpus/hash scheme")
    if meta.get("count") != len(corpus.chunk_ids) or type(meta.get("dimension")) is not int or meta["dimension"] < 1:
        raise ValueError("dense index count/dimension mismatch")
    if not isinstance(meta.get("model"), str) or not meta["model"].strip():
        raise ValueError("dense index model is missing")
    if meta.get("index_sha256") != file_sha256(index_dir / "index.faiss"):
        raise ValueError("dense index file checksum mismatch")
    return meta


def readiness(*, docs_path: Path, chunks_path: Path, dataset_manifest: Path,
              purpose: str = "development", bm25_index: Path | None = None,
              dense_index: Path | None = None) -> dict:
    checks = []
    def add(name, ok, detail):
        checks.append({"check": name, "status": "pass" if ok else "blocked", "detail": detail})
    add("python", sys.version_info[:2] == (3,12), f"{platform.python_version()} (team target: 3.12)")
    modules = {}
    for module, package in DEPENDENCIES.items():
        try:
            loaded = import_module(module)
            try:
                ver = version(package)
            except PackageNotFoundError:
                ver = str(getattr(loaded, "__version__", "unknown distribution"))
            modules[module] = loaded
            add("dependency:" + module, True, ver)
        except Exception as exc:
            add("dependency:" + module, False, f"{type(exc).__name__}: {exc}")
    corpus = None
    meta = None
    try:
        decision = validate_dataset_decision(dataset_manifest, docs_path, chunks_path, purpose=purpose)
        add("dataset_decision", True, f"{decision['dataset_id']} ({purpose})")
        corpus = Corpus.from_jsonl(docs_path, chunks_path)
        fingerprint = ordered_hash(corpus)
        if decision.get("corpus_sha256") is not None and decision["corpus_sha256"] != fingerprint:
            raise ValueError("declared corpus SHA-256 does not match ordered content")
        if decision.get("doc_count") is not None and decision["doc_count"] != len(corpus.docs):
            raise ValueError("declared document count mismatch")
        if decision.get("chunk_count") is not None and decision["chunk_count"] != len(corpus.chunks):
            raise ValueError("declared chunk count mismatch")
        add("corpus_schema_hash", True, {"documents": len(corpus.docs), "chunks": len(corpus.chunks), "corpus_sha256": fingerprint})
    except Exception as exc:
        add("corpus_and_decision", False, f"{type(exc).__name__}: {exc}")
        corpus = None

    try:
        from .text_tr import analyze
        # Verify the actual function works in both agreed modes, not linguistic
        # performance or the final no_overlap queries.
        for mode in ("snowball", "prefix5"):
            terms = analyze("personel taşıma", mode=mode)
            if not isinstance(terms, list) or not terms or not all(isinstance(t, str) for t in terms):
                raise ValueError(f"unexpected output for {mode}")
        add("enes_analyze", True, "snowball and prefix5 callable")
    except Exception as exc:
        add("enes_analyze", False, f"{type(exc).__name__}: {exc}")
    try:
        from .bm25 import BM25Retriever
        if corpus is None or bm25_index is None:
            raise ValueError("approved corpus and BM25 index path required")
        retriever = BM25Retriever.load(bm25_index, corpus.chunk_ids, texts=corpus.texts)
        if not callable(getattr(retriever, "search", None)):
            raise ValueError("BM25 search missing")
        add("bm25_index_load", True, "loaded with ordered IDs and texts")
    except Exception as exc:
        add("bm25_index_load", False, f"{type(exc).__name__}: {exc}")

    try:
        if corpus is None or dense_index is None:
            raise ValueError("approved corpus and dense index directory required")
        meta = check_dense_manifest(dense_index, corpus)
        add("dense_manifest", True, {"model": meta["model"], "revision": meta.get("revision"),
                                     "count": meta["count"], "dimension": meta["dimension"]})
        if "faiss" not in modules:
            raise ValueError("FAISS import unavailable")
        data = modules["numpy"].fromfile(dense_index / "index.faiss", dtype="uint8")
        index = modules["faiss"].deserialize_index(data)
        if index.ntotal != len(corpus.chunk_ids) or index.d != meta["dimension"]:
            raise ValueError("loaded FAISS shape mismatch")
        add("faiss_index_load", True, "index shape verified without loading E5")
    except Exception as exc:
        add("dense_index_load", False, f"{type(exc).__name__}: {exc}")

    blocked = any(c["status"] == "blocked" for c in checks)
    return {
        "state": "BLOCKED" if blocked else "READY_TO_RUN_REAL_SMOKE",
        "purpose": purpose, "platform": platform.platform(),
        "real_inference": "NOT_RUN", "model_weights": "NOT_VERIFIED",
        "frontend_build": "NOT_RUN", "checks": checks,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, required=True)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument("--dataset-manifest", type=Path, required=True)
    parser.add_argument("--purpose", choices=("development", "final"), default="development")
    parser.add_argument("--bm25-index", type=Path)
    parser.add_argument("--dense-index", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = readiness(docs_path=args.docs, chunks_path=args.chunks, dataset_manifest=args.dataset_manifest,
                       purpose=args.purpose, bm25_index=args.bm25_index, dense_index=args.dense_index)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    raise SystemExit(2 if report["state"] == "BLOCKED" else 0)


if __name__ == "__main__":
    main()
