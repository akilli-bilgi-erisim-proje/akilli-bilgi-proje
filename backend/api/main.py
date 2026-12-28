"""TenderAI arama API'si: arama motorunu açılışta bir kez yükler ve sorguları ona iletir."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query

from backend import config
from backend.retrieval.engine import SearchEngine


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