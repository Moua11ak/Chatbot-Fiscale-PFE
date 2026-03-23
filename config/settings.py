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
# Solon = spécialisé droit français → meilleur choix pour les fiches DGI
# Fallback : intfloat/multilingual-e5-large (multilingue, dim=1024)
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "OrdalieTech/Solon-embeddings-large-0.1"
)
# Dimension selon le modèle
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "1024"))  # Solon/e5-large=1024

# ── LLM ───────────────────────────────────────────────────────────────────
LLM_PROVIDER    = os.getenv("LLM_PROVIDER", "mistral")
LLM_MODEL       = os.getenv("LLM_MODEL", "mistral-small-latest")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
OPENAI_API_KEY  = os.getenv("OPENAI_API_KEY", "")
MAX_TOKENS      = int(os.getenv("MAX_TOKENS", 1000))
TEMPERATURE     = float(os.getenv("TEMPERATURE", 0.1))

# ── Retrieval ─────────────────────────────────────────────────────────────
TOP_K_RETRIEVAL = int(os.getenv("TOP_K_RETRIEVAL", "10"))
TOP_N_RERANK    = int(os.getenv("TOP_N_RERANK", "4"))