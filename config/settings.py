"""
Centralisation de tous les paramètres du projet.
Chargés depuis .env via python-dotenv.
"""
from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv()

# ── Paths ──────────────────────────────────────────────────
BASE_DIR        = Path(__file__).resolve().parent.parent
DATA_RAW_DIR    = BASE_DIR / "data" / "raw"
DATA_CHUNKS_DIR = BASE_DIR / "data" / "processed" / "chunks"
DATA_EMBED_DIR  = BASE_DIR / "data" / "processed" / "embeddings"

# ── LLM ────────────────────────────────────────────────────
LLM_PROVIDER     = os.getenv("LLM_PROVIDER", "mistral")
LLM_MODEL        = os.getenv("LLM_MODEL", "mistral-small-latest")
MISTRAL_API_KEY  = os.getenv("MISTRAL_API_KEY", "")
OPENAI_API_KEY   = os.getenv("OPENAI_API_KEY", "")
MAX_TOKENS       = int(os.getenv("MAX_TOKENS", 1000))
TEMPERATURE      = float(os.getenv("TEMPERATURE", 0.1))

# ── Embeddings ─────────────────────────────────────────────
EMBEDDING_MODEL  = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-large")
FAISS_INDEX_PATH = os.getenv("FAISS_INDEX_PATH", str(DATA_EMBED_DIR / "index.faiss"))

# ── Retrieval ──────────────────────────────────────────────
TOP_K_RETRIEVAL  = int(os.getenv("TOP_K_RETRIEVAL", 10))
TOP_N_RERANK     = int(os.getenv("TOP_N_RERANK", 4))

# ── Graph DB ───────────────────────────────────────────────
NEO4J_URI        = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER       = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD   = os.getenv("NEO4J_PASSWORD", "")

# ── PostgreSQL ─────────────────────────────────────────────
POSTGRES_URL     = os.getenv("POSTGRES_URL", "")

# ── Document types reconnus ────────────────────────────────
DOCUMENT_TYPES = [
    "code_fiscal",
    "loi_finances",
    "decret",
    "arrete",
    "circulaire",
    "note_dgi",
]
