"""BM25 indeksini oluşturur ve yeniden yükleyerek doğrular.

Kullanım:
    uv run python -m backend.retrieval.build_bm25                 # snowball
    uv run python -m backend.retrieval.build_bm25 --stem all      # none, snowball, prefix5
    uv run python -m backend.retrieval.build_bm25 --query "malzeme alımı"
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend import config
from backend.retrieval.bm25 import BM25Retriever

STEM_MODES = ("none", "snowball", "prefix5")


def read_chunks(path: Path) -> tuple[list[str], list[str]]:
    with path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    ids = [r["chunk_id"] for r in rows]
    if not ids:
        raise ValueError(f"{path}: parça yok")
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path}: tekrar eden chunk_id var")
    return ids, [r["text"] for r in rows]


def main() -> None:
    ap = argparse.ArgumentParser(description="BM25 indeksini oluşturur.")
    ap.add_argument("--chunks", type=Path, default=config.CHUNKS_FILE)
    ap.add_argument("--index-dir", type=Path, default=config.INDEX_DIR)
    ap.add_argument("--stem", choices=(*STEM_MODES, "all"), default=config.STEM_MODE)
    ap.add_argument("--query", help="indeksi denemek için örnek sorgu")
    args = ap.parse_args()

    ids, texts = read_chunks(args.chunks)
    for mode in STEM_MODES if args.stem == "all" else (args.stem,):
        path = args.index_dir / f"bm25_{mode}"
        BM25Retriever.build(ids, texts, mode).save(path)
        loaded = BM25Retriever.load(path, ids, texts)
        print(f"BM25 ({mode}): {len(ids)} parça -> {path}")
        print(f"  veri SHA-256: {loaded.fingerprints['data_sha256']}")
        if args.query:
            for chunk_id, score in loaded.search(args.query, 5):
                print(f"  {score:.3f}  {chunk_id}")


if __name__ == "__main__":
    main()
