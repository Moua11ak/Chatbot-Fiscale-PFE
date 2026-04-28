"""
FastAPI — RAG Fiscal DGI
GET  /          → interface chat (HTML)
POST /api/chat  → pipeline RAG complet
GET  /api/health
GET  /api/stats

Lancement :
    uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
"""
import sys
import time
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from loguru import logger

sys.path.insert(0, str(Path(__file__).parent.parent))

from retrieval.hybrid_retriever import HybridRetriever
from generation.prompt_builder import build_rag_prompt, chunk_context_string, SYSTEM_PROMPT
from generation.llm_client import get_llm_response
from ingestion.embedder import test_connection, get_stats
from config.settings import LLM_PROVIDER, LLM_MODEL

from api.schemas import (
    ChatRequest, ChatResponse, ChunkInfo,
    HealthResponse, StatsResponse,
    AnnotateRequest, LogEntry,
)
from storage.qa_log import init_table, log_qa, annotate, get_logs, export_ragas

# ── Singleton retriever ────────────────────────────────────────────────────────

_retriever: HybridRetriever = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _retriever
    logger.info("Demarrage API — chargement HybridRetriever...")
    _retriever = HybridRetriever()
    init_table()
    logger.success(
        f"API prete  |  corpus={_retriever.bm25.corpus_size} chunks  "
        f"|  reranker={'on' if _retriever.reranker else 'off'}"
    )
    yield
    logger.info("Arret API")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="RAG Fiscal DGI",
    description="Assistant juridique et fiscal — DGI Tunisie",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Interface HTML ─────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def index():
    html = Path(__file__).parent / "chat.html"
    return HTMLResponse(content=html.read_text(encoding="utf-8"))


# ── API Endpoints ─────────────────────────────────────────────────────────────

@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    if _retriever is None:
        raise HTTPException(status_code=503, detail="Retriever non initialise")

    t0 = time.perf_counter()
    chunks = _retriever.retrieve(
        query=request.question,
        top_k=request.top_k,
        top_n=request.top_n,
    )
    latency_retrieval = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    prompt = build_rag_prompt(request.question, chunks, [])
    answer = get_llm_response(prompt, system_prompt=SYSTEM_PROMPT)
    latency_generation = (time.perf_counter() - t1) * 1000

    chunk_infos = [
        ChunkInfo(
            source_file=c.get("source_file", ""),
            context=chunk_context_string(c),
            excerpt=(c.get("text") or "")[:200],
            rerank_score=c.get("rerank_score"),
            rrf_score=c.get("rrf_score"),
            score=c.get("score"),
            est_abroge=c.get("est_abroge", False),
        )
        for c in chunks
    ]

    # Persister dans qa_logs
    record_id = log_qa(
        question=request.question,
        answer=answer,
        chunks=chunk_infos,
        langue=request.langue,
        top_k=request.top_k,
        top_n=request.top_n,
        latency_retrieval_ms=round(latency_retrieval, 1),
        latency_generation_ms=round(latency_generation, 1),
        provider=LLM_PROVIDER,
        model=LLM_MODEL,
    )

    logger.info(
        f"Chat id={record_id} | '{request.question[:60]}' "
        f"| {latency_retrieval:.0f}ms retrieval + {latency_generation:.0f}ms generation"
    )

    return ChatResponse(
        log_id=record_id,
        answer=answer,
        chunks=chunk_infos,
        n_chunks=len(chunks),
        latency_retrieval_ms=round(latency_retrieval, 1),
        latency_generation_ms=round(latency_generation, 1),
        provider=LLM_PROVIDER,
        model=LLM_MODEL,
    )


@app.get("/api/health", response_model=HealthResponse)
def health():
    db_ok = test_connection()
    corpus_size = _retriever.bm25.corpus_size if _retriever else 0
    reranker = (
        _retriever.reranker.model_name
        if _retriever and _retriever.reranker
        else "off"
    )
    return HealthResponse(
        status="ok" if (db_ok and _retriever) else "degraded",
        db_connected=db_ok,
        corpus_size=corpus_size,
        reranker=reranker,
    )


@app.get("/api/stats", response_model=StatsResponse)
def stats():
    try:
        s = get_stats()
        return StatsResponse(**s)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/logs", response_model=List[LogEntry])
def logs(limit: int = 100, golden: bool = False):
    """Retourne les derniers logs Q/R (tous ou uniquement les dorés)."""
    from typing import List as _List
    try:
        return get_logs(limit=limit, only_golden=golden)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/api/logs/{log_id}/annotate")
def annotate_log(log_id: int, body: AnnotateRequest):
    """Ajoute une réponse de référence et marque l'entrée comme dorée."""
    try:
        annotate(log_id, body.ground_truth, body.is_golden)
        return {"ok": True, "log_id": log_id, "is_golden": body.is_golden}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/export/ragas")
def export(golden_only: bool = True):
    """
    Exporte les paires Q/R au format RAGAS.
    golden_only=true  → uniquement les entrées validées par un expert.
    golden_only=false → tout le log (évaluation automatique sans ground_truth).
    """
    try:
        return export_ragas(only_golden=golden_only)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
