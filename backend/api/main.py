"""TenderAI API'si: arama motorunu açılışta bir kez yükler; arama, karşılaştırma ve soru-cevap isteklerini cevaplar."""
import json
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend import config
from backend.rag.generator import cited_numbers, stream_answer
from backend.retrieval.engine import SearchEngine

logger = logging.getLogger(__name__)

# En uzun 5 ihale yaklaşık 2.800 token tutuyor. Daha fazlası Ollama'nın varsayılan 4.096 sınırını aşabilir,
# bu durumda Ollama hata vermeden kaynakların bir kısmını atar.
MAX_SOURCES = 5


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Modeller her aramada değil, sunucu açılırken bir kez yüklenir.
    app.state.engine = SearchEngine.from_indexes(
        docs_path=config.DOCS_FILE,
        chunks_path=config.CHUNKS_FILE,
        bm25_index_path=config.INDEX_DIR / f"bm25_{config.STEM_MODE}",
        dense_index_path=config.INDEX_DIR / "dense_e5",
    )
    yield


app = FastAPI(title="TenderAI", lifespan=lifespan)


@app.get("/api/search")
def search(q: str, mode: str = "hybrid", k: int = Query(10, ge=1, le=20)):
    """Tek bir yöntemle arama yapar."""
    try:
        return app.state.engine.search(q, mode, k)
    except ValueError as error:
        raise HTTPException(400, str(error))


@app.get("/api/compare")
def compare(q: str, k: int = Query(10, ge=1, le=20)):
    """Aynı sorguyu dört yöntemle çalıştırır."""
    try:
        return app.state.engine.compare(q, k)
    except ValueError as error:
        raise HTTPException(400, str(error))


@app.get("/api/ask")
def ask(q: str, k: int = Query(MAX_SOURCES, ge=1, le=MAX_SOURCES)):
    """Soruyla ilgili ihaleleri bulur ve yalnızca onlara dayanan bir cevap üretir.

    Cevap beklemeden görünsün diye satır satır JSON gönderilir: önce `sources` (bulunan ihaleler),
    sonra `text` (cevabın parçaları), en son `cited` (cevapta geçen kaynak numaraları) veya `error`.
    """
    try:
        sources = app.state.engine.search(q, "hybrid_rerank", k)["results"]
    except ValueError as error:
        raise HTTPException(400, str(error))
    return StreamingResponse(answer_lines(q, sources), media_type="application/x-ndjson")


def answer_lines(question: str, sources: list[dict]) -> Iterator[str]:
    yield json_line(sources=sources)
    answer = ""
    try:
        for text in stream_answer(question, sources):
            answer += text
            yield json_line(text=text)
    except (httpx.HTTPError, RuntimeError):
        # Cevap gönderilmeye başladığı için artık HTTP hata kodu dönülemez, hata da satır olarak gider.
        logger.exception("Cevap üretilemedi")
        yield json_line(error=f"Cevap üretilemedi. Ollama açık ve {config.LLM_MODEL} modeli indirilmiş olmalı.")
        return
    yield json_line(cited=cited_numbers(answer, len(sources)))


def json_line(**data) -> str:
    return json.dumps(data, ensure_ascii=False) + "\n"
