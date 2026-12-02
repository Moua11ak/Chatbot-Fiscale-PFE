"""
Configuration centralisée — chargée depuis .env
"""
from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR        = Path(__file__).resolve().parent.parent
DATA_RAW_DIR    = BASE_DIR / "data" / "raw"
DATA_RAW_FR_DIR     = BASE_DIR / "data" / "raw" / "fr"
DATA_RAW_AR_DIR     = BASE_DIR / "data" / "raw" / "ar"
DATA_RAW_OTHERS_DIR = BASE_DIR / "data" / "raw" / "others"
DATA_CHUNKS_DIR = BASE_DIR / "data" / "processed" / "chunks"
DATA_EMBED_DIR  = BASE_DIR / "data" / "processed" / "embeddings"

# ── PostgreSQL / pgvector ──────────────────────────────────────────────────
# WSL → Windows : utilise l'IP du host Windows, pas localhost
# Récupère avec : cat /etc/resolv.conf | grep nameserver | awk '{print $2}'
POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql://postgres:123456@172.30.64.1:5432/rag_fiscal"
)

# ── Embedding ──────────────────────────────────────────────────────────────
# intfloat/multilingual-e5-large : multilingue (fr + ar + ...), dim=1024
# Remplace Solon (fr uniquement) pour supporter les documents arabes
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "intfloat/multilingual-e5-large"
)
# Dimension selon le modèle
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "1024"))  # multilingual-e5-large=1024

# ── LLM ───────────────────────────────────────────────────────────────────
LLM_PROVIDER    = os.getenv("LLM_PROVIDER", "mistral")
LLM_MODEL       = os.getenv("LLM_MODEL", "mistral-small-latest")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
OPENAI_API_KEY  = os.getenv("OPENAI_API_KEY", "")
MAX_TOKENS        = int(os.getenv("MAX_TOKENS", 1000))
TEMPERATURE       = float(os.getenv("TEMPERATURE", 0.1))
FREQUENCY_PENALTY = float(os.getenv("FREQUENCY_PENALTY", 0.0))

# ── Groq (LLM chunking — legacy) ──────────────────────────────────────────
GROQ_API_KEY      = os.getenv("GROQ_API_KEY", "")
GROQ_CHUNK_MODEL  = os.getenv("GROQ_CHUNK_MODEL", "llama-3.3-70b-versatile")

# ── OpenRouter (LLM chunking — actif) ─────────────────────────────────────
# OpenRouter agrège des centaines de modèles dont plusieurs gratuits.
# Modèles gratuits recommandés pour l'arabe :
#   meta-llama/llama-4-scout:free       ← bon arabe, MoE rapide
#   meta-llama/llama-3.3-70b-instruct:free
#   qwen/qwen3-30b-a3b:free             ← excellent arabe
OPENROUTER_API_KEY     = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL    = "https://openrouter.ai/api/v1"
OPENROUTER_CHUNK_MODEL = os.getenv("OPENROUTER_CHUNK_MODEL", "meta-llama/llama-3.3-70b-instruct:free")

# ── Retrieval ─────────────────────────────────────────────────────────────
TOP_K_RETRIEVAL = int(os.getenv("TOP_K_RETRIEVAL", "10"))
TOP_N_RERANK    = int(os.getenv("TOP_N_RERANK", "6"))

# ── Reranker ───────────────────────────────────────────────────────────────
# BAAI/bge-reranker-v2-m3 : multilingue (fr + ar), ~560M params
# Desactiver avec USE_RERANKER=false si ressources limitees
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
USE_RERANKER   = os.getenv("USE_RERANKER", "true").lower() == "true"

# ── Authentification ───────────────────────────────────────────────────────
JWT_SECRET    = os.getenv("JWT_SECRET", "CHANGE_ME_IN_PRODUCTION_MINIMUM_32_CHARS")
JWT_TTL_HOURS = int(os.getenv("JWT_TTL_HOURS", "8"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

# ── SMTP (notifications email) ─────────────────────────────────────────────
SMTP_HOST     = os.getenv("SMTP_HOST", "")
SMTP_PORT     = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER     = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM     = os.getenv("SMTP_FROM", "")
ADMIN_EMAIL   = os.getenv("ADMIN_EMAIL", "")   # reçoit les alertes de demande d'accès
APP_URL       = os.getenv("APP_URL", "http://localhost:3000")

# ── Alertes du tableau de bord (seuils) ─────────────────────────────────────
# Chaque règle est évaluée au chargement du tableau de bord analytique.
# Mettre un seuil à 0 désactive la règle correspondante.
ALERT_ABROGE_MAX            = int(os.getenv("ALERT_ABROGE_MAX", "5"))              # nb max de réponses citant un texte abrogé
ALERT_TOKENS_MONTHLY_BUDGET = int(os.getenv("ALERT_TOKENS_MONTHLY_BUDGET", "1000000"))  # budget de tokens estimés sur le mois courant
ALERT_LATENCY_MAX_MS        = int(os.getenv("ALERT_LATENCY_MAX_MS", "8000"))       # latence moyenne de génération max (ms)
ALERT_COOLDOWN_HOURS        = int(os.getenv("ALERT_COOLDOWN_HOURS", "24"))         # anti-spam : délai min entre deux emails d'une même règle