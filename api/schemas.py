from pydantic import BaseModel
from typing import List, Optional, Dict
from datetime import datetime

from config.settings import TOP_K_RETRIEVAL, TOP_N_RERANK


class HistoryMessage(BaseModel):
    role: str     # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    question: str
    langue: Optional[str] = None   # 'fr' | 'ar' | None (bilingue)
    theme: Optional[str] = None    # 'enregistrement' | 'impot_societes' | None (tout le corpus)
    top_k: int = TOP_K_RETRIEVAL
    top_n: int = TOP_N_RERANK
    history: List[HistoryMessage] = []


class ChunkInfo(BaseModel):
    source_file: str
    context: str                       # chaine hierarchique doc_type > title > ...
    excerpt: str                       # premiers 200 caracteres du texte
    rerank_score: Optional[float] = None
    rrf_score: Optional[float] = None
    score: Optional[float] = None
    est_abroge: bool = False


class ChatResponse(BaseModel):
    log_id: int                        # id dans qa_logs — utilisé pour l'annotation
    answer: str
    chunks: List[ChunkInfo]
    n_chunks: int
    latency_retrieval_ms: float
    latency_generation_ms: float
    provider: str
    model: str


class PrepareResponse(BaseModel):
    """Retrieval + prompt only, no generation — used by client-side LLM providers (e.g. Puter)."""
    prompt: str
    system_prompt: str
    chunks: List[ChunkInfo]
    n_chunks: int
    latency_retrieval_ms: float


class AnnotateRequest(BaseModel):
    ground_truth: str
    is_golden: bool = True


class LogEntry(BaseModel):
    id: int
    question: str
    answer: str
    langue: Optional[str]
    provider: Optional[str]
    model: Optional[str]
    latency_retrieval_ms: Optional[float]
    latency_generation_ms: Optional[float]
    ground_truth: Optional[str]
    is_golden: bool
    created_at: datetime


class HealthResponse(BaseModel):
    status: str                        # 'ok' | 'degraded'
    db_connected: bool
    corpus_size: int
    reranker: str                      # nom du modele ou 'off'


class StatsResponse(BaseModel):
    total_chunks: int
    by_doc_type: Dict[str, int]
    by_source_file: Dict[str, int]


# ── Analytique (tableau de bord admin) ─────────────────────────────────────────

class ModelUsage(BaseModel):
    model: str
    provider: Optional[str] = None
    count: int


class LabelCount(BaseModel):
    label: str
    count: int


class TimePoint(BaseModel):
    date: str
    count: int


class AlertItem(BaseModel):
    key: str                          # identifiant de règle (sert au cooldown)
    level: str                        # 'warning' | 'critical'
    title: str
    message: str
    value: Optional[int] = None       # valeur mesurée
    threshold: Optional[int] = None   # seuil franchi


class AnalyticsResponse(BaseModel):
    # Totaux globaux (tout l'historique)
    total_questions: int
    total_golden: int
    total_annotated: int
    annotation_rate: float            # % de questions annotées
    total_users: int
    active_users: int
    pending_users: int
    abroge_exposed: int               # réponses citant ≥1 chunk abrogé
    avg_latency_retrieval_ms: float
    avg_latency_generation_ms: float
    # Tokens ESTIMÉS (~4 car./token) — non journalisés réellement
    tokens_est_total: int
    tokens_est_prompt: int
    tokens_est_completion: int
    window_days: int                  # fenêtre de la série temporelle
    # Répartitions
    by_model: List[ModelUsage] = []
    by_provider: List[LabelCount] = []
    by_language: List[LabelCount] = []
    by_day: List[TimePoint] = []
    top_documents: List[LabelCount] = []
    first_question_at: Optional[datetime] = None
    last_question_at: Optional[datetime] = None
    # Alertes déclenchées (seuils franchis) — bannière in-app
    alerts: List[AlertItem] = []


# ── Auth ──────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    name: str
    password: str


class VerifyEmailRequest(BaseModel):
    token: str


class MeResponse(BaseModel):
    id: int
    email: str
    name: str
    role: str
    admin_requested_at: Optional[datetime] = None


class UserResponse(BaseModel):
    id: int
    email: str
    name: str
    role: str
    status: str
    created_at: datetime
    approved_at: Optional[datetime] = None
    approved_by: Optional[str] = None
    admin_requested_at: Optional[datetime] = None
