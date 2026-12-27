"""Proje genelindeki yollar ve varsayılan ayarlar. Ortam değişkenleriyle ezilebilir."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
# Varsayılan nihai veri; örnek veriyle çalışmak için: TENDERAI_DATA_DIR=data/sample
PROCESSED = Path(os.getenv("TENDERAI_DATA_DIR", DATA / "processed")).resolve()
INDEX_DIR = DATA / "index"
QRELS_DIR = DATA / "qrels"
RESULTS_DIR = ROOT / "docs" / "results"

DOCS_FILE = PROCESSED / "docs.jsonl"
CHUNKS_FILE = PROCESSED / "chunks.jsonl"

# Modeller
EMBED_MODEL = os.getenv("TENDERAI_EMBED_MODEL", "intfloat/multilingual-e5-base")
RERANK_MODEL = os.getenv("TENDERAI_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
LLM_MODEL = os.getenv("TENDERAI_LLM_MODEL", "qwen3:8b")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# Arama
STEM_MODE = os.getenv("TENDERAI_STEM", "snowball")  # none | snowball | prefix5
BM25_K1 = 1.2
BM25_B = 0.75
RRF_K = 60
CHUNK_DEPTH = 200      # her yöntemden alınan chunk sayısı (dokümana indirgenmeden önce)
RERANK_DEPTH = 30      # cross-encoder'ın yeniden sıraladığı ilan sayısı


def model_slug(name: str) -> str:
    return name.replace("/", "__")
