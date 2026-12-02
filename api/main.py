"""
FastAPI — RAG Fiscal DGI
GET  /          → interface chat (HTML)
POST /api/chat  → pipeline RAG complet
GET  /api/health
GET  /api/stats

Lancement :
    uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
"""
import os
import sys
import re
import time
import json
import uuid
import asyncio
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager
from urllib.parse import quote

from typing import List, Tuple, Dict

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks, Depends, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from loguru import logger

sys.path.insert(0, str(Path(__file__).parent.parent))

from retrieval.hybrid_retriever import HybridRetriever
from generation.prompt_builder import build_rag_prompt, chunk_context_string, SYSTEM_PROMPT
from generation.llm_client import (
    get_llm_response, reformulate_query, get_llm_response_stream,
    is_arabic, translate_query,
)
from ingestion.embedder import init_db, test_connection, get_stats, embed_chunks, upsert_chunks, get_model
from config.settings import (
    LLM_PROVIDER, LLM_MODEL,
    DATA_RAW_FR_DIR, DATA_RAW_AR_DIR, DATA_RAW_OTHERS_DIR,
)

from api.schemas import (
    ChatRequest, ChatResponse, ChunkInfo, PrepareResponse,
    HealthResponse, StatsResponse, AnalyticsResponse, AlertItem,
    AnnotateRequest, LogEntry,
    LoginRequest, RegisterRequest, VerifyEmailRequest, MeResponse, UserResponse,
)
from api.auth import (
    hash_password, verify_password, create_token, generate_verification_token,
    is_domain_allowed, require_authenticated, require_admin, require_super_admin,
)
from api.mailer import (
    notify_admin_pending_user, notify_user_approved, notify_user_disabled,
    send_verification_email, notify_admin_upgrade_request, notify_user_promoted,
)
from storage.qa_log import init_table, log_qa, annotate, get_logs, export_ragas
from storage.analytics import get_analytics
from storage.alerts import init_alerts_table, evaluate_alerts, dispatch_alert_emails
from storage.users import (
    init_users_table, create_user, get_user_by_email,
    list_users, update_user_status,
    get_user_by_verification_token, verify_user_email,
    request_admin_access, promote_to_admin,
)

# ── Singleton retriever ────────────────────────────────────────────────────────

_retriever: HybridRetriever = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _retriever
    logger.info("Demarrage API — migration DB + chargement HybridRetriever...")
    init_db()   # applique ALTER TABLE ADD COLUMN theme si absent
    init_table()
    init_users_table()
    init_alerts_table()
    # Load eagerly here (blocking, ~1-2 min cold start) instead of lazily on
    # the first chat request — get_model() is a synchronous call that blocks
    # uvicorn's whole event loop while it runs; better that happens at
    # startup than mid-request, silently timing out a real user's message.
    get_model()
    _retriever = HybridRetriever()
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


# ── Small-talk guard ──────────────────────────────────────────────────────────

_SMALL_TALK_RE = re.compile(
    r"^\s*("
    r"bonjour|bonsoir|salut|hello|hi+|hey|coucou|bonne\s+journ[eé]e|bonne\s+soir[eé]e|"
    r"au\s+revoir|merci+|thank\s+you|thanks|bravo|super|ok|okay|d'accord|"
    r"comment\s+(allez|vas|va)\s*[-–]?\s*vous|[cç]a\s+va[\s?!]*|"
    r"vous\s+[êe]tes\s+(qui|quoi)|qui\s+[êe]tes[\s-]vous|c'est\s+quoi\s+[çc]a|"
    r"سلام|مرحبا|أهلا|شكرا|وداعا|كيف\s+حالك|صباح\s+الخير|مساء\s+الخير|شكراً"
    r")\s*[!?.,؟]*\s*$",
    re.IGNORECASE,
)

_SMALL_TALK_FR = (
    "Bonjour ! Je suis l'assistant fiscal de la DGI, spécialisé dans "
    "les questions de droit fiscal et d'enregistrement tunisien. "
    "Posez-moi votre question fiscale et je vous répondrai."
)
_SMALL_TALK_AR = (
    "مرحباً! أنا المساعد الضريبي للإدارة العامة للضرائب، متخصص في "
    "أسئلة القانون الجبائي والتسجيل التونسي. "
    "يمكنك طرح سؤالك الجبائي وسأجيبك عليه."
)


def _small_talk_response(question: str) -> str | None:
    """Returns a canned reply if the question is pure small talk, else None."""
    if not _SMALL_TALK_RE.match(question):
        return None
    is_arabic = any("؀" <= c <= "ۿ" for c in question)
    return _SMALL_TALK_AR if is_arabic else _SMALL_TALK_FR


def _max_score(chunks: List[Dict]) -> float:
    """Best relevance score across a chunk list — 0.0 if empty (never crashes on max() of nothing)."""
    if not chunks:
        return 0.0
    return max(
        c.get("rerank_score") or c.get("rrf_score") or c.get("score") or 0
        for c in chunks
    )


def _retrieve_chunks(request: ChatRequest) -> Tuple[List[Dict], float]:
    """
    Retrieval with two fallback layers, shared by /api/chat and /api/chat/prepare
    (chat_stream keeps its own copy so it can emit progressive SSE status events).

    1. Follow-up reformulation retry: if a reformulated query scores poorly,
       retry with the original question (pre-existing behaviour).
    2. Cross-lingual fallback: if the best score is still weak, translate the
       query to the other language (fr<->ar) and retry — helps when the corpus
       has weak/no coverage for the topic in the question's own language.
    """
    history = [{"role": m.role, "content": m.content} for m in request.history]

    query = request.question
    if history:
        query = reformulate_query(request.question, history)
        if not query.strip():
            query = request.question
        if query != request.question:
            logger.debug(f"Query reformulée : '{query}'")

    t0 = time.perf_counter()
    chunks = _retriever.retrieve(
        query=query, top_k=request.top_k, top_n=request.top_n, theme=request.theme,
    )

    if history and query != request.question and chunks and _max_score(chunks) < 0.70:
        logger.debug(f"Scores faibles après reformulation ({_max_score(chunks):.3f}) — retry avec question originale")
        query = request.question
        chunks = _retriever.retrieve(
            query=query, top_k=request.top_k, top_n=request.top_n, theme=request.theme,
        )

    if _max_score(chunks) < 0.70:
        target_lang = "fr" if is_arabic(query) else "ar"
        translated = translate_query(query, target_lang)
        if translated.strip().lower() != query.strip().lower():
            alt_chunks = _retriever.retrieve(
                query=translated, top_k=request.top_k, top_n=request.top_n, theme=request.theme,
            )
            if _max_score(alt_chunks) > _max_score(chunks):
                logger.debug(f"Fallback cross-langue ({target_lang}) : '{translated}'")
                chunks = alt_chunks

    latency_retrieval = (time.perf_counter() - t0) * 1000
    return chunks, round(latency_retrieval, 1)


# ── API Endpoints ─────────────────────────────────────────────────────────────

@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest, _: dict = Depends(require_authenticated)):
    if _retriever is None:
        raise HTTPException(status_code=503, detail="Retriever non initialise")

    # Short-circuit small talk — no retrieval, no LLM call
    small_talk = _small_talk_response(request.question)
    if small_talk:
        return ChatResponse(
            log_id=-1,
            answer=small_talk,
            chunks=[],
            n_chunks=0,
            latency_retrieval_ms=0,
            latency_generation_ms=0,
            provider="static",
            model="static",
        )

    chunks, latency_retrieval = _retrieve_chunks(request)

    t1 = time.perf_counter()
    prompt = build_rag_prompt(request.question, chunks, conversation_history=None)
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


def _sse(obj: dict) -> str:
    return "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"


_STREAM_HEADERS = {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
    "x-vercel-ai-ui-message-stream": "v1",
}


@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest, _: dict = Depends(require_authenticated)):
    """Streaming endpoint — emits Vercel AI SDK UI Message Stream v1 (SSE)."""
    if _retriever is None:
        raise HTTPException(status_code=503, detail="Retriever non initialise")

    # Small talk short-circuit
    small_talk = _small_talk_response(request.question)
    if small_talk:
        text_id = str(uuid.uuid4())
        async def _st():
            yield _sse({"type": "start"})
            yield _sse({"type": "text-start", "id": text_id})
            for char in small_talk:
                yield _sse({"type": "text-delta", "id": text_id, "delta": char})
            yield _sse({"type": "text-end", "id": text_id})
            yield _sse({"type": "finish", "finishReason": "stop"})
            yield "data: [DONE]\n\n"
        return StreamingResponse(_st(), media_type="text/event-stream", headers=_STREAM_HEADERS)

    async def generate():
        history = [{"role": m.role, "content": m.content} for m in request.history]
        text_id = str(uuid.uuid4())

        yield _sse({"type": "start"})

        # 1 — optional query reformulation
        retrieval_query = request.question
        if history:
            yield _sse({"type": "data-status", "data": {"text": "Reformulation de la question..."}, "transient": True})
            retrieval_query = await asyncio.to_thread(
                reformulate_query, request.question, history
            )
            if not retrieval_query.strip():
                retrieval_query = request.question

        # 2 — retrieval
        yield _sse({"type": "data-status", "data": {"text": "Recherche dans le corpus DGI..."}, "transient": True})
        t0 = time.perf_counter()
        _req_theme = request.theme
        chunks = await asyncio.to_thread(
            lambda: _retriever.retrieve(
                query=retrieval_query,
                top_k=request.top_k,
                top_n=request.top_n,
                theme=_req_theme,
            )
        )

        # low-score fallback — reranker scores are 0-1, 0.25 was never triggered
        used_query = retrieval_query
        if history and retrieval_query != request.question and chunks and _max_score(chunks) < 0.70:
            used_query = request.question
            chunks = await asyncio.to_thread(
                lambda: _retriever.retrieve(
                    query=used_query,
                    top_k=request.top_k,
                    top_n=request.top_n,
                    theme=_req_theme,
                )
            )

        # cross-lingual fallback — corpus may lack coverage in the question's own language
        if _max_score(chunks) < 0.70:
            target_lang = "fr" if is_arabic(used_query) else "ar"
            yield _sse({"type": "data-status", "data": {"text": "Recherche dans l'autre langue..."}, "transient": True})
            translated = await asyncio.to_thread(translate_query, used_query, target_lang)
            if translated.strip().lower() != used_query.strip().lower():
                alt_chunks = await asyncio.to_thread(
                    lambda: _retriever.retrieve(
                        query=translated,
                        top_k=request.top_k,
                        top_n=request.top_n,
                        theme=_req_theme,
                    )
                )
                if _max_score(alt_chunks) > _max_score(chunks):
                    chunks = alt_chunks

        latency_retrieval = (time.perf_counter() - t0) * 1000

        chunk_infos = [
            {
                "source_file": c.get("source_file", ""),
                "context": chunk_context_string(c),
                "excerpt": (c.get("text") or "")[:200],
                "rerank_score": c.get("rerank_score"),
                "rrf_score": c.get("rrf_score"),
                "score": c.get("score"),
                "est_abroge": c.get("est_abroge", False),
            }
            for c in chunks
        ]

        # emit sources before text starts so they appear while answer streams
        yield _sse({"type": "data-chunks", "data": {"chunks": chunk_infos, "latency_retrieval_ms": round(latency_retrieval, 1)}})

        # 3 — generation (streaming tokens)
        yield _sse({"type": "data-status", "data": {"text": "Génération de la réponse..."}, "transient": True})
        t1 = time.perf_counter()
        prompt = build_rag_prompt(request.question, chunks, conversation_history=None)

        full_answer = ""
        yield _sse({"type": "text-start", "id": text_id})
        async for delta in get_llm_response_stream(prompt, system_prompt=SYSTEM_PROMPT):
            full_answer += delta
            yield _sse({"type": "text-delta", "id": text_id, "delta": delta})
        yield _sse({"type": "text-end", "id": text_id})

        latency_generation = (time.perf_counter() - t1) * 1000

        # persist
        record_id = log_qa(
            question=request.question,
            answer=full_answer,
            chunks=[ChunkInfo(**c) for c in chunk_infos],
            langue=request.langue,
            top_k=request.top_k,
            top_n=request.top_n,
            latency_retrieval_ms=round(latency_retrieval, 1),
            latency_generation_ms=round(latency_generation, 1),
            provider=LLM_PROVIDER,
            model=LLM_MODEL,
        )
        logger.info(
            f"Stream id={record_id} | '{request.question[:60]}' "
            f"| {latency_retrieval:.0f}ms retrieval + {latency_generation:.0f}ms generation"
        )

        yield _sse({"type": "data-meta", "data": {"log_id": record_id, "latency_generation_ms": round(latency_generation, 1), "provider": LLM_PROVIDER, "model": LLM_MODEL}})
        yield _sse({"type": "finish", "finishReason": "stop"})
        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream", headers=_STREAM_HEADERS)


@app.post("/api/chat/prepare", response_model=PrepareResponse)
def chat_prepare(request: ChatRequest, _: dict = Depends(require_authenticated)):
    """
    Retrieval + prompt-building only — no LLM call.
    Used by client-side providers (e.g. Puter/Kimi K2 running in the browser)
    that need the same retrieved context as the Groq path but generate the
    answer themselves. Shares _retrieve_chunks() with /api/chat so both get
    the same reformulation-retry and cross-lingual fallback behaviour; the
    main /api/chat and /api/chat/stream endpoints stay otherwise untouched.
    """
    if _retriever is None:
        raise HTTPException(status_code=503, detail="Retriever non initialise")

    chunks, latency_retrieval = _retrieve_chunks(request)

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

    prompt = build_rag_prompt(request.question, chunks, conversation_history=None)

    return PrepareResponse(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT,
        chunks=chunk_infos,
        n_chunks=len(chunks),
        latency_retrieval_ms=round(latency_retrieval, 1),
    )


# ── Auth routes ───────────────────────────────────────────────────────────────

_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"


def _set_auth_cookie(response: Response, user: dict) -> None:
    token = create_token(user["id"], user["role"])
    response.set_cookie(
        key="admin_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=_COOKIE_SECURE,
        path="/",
        max_age=int(os.getenv("JWT_TTL_HOURS", "8")) * 3600,
    )


@app.post("/api/auth/login")
def login(body: LoginRequest, response: Response):
    user = get_user_by_email(body.email)
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    if user["status"] == "pending":
        detail = (
            "Veuillez vérifier votre email avant de vous connecter"
            if user["role"] == "user"
            else "Compte en attente d'approbation"
        )
        raise HTTPException(status_code=403, detail=detail)
    if user["status"] == "disabled":
        raise HTTPException(status_code=403, detail="Compte désactivé")
    _set_auth_cookie(response, user)
    return {"ok": True, "role": user["role"], "name": user["name"]}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(key="admin_token", path="/")
    return {"ok": True}


@app.get("/api/auth/me", response_model=MeResponse)
def me(current_user: dict = Depends(require_authenticated)):
    return MeResponse(
        id=current_user["id"],
        email=current_user["email"],
        name=current_user["name"],
        role=current_user["role"],
        admin_requested_at=current_user["admin_requested_at"],
    )


@app.post("/api/auth/register")
def register(body: RegisterRequest, background_tasks: BackgroundTasks):
    if not is_domain_allowed(body.email):
        raise HTTPException(
            status_code=400,
            detail="Votre domaine email n'est pas autorisé. Contactez votre responsable.",
        )
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="Le mot de passe doit faire au moins 8 caractères")
    if get_user_by_email(body.email):
        raise HTTPException(status_code=409, detail="Un compte existe déjà pour cet email")
    create_user(
        email=body.email,
        name=body.name,
        password_hash=hash_password(body.password),
        role="admin",
        status="pending",
    )
    background_tasks.add_task(notify_admin_pending_user, body.name, body.email)
    logger.info(f"Nouvelle demande d'accès en attente : {body.email}")
    return {"ok": True, "message": "Demande envoyée — vous serez notifié par email dès validation"}


@app.post("/api/auth/signup")
def signup(body: RegisterRequest, background_tasks: BackgroundTasks):
    """Auto-inscription pour l'accès chat — pas de restriction de domaine,
    pas d'approbation admin : l'email vérifié suffit à activer le compte."""
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="Le mot de passe doit faire au moins 8 caractères")
    if get_user_by_email(body.email):
        raise HTTPException(status_code=409, detail="Un compte existe déjà pour cet email")
    token = generate_verification_token()
    create_user(
        email=body.email,
        name=body.name,
        password_hash=hash_password(body.password),
        role="user",
        status="pending",
        verification_token=token,
    )
    background_tasks.add_task(send_verification_email, body.name, body.email, token)
    logger.info(f"Nouvelle inscription chat en attente de vérification : {body.email}")
    return {"ok": True, "message": "Vérifiez votre boîte mail pour activer votre compte"}


@app.post("/api/auth/verify-email")
def verify_email(body: VerifyEmailRequest, response: Response):
    user = get_user_by_verification_token(body.token)
    if not user:
        raise HTTPException(status_code=400, detail="Lien invalide ou expiré")
    verify_user_email(user["id"])
    _set_auth_cookie(response, user)
    logger.info(f"Email vérifié, compte activé : {user['email']}")
    return {"ok": True, "role": user["role"], "name": user["name"]}


@app.post("/api/auth/request-admin")
def request_admin(background_tasks: BackgroundTasks, current_user: dict = Depends(require_authenticated)):
    """Un compte 'user' existant demande à être promu administrateur —
    même garde-fou de domaine que l'inscription admin classique."""
    if current_user["role"] != "user":
        raise HTTPException(status_code=400, detail="Ce compte a déjà accès à l'administration")
    if not is_domain_allowed(current_user["email"]):
        raise HTTPException(
            status_code=403,
            detail="Votre domaine email n'est pas autorisé pour l'accès administrateur.",
        )
    request_admin_access(current_user["id"])
    background_tasks.add_task(notify_admin_upgrade_request, current_user["name"], current_user["email"])
    logger.info(f"Demande d'accès administrateur : {current_user['email']}")
    return {"ok": True, "message": "Demande envoyée — vous serez notifié par email dès validation"}


# ── User management (super_admin) ─────────────────────────────────────────────

@app.get("/api/admin/users", response_model=List[UserResponse])
def admin_list_users(current_user: dict = Depends(require_super_admin)):
    return list_users()


@app.patch("/api/admin/users/{user_id}/approve")
def admin_approve_user(user_id: int, background_tasks: BackgroundTasks, current_user: dict = Depends(require_super_admin)):
    from storage.users import get_user_by_id
    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    if user["status"] == "active":
        raise HTTPException(status_code=400, detail="Compte déjà actif")
    update_user_status(user_id, "active", approved_by=current_user["email"])
    background_tasks.add_task(notify_user_approved, user["name"], user["email"])
    logger.info(f"Compte approuvé : {user['email']} par {current_user['email']}")
    return {"ok": True, "user_id": user_id}


@app.patch("/api/admin/users/{user_id}/disable")
def admin_disable_user(user_id: int, background_tasks: BackgroundTasks, current_user: dict = Depends(require_super_admin)):
    from storage.users import get_user_by_id
    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    if user["id"] == current_user["id"]:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas désactiver votre propre compte")
    update_user_status(user_id, "disabled")
    background_tasks.add_task(notify_user_disabled, user["name"], user["email"])
    logger.info(f"Compte désactivé : {user['email']} par {current_user['email']}")
    return {"ok": True, "user_id": user_id}


@app.patch("/api/admin/users/{user_id}/promote")
def admin_promote_user(user_id: int, background_tasks: BackgroundTasks, current_user: dict = Depends(require_super_admin)):
    from storage.users import get_user_by_id
    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    if user["role"] != "user":
        raise HTTPException(status_code=400, detail="Ce compte a déjà accès à l'administration")
    promote_to_admin(user_id)
    background_tasks.add_task(notify_user_promoted, user["name"], user["email"])
    logger.info(f"Compte promu administrateur : {user['email']} par {current_user['email']}")
    return {"ok": True, "user_id": user_id}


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
def stats(_: dict = Depends(require_admin)):
    try:
        s = get_stats()
        return StatsResponse(**s)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/analytics", response_model=AnalyticsResponse)
def analytics(background_tasks: BackgroundTasks, days: int = 30, _: dict = Depends(require_admin)):
    """Métriques d'usage (lecture seule) pour le tableau de bord admin.

    Les règles d'alerte sont évaluées ici au chargement : les alertes
    déclenchées sont renvoyées (bannière in-app) et poussées par email au
    super_admin en tâche de fond, avec un verrou anti-spam par règle.
    """
    try:
        payload = get_analytics(days=days)
        alerts = evaluate_alerts(payload)
        payload["alerts"] = alerts
        if alerts:
            background_tasks.add_task(dispatch_alert_emails, alerts)
        return AnalyticsResponse(**payload)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/alerts", response_model=List[AlertItem])
def alerts_feed(background_tasks: BackgroundTasks, _: dict = Depends(require_admin)):
    """Alertes actives (seuils franchis) pour la cloche de notifications.

    Endpoint léger : mêmes règles que /api/analytics, sans tout le reste du
    tableau de bord. Pousse aussi les emails (anti-spam par cooldown).
    """
    try:
        alerts = evaluate_alerts(get_analytics(days=30))
        if alerts:
            background_tasks.add_task(dispatch_alert_emails, alerts)
        return alerts
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/logs", response_model=List[LogEntry])
def logs(limit: int = 100, golden: bool = False, _: dict = Depends(require_admin)):
    """Retourne les derniers logs Q/R (tous ou uniquement les dorés)."""
    try:
        return get_logs(limit=limit, only_golden=golden)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.patch("/api/logs/{log_id}/annotate")
def annotate_log(log_id: int, body: AnnotateRequest, _: dict = Depends(require_admin)):
    """Ajoute une réponse de référence et marque l'entrée comme dorée."""
    try:
        annotate(log_id, body.ground_truth, body.is_golden)
        return {"ok": True, "log_id": log_id, "is_golden": body.is_golden}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


_RAW_DIRS = {
    "fr":     Path(DATA_RAW_FR_DIR),
    "ar":     Path(DATA_RAW_AR_DIR),
    "others": Path(DATA_RAW_OTHERS_DIR),
}


def _ingest_single(pdf_path: Path, lang: str, theme: str = "") -> int:
    """Parse → chunk → embed → upsert a single PDF, then update the manifest."""
    from ingestion.parser_dgi import parse_fiche_dgi
    from ingestion.parser_ar import parse_fiche_ar
    from ingestion.chunker_docling import chunk_with_docling
    from ingestion.ingest_fiche import LANG_CONFIG, load_manifest, save_manifest

    config = LANG_CONFIG[lang]
    parsed = config["parser"](str(pdf_path))

    doc_meta = {
        "source_file":      pdf_path.name,
        "doc_type":         config["doc_type"],
        "title":            parsed.metadata.get("theme", pdf_path.stem),
        "date_publication": parsed.metadata.get("date_maj"),
        "langue":           lang,
        "theme":            theme,
    }
    chunks = config["chunker"](parsed, doc_meta, pdf_path=str(pdf_path))

    if not chunks:
        return 0

    embeddings = embed_chunks(chunks, batch_size=32)
    upsert_chunks(chunks, embeddings)

    manifest = load_manifest()
    manifest_key = f"{lang}/{theme}/{pdf_path.name}" if theme else f"{lang}/{pdf_path.name}"
    manifest[manifest_key] = {
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "langue":       lang,
        "n_chunks":     len(chunks),
        "theme":        theme,
    }
    save_manifest(manifest)

    return len(chunks)


def _ingest_bg(dest: Path, lang: str, theme: str = ""):
    """Background task: full ingest pipeline, errors are logged but never bubble up."""
    try:
        n = _ingest_single(dest, lang, theme)
        logger.success(f"[bg] Ingestion terminée : {dest.name} (theme={theme or 'general'}) → {n} chunks")
    except Exception as e:
        logger.error(f"[bg] Ingestion échouée pour {dest.name} : {e}")


@app.post("/api/ingest")
async def ingest(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    langue: str = Form("fr"),
    theme: str = Form(""),
    _: dict = Depends(require_admin),
):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Seuls les fichiers PDF sont acceptés")

    if langue not in _RAW_DIRS:
        raise HTTPException(status_code=400, detail="langue doit être 'fr', 'ar' ou 'others'")

    # Save to theme subfolder if provided, otherwise root language folder
    raw_dir = _RAW_DIRS[langue] / theme if theme else _RAW_DIRS[langue]
    raw_dir.mkdir(parents=True, exist_ok=True)

    dest = raw_dir / file.filename
    dest.write_bytes(await file.read())

    background_tasks.add_task(_ingest_bg, dest, langue, theme)
    logger.info(f"Ingestion planifiée en arrière-plan : {file.filename} [{langue}] theme={theme or 'general'}")

    return {"filename": file.filename, "langue": langue, "theme": theme, "status": "processing"}


@app.get("/api/pdf/{source_file:path}")
def serve_pdf(source_file: str):
    """
    Sert un PDF depuis data/raw/ pour lecture inline dans le navigateur.
    Recherche récursive dans fr/, ar/ et others/ par nom de fichier.
    Aucune authentification requise (même accès que le chat).
    """
    # Strip directory traversal — keep only the bare filename
    safe_name = Path(source_file).name
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Seuls les fichiers PDF sont accessibles")

    raw_dirs = [
        Path(DATA_RAW_FR_DIR),
        Path(DATA_RAW_AR_DIR),
        Path(DATA_RAW_OTHERS_DIR),
    ]
    for raw_dir in raw_dirs:
        matches = list(raw_dir.rglob(safe_name))
        if matches:
            pdf_path = matches[0]
            encoded_name = quote(safe_name, safe="")
            return FileResponse(
                path=str(pdf_path),
                media_type="application/pdf",
                headers={"Content-Disposition": f"inline; filename*=UTF-8''{encoded_name}"},
            )
    raise HTTPException(status_code=404, detail=f"Document '{safe_name}' introuvable dans le corpus")


@app.delete("/api/documents/{source_file:path}")
def delete_document_endpoint(source_file: str, _: dict = Depends(require_admin)):
    """
    Supprime un document du corpus :
      1. Chunks supprimés de PostgreSQL (l'index HNSW se met à jour automatiquement)
      2. Entrée retirée du manifeste processed_files.json
      3. Index BM25 reconstruit en mémoire
    """
    from ingestion.embedder import delete_document as db_delete_document
    from ingestion.ingest_fiche import load_manifest, save_manifest

    n_deleted = db_delete_document(source_file)
    if n_deleted == 0:
        raise HTTPException(status_code=404, detail=f"Document '{source_file}' introuvable en base")

    manifest = load_manifest()
    keys_to_remove = [k for k in manifest if k.split("/")[-1] == source_file]
    for k in keys_to_remove:
        del manifest[k]
    save_manifest(manifest)

    if _retriever:
        _retriever.refresh_bm25()

    logger.info(f"Document supprimé : {source_file} ({n_deleted} chunks, manifeste mis à jour, BM25 reconstruit)")
    return {"deleted": source_file, "n_chunks_removed": n_deleted}


@app.get("/api/themes")
def get_themes(_: dict = Depends(require_authenticated)):
    """Retourne la liste des thèmes distincts indexés dans le corpus."""
    from ingestion.embedder import get_connection
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT DISTINCT theme FROM chunks WHERE theme IS NOT NULL AND theme <> '' ORDER BY theme"
        )
        themes = [row[0] for row in cur.fetchall()]
        cur.close()
        conn.close()
        return {"themes": themes}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/export/ragas")
def export(golden_only: bool = True, _: dict = Depends(require_admin)):
    """
    Exporte les paires Q/R au format RAGAS.
    golden_only=true  → uniquement les entrées validées par un expert.
    golden_only=false → tout le log (évaluation automatique sans ground_truth).
    """
    try:
        return export_ragas(only_golden=golden_only)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
