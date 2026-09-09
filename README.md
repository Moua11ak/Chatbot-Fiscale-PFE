<p align="center">
  <img src="frontend/public/dgi-logo-full.png" alt="DGI - Direction Générale des Impôts" width="420"/>
</p>

<h1 align="center">RAG Fiscal DGI 🏛️</h1>

<p align="center">
  <em>La fiscalité tunisienne, interrogée en langage naturel.<br/>Des milliers de pages de fiches documentaires. Une seule question à la fois.</em>
</p>

<p align="center">
  <strong>A hybrid Retrieval-Augmented Generation assistant for Tunisian fiscal law, in French and Arabic</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/FastAPI-Uvicorn-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=next.js&logoColor=white" alt="Next.js"/>
  <img src="https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React"/>
  <img src="https://img.shields.io/badge/TypeScript-5-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL + pgvector"/>
  <img src="https://img.shields.io/badge/Docling-IBM%20DocLayNet-1F70C1?style=flat-square" alt="Docling"/>
  <img src="https://img.shields.io/badge/BGE-Reranker-FF6F00?style=flat-square" alt="BGE Reranker"/>
  <img src="https://img.shields.io/badge/RAGAS-Evaluation-8A2BE2?style=flat-square" alt="RAGAS"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Groq-LPU%20Inference-F55036?style=flat-square" alt="Groq"/>
  <img src="https://img.shields.io/badge/Mistral%20AI-FF7000?style=flat-square&logo=mistralai&logoColor=white" alt="Mistral AI"/>
  <img src="https://img.shields.io/badge/OpenAI-412991?style=flat-square&logo=openai&logoColor=white" alt="OpenAI"/>
  <img src="https://img.shields.io/badge/Ollama-Local%20LLM-000000?style=flat-square" alt="Ollama"/>
</p>

---

**Conversational AI assistant for Tunisian fiscal law — built on a hybrid Retrieval-Augmented Generation architecture.**

Developed as part of a modernisation initiative between the **Direction Générale des Impôts (DGI) Tunisia** and **GIZ**, this system allows practitioners and citizens to query official *fiches documentaires* — structured fiscal and legal reference documents — in natural language, in both French and Arabic.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Deployment](#deployment)
- [Configuration](#configuration)
- [Running the Pipeline](#running-the-pipeline)
- [API](#api)
- [Authentication](#authentication)
- [Evaluation](#evaluation)
- [Development Notes](#development-notes)

---

## Overview

DGI publishes a large corpus of fiscal guidance documents (*fiches documentaires*) in PDF format. These documents are dense, legally structured, and critical for tax practitioners. This project turns that static corpus into an interactive knowledge base:

1. **Ingest** — PDFs are parsed, chunked via Docling (IBM document layout AI), and embedded into PostgreSQL/pgvector. An incremental manifest prevents re-processing already-ingested files.
2. **Retrieve** — Queries are answered using a hybrid retriever combining dense vector search (pgvector HNSW), BM25 keyword search, fused via Reciprocal Rank Fusion (RRF), and re-ranked with a multilingual BGE cross-encoder.
3. **Generate** — A pluggable LLM client composes a grounded, cited answer from the retrieved chunks. Supported providers: **Groq**, Mistral, OpenAI, OpenRouter, and Ollama (local).

The system supports both **French** and **Arabic** fiscal documents, with theme-scoped retrieval, streaming responses (SSE), JWT authentication, and a Q&A logging pipeline for RAGAS-based evaluation.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        INGESTION PIPELINE                       │
│                                                                 │
│  PDF (data/raw/fr/ | data/raw/ar/ | data/raw/others/)           │
│       │                                                         │
│       ▼                                                         │
│  parser_dgi.py / parser_ar.py                                   │
│  (PyMuPDF — extracts text, highlights, footnotes, metadata)     │
│       │                                                         │
│       ▼                                                         │
│  chunker_docling.py  ← PRIMARY CHUNKER                          │
│  (Docling/DocLayNet — visual layout AI, handles Arabic RTL,     │
│   detects headers, tables, paragraphs structurally)             │
│       │                                                         │
│       ▼                                                         │
│  embedder.py                                                    │
│  (intfloat/multilingual-e5-large — 1024-dim, FR + AR)           │
│       │                                                         │
│       ▼                                                         │
│  PostgreSQL + pgvector (HNSW cosine index)                      │
│  Manifest: data/processed/processed_files.json (incremental)    │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                       RETRIEVAL PIPELINE                        │
│                                                                 │
│  User Query                                                     │
│       │                                                         │
│       ├──► Dense Search    (pgvector HNSW / vector_search.py)   │
│       └──► BM25 Search     (rank-bm25 / bm25_search.py)         │
│                 │                                               │
│                 ▼                                               │
│          RRF Fusion  k=10  (hybrid_retriever.py)                │
│                 │                                               │
│                 ▼                                               │
│          BAAI/bge-reranker-v2-m3  (reranker.py)                 │
│          Multilingual cross-encoder, ~560M params               │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      GENERATION PIPELINE                        │
│                                                                 │
│  Reranked chunks + Query                                        │
│       │                                                         │
│       ├──► query reformulation for follow-up questions          │
│       ▼                                                         │
│  prompt_builder.py  →  llm_client.py                            │
│  Providers: Groq | Mistral | OpenAI | OpenRouter | Ollama       │
│       │                                                         │
│       ▼                                                         │
│  Cited answer  →  chat_engine.py                                │
│       │                                                         │
│       ├──► POST /api/chat         (JSON response)               │
│       └──► POST /api/chat/stream  (SSE token streaming)         │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                    OBSERVABILITY & EVALUATION                   │
│                                                                 │
│  Every Q/R pair → qa_logs (PostgreSQL)                          │
│  Experts annotate golden answers via /api/logs/{id}/annotate    │
│  Export → RAGAS format via /api/export/ragas                    │
└─────────────────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Package manager | **uv** (`pyproject.toml` + `uv.lock`) or `pip` (`requirements.txt`) |
| Language | Python 3.12 |
| PDF parsing | PyMuPDF, Tesseract (OCR fallback) |
| Document layout AI | **Docling** (IBM DocLayNet — primary chunker) |
| Embeddings | `intfloat/multilingual-e5-large` (FR + AR, 1024-dim) |
| Vector store | PostgreSQL + **pgvector** (HNSW index, cosine similarity) |
| Keyword search | `rank-bm25` |
| Reranker | `BAAI/bge-reranker-v2-m3` (multilingual cross-encoder) |
| LLM providers | **Groq** (primary), Mistral API, OpenAI, OpenRouter, Ollama |
| API server | FastAPI + Uvicorn (JSON + SSE streaming) |
| Auth | JWT (httpOnly cookie), bcrypt passwords, domain allowlist |
| Q&A logging | PostgreSQL `qa_logs` table |
| Evaluation | RAGAS |
| Graph search | Neo4j (Phase 2 — skeleton only) |
| Reverse proxy | nginx (single public entrypoint, SSE-aware) |
| Deployment | Docker Compose (`backend` + `frontend` + `nginx`) |

---

## Project Structure

```
rag-fiscal-dgi/
│
├── pyproject.toml          # Project metadata and dependencies (uv-managed)
├── uv.lock                 # Locked dependency graph
├── requirements.txt        # Pip-compatible dependency list
├── .env.example            # Environment variable template
├── main.py                 # Root-level entry point
│
├── data/                   # NOT committed (.gitignore)
│   ├── raw/
│   │   ├── fr/             # French fiches DGI (organised by theme subfolder)
│   │   │   └── enregistrement/
│   │   ├── ar/             # Arabic fiches DGI
│   │   │   └── تسجيل/
│   │   └── others/         # Other documents (laws, decrees, circulars…)
│   └── processed/
│       └── chunks/
│           ├── processed_files.json   # Ingestion manifest (tracks what's already embedded)
│           └── test_reports/          # JSON reports from test_chunker_parser.py
│
├── ingestion/
│   ├── parser_dgi.py           # French PDF → ParsedDocument (text, highlights, footnotes)
│   ├── parser_ar.py            # Arabic PDF parser (RTL-aware, bidi)
│   ├── chunker_docling.py      # PRIMARY: Docling/DocLayNet chunker (FR + AR)
│   ├── chunker_dgi.py          # Regex-based chunker for French fiches (fallback/legacy)
│   ├── chunker_ar.py           # Regex-based chunker for Arabic (fallback/legacy)
│   ├── chunker_llm.py          # LLM-assisted chunker
│   ├── chunker_other.py        # Chunker for non-fiche documents
│   ├── embedder.py             # Sentence-transformer encoder + pgvector upsert
│   ├── metadata.py             # DocumentMetadata / ChunkMetadata dataclasses
│   ├── ingest_fiche.py         # Pipeline orchestration (parse → chunk → embed)
│   ├── pdf_to_docx.py          # PDF-to-DOCX conversion utility
│   ├── test_chunker_parser.py  # Integration test against real PDFs
│   └── validate_reports.py     # Validates chunk test reports
│
├── retrieval/
│   ├── vector_search.py        # Dense retrieval via pgvector (theme + langue filters)
│   ├── bm25_search.py          # BM25 keyword retrieval
│   ├── hybrid_retriever.py     # RRF fusion (k=10) + BGE reranker orchestration
│   ├── reranker.py             # BAAI/bge-reranker-v2-m3 cross-encoder
│   ├── graph_search.py         # Neo4j graph traversal (Phase 2 — skeleton)
│   └── test_retrieval.py       # Retrieval integration test
│
├── generation/
│   ├── llm_client.py           # Multi-provider LLM client (Groq/Mistral/OpenAI/OpenRouter/Ollama)
│   ├── prompt_builder.py       # Context-aware prompt construction + system prompt
│   ├── chat_engine.py          # Conversational orchestration
│   └── test_generation.py      # Generation smoke test
│
├── api/
│   ├── main.py                 # FastAPI app: chat, streaming, auth, ingest, admin routes
│   ├── auth.py                 # JWT auth (httpOnly cookie, domain allowlist, roles)
│   ├── mailer.py               # SMTP email notifications (new user, approval, disable)
│   ├── schemas.py              # Pydantic request/response models
│   └── chat.html               # Built-in chat UI (served at GET /)
│
├── storage/
│   ├── qa_log.py               # Q&A logging → PostgreSQL qa_logs table
│   └── users.py                # User CRUD (create, list, status update)
│
├── config/
│   └── settings.py             # Centralised settings loaded from .env
│
├── evaluation/
│   ├── ragas_eval.py           # RAGAS evaluation harness
│   ├── metrics.py              # Custom evaluation metrics
│   ├── build_golden_dataset.py # Build golden Q&A dataset from annotated logs
│   ├── run_human_eval.py       # Human evaluation runner
│   └── debug_prompt.py         # Prompt debugging utility
│
├── scripts/
│   ├── ingest.py               # CLI entry point for ingestion pipeline
│   ├── create_user.py          # Create first super_admin user from CLI
│   ├── update_corpus.py        # Update corpus metadata
│   ├── preconvert.py           # Pre-convert PDFs (Linux/macOS)
│   ├── preconvert_windows.py   # Pre-convert PDFs (Windows)
│   └── test_rag.py             # End-to-end RAG smoke test
│
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_chunking_experiments.ipynb
│   ├── 03_retrieval_experiments.ipynb
│   └── 04_rag_pipeline_test.ipynb
│
└── tests/
    └── test_docling.py         # Docling chunker unit tests
```

---

## Getting Started

Python 3.12 is required. The `.python-version` file enforces this via pyenv / uv.

### Option A — uv (recommended)

```bash
# Install uv if not present
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

git clone <repo-url>
cd rag-fiscal-dgi

# Create virtual environment and install all dependencies from uv.lock
uv sync
```

### Option B — pip

```bash
git clone <repo-url>
cd rag-fiscal-dgi
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Configure environment variables

```bash
cp .env.example .env
# Edit .env and fill in the required values (see Configuration section)
```

### Set up PostgreSQL with pgvector

```bash
psql -U postgres -h <host> -c "CREATE DATABASE rag_fiscal;"
psql -U postgres -h <host> -d rag_fiscal -c "CREATE EXTENSION vector;"
```

> **WSL users:** Use the Windows host IP address (found via `cat /etc/resolv.conf | grep nameserver`) rather than `localhost` in your `POSTGRES_URL`.

### Create the first admin user

```bash
python scripts/create_user.py
```

This creates the first `super_admin` account. All subsequent users register via the `/api/auth/register` endpoint and must be approved by a super_admin.

---

## Deployment

### Docker Compose

The application ships as a three-service Compose stack — `nginx`, `frontend`, `backend`. **PostgreSQL is not containerized**: the `POSTGRES_URL` in your `.env` is expected to point at an existing Postgres instance with the `vector` extension enabled (a host-installed instance, a managed cloud database, or your own `postgres` service added to `docker-compose.yml`).

```bash
cp .env.example .env   # fill in real values — see Configuration below
docker compose up -d --build
```

| Service | Built from | Published port | Role |
|---|---|---|---|
| `nginx` | `nginx:alpine` | **8080** → host | The only container reachable from outside. Reverse-proxies everything to `frontend`; disables response buffering on `/` so SSE chat streaming isn't held back, and extends the `/api/ingest` timeout to 310s for slow PDF processing. |
| `frontend` | `frontend/Dockerfile` | — (internal only) | Next.js 16 standalone build. Rewrites every `/api/*` call straight to `backend`, except `/api/chat` and `/api/ingest`, which have hand-written route handlers (SSE streaming and long-running multipart uploads respectively need custom timeout/header handling). |
| `backend` | `Dockerfile` | — (internal only) | FastAPI + Uvicorn. Talks to Postgres, the embedding/reranker models, and the configured LLM provider. |

`backend` and `frontend` ports are deliberately not published — `nginx:8080` is the single ingress point. The `hf_cache` named volume persists the downloaded embedding + reranker models across restarts (`HF_HUB_OFFLINE=1`/`TRANSFORMERS_OFFLINE=1` stop the backend from re-checking Hugging Face Hub once the cache is warm). `./Data/raw` is mounted **read-only** into the backend so original PDFs can be served for citation viewing without exposing write access to the source corpus.

### Network requirements

The `backend` container needs **outbound** access to these hosts — worth confirming with network/infra before deploying behind a restrictive firewall, especially on an internal/air-gapped server:

| Host | Port | Needed for |
|---|---|---|
| Your `LLM_PROVIDER`'s API host (e.g. `api.groq.com`) | 443 (HTTPS) | Every chat query — translation, follow-up reformulation, and answer generation all call out here |
| Your `SMTP_HOST` (e.g. `smtp.gmail.com`) | 587 (STARTTLS) | Signup verification emails, admin-approval notifications |
| `huggingface.co` + its CDN | 443 (HTTPS) | **One-time only** — downloading the embedding + reranker models on first container start. Not needed again once `hf_cache` is warm, and can be eliminated entirely by pre-fetching the models into the image at build time. |

If the target network has no general internet egress and can't get these allowlisted, `LLM_PROVIDER=ollama` runs generation fully locally with no outbound calls at all — already supported in `generation/llm_client.py`, no other code changes required (see [Development Notes](#development-notes) for the tradeoffs).

### Architecture diagrams

`docs/` contains Mermaid sources and standalone HTML renders of the system architecture:
- `docs/architecture.mmd` / `docs/architecture.html` — full technical diagram (presentation → API → hybrid search → generation → persistence → ingestion layers)
- `docs/architecture-simple.mmd` / `docs/architecture-diagram.html` — simplified overview suitable for non-technical stakeholders

### Production considerations

Known gaps worth closing before treating a deployment as production-grade rather than a pilot:
- **Backups** — nothing automated backs up the Postgres corpus, user accounts, or Q&A logs yet. Schedule `pg_dump`, or use a managed Postgres with automated snapshots.
- **`COOKIE_SECURE`** — set to `true` once serving exclusively over HTTPS; the auth cookie isn't HTTPS-only by default.
- **CORS** — `api/main.py` currently allows all origins (`allow_origins=["*"]`); restrict this to the real frontend origin outside of local dev.
- **CPU-only inference** — the embedding model and reranker run on CPU (no GPU in the Dockerfile); fine for light usage, a likely latency bottleneck under concurrent load.

---

## Configuration

All settings live in `.env`. Copy `.env.example` to get started.

| Variable | Description | Default |
|---|---|---|
| `POSTGRES_URL` | PostgreSQL connection string with pgvector enabled | — |
| `EMBEDDING_MODEL` | Embedding model identifier | `intfloat/multilingual-e5-large` |
| `EMBEDDING_DIM` | Embedding dimension | `1024` |
| `LLM_PROVIDER` | LLM backend (`groq`, `mistral`, `openai`, `openrouter`, `ollama`) | `mistral` |
| `LLM_MODEL` | Model name for the chosen provider | `mistral-small-latest` |
| `MISTRAL_API_KEY` | API key for Mistral AI | — |
| `OPENAI_API_KEY` | API key for OpenAI | — |
| `GROQ_API_KEY` | API key for Groq (ultra-fast LPU inference) | — |
| `OPENROUTER_API_KEY` | API key for OpenRouter (multi-model proxy) | — |
| `TOP_K_RETRIEVAL` | Candidates per retrieval engine (dense + BM25) | `10` |
| `TOP_N_RERANK` | Final chunks returned after reranking | `6` |
| `USE_RERANKER` | Enable/disable BGE reranker | `true` |
| `RERANKER_MODEL` | Cross-encoder model | `BAAI/bge-reranker-v2-m3` |
| `MAX_TOKENS` | Max generation tokens | `1000` |
| `TEMPERATURE` | Generation temperature | `0.1` |
| `JWT_SECRET` | Secret for JWT signing (min 32 chars) | — |
| `JWT_TTL_HOURS` | Token lifetime in hours | `8` |
| `COOKIE_SECURE` | Set `true` in production (HTTPS only) | `false` |
| `SMTP_HOST` | SMTP server for email notifications | — |
| `SMTP_PORT` | SMTP port | `587` |
| `SMTP_USER` | SMTP username | — |
| `SMTP_PASSWORD` | SMTP password / app password | — |
| `SMTP_FROM` | Sender address | — |
| `ADMIN_EMAIL` | Super-admin email that receives access request alerts | — |
| `APP_URL` | Public app URL (used in email links) | `http://localhost:3000` |

---

## Running the Pipeline

All commands assume the virtual environment is active. With uv, prefix with `uv run`.

### 1. Ingest documents

Place source PDFs in the appropriate folder, then run:

```bash
# Incremental (skips already-ingested files)
python ingestion/ingest_fiche.py

# Force re-ingest everything
python ingestion/ingest_fiche.py --force
```

Every run tests the PostgreSQL connection first and exits immediately if it fails.

> `scripts/ingest.py` is a stale entry point (it imports a module that no longer exists) — use `ingestion/ingest_fiche.py` above instead.

**Folder structure for documents:**

```
data/raw/fr/<theme>/      ← French fiches (e.g. data/raw/fr/enregistrement/)
data/raw/ar/<theme>/      ← Arabic fiches (e.g. data/raw/ar/تسجيل/)
data/raw/others/          ← Other legal documents
```

The `<theme>` subfolder name becomes the `theme` metadata field, enabling theme-scoped retrieval at query time.

### 2. Test the parser and chunker

```bash
# Test on the first PDF found in data/raw/
python ingestion/test_chunker_parser.py

# Test on all PDFs
python ingestion/test_chunker_parser.py --all

# Test on a specific file
python ingestion/test_chunker_parser.py nom_du_fichier.pdf
```

Test reports are written as JSON to `data/processed/chunks/test_reports/`.

### 3. Start the API server

```bash
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

The API is available at `http://localhost:8000`. The built-in chat UI is served at `GET /`. Interactive API docs at `/docs`.

### 4. Notebooks

```bash
jupyter notebook notebooks/
# or with uv:
uv run jupyter notebook notebooks/
```

---

## API

### Chat

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/` | — | Built-in chat UI (HTML) |
| `POST` | `/api/chat` | — | Submit a question; returns JSON with answer + source chunks |
| `POST` | `/api/chat/stream` | — | Streaming response (SSE, Vercel AI SDK UI Message Stream v1) |

**Chat request body:**

```json
{
  "question": "Quels sont les droits d'enregistrement sur une vente immobilière ?",
  "langue": "fr",
  "top_k": 10,
  "top_n": 6,
  "theme": "enregistrement",
  "history": [
    { "role": "user", "content": "..." },
    { "role": "assistant", "content": "..." }
  ]
}
```

- `theme` (optional): restrict retrieval to a specific topic area.
- `history` (optional): conversation history for follow-up question reformulation.
- Small talk (greetings, thank-you, etc.) in French and Arabic is handled with a canned reply — no retrieval or LLM call is made.

**Streaming endpoint** emits SSE events: `start`, `data-status` (transient progress), `data-chunks` (sources), `text-start`/`text-delta`/`text-end` (token stream), `data-meta`, `finish`, `[DONE]`.

### Health & Stats

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | — | Liveness check: DB status, corpus size, reranker model |
| `GET` | `/api/stats` | Admin | Chunk counts by source file and language |

### Document Management (Admin)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/ingest` | Admin | Upload a PDF and trigger background ingestion |
| `DELETE` | `/api/documents/{source_file}` | Admin | Remove a document and all its chunks from the corpus |
| `GET` | `/api/themes` | Admin | List distinct themes indexed in the corpus |

### Q&A Logs & Evaluation (Admin)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/logs` | Admin | Retrieve recent Q/A logs (all or golden-only) |
| `PATCH` | `/api/logs/{log_id}/annotate` | Admin | Add a ground-truth answer and mark the entry as golden |
| `GET` | `/api/export/ragas` | Admin | Export Q&A pairs in RAGAS format (golden or all) |

---

## Authentication

The API uses **JWT tokens stored in httpOnly cookies** (`admin_token`). There are two roles: `admin` and `super_admin`.

### Auth routes

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/login` | Login with email + password; sets the `admin_token` cookie |
| `POST` | `/api/auth/logout` | Clears the auth cookie |
| `GET` | `/api/auth/me` | Returns the current user's profile |
| `POST` | `/api/auth/register` | Request access (creates a `pending` account) |

### User management routes (super_admin only)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/admin/users` | List all users |
| `PATCH` | `/api/admin/users/{id}/approve` | Activate a pending account |
| `PATCH` | `/api/admin/users/{id}/disable` | Disable an active account |

### Domain allowlist

Self-registration is restricted to email domains defined in `api/auth.py`:

```python
ALLOWED_DOMAINS = {
    "finances.gov.tn",
    "impots.gov.tn",
    "douane.gov.tn",
    "giz.de",
}
```

When a new user registers, the super_admin receives an email notification (if SMTP is configured). Once approved, the user receives a confirmation email.

### First-time setup

Create the initial super_admin via CLI — the web registration flow requires an existing super_admin to approve accounts:

```bash
python scripts/create_user.py
```

---

## Evaluation

### Golden dataset

Every query processed by the API is automatically logged in the `qa_logs` PostgreSQL table with full metadata (latency, provider, model, chunks used). Admins can annotate any log entry with a ground-truth answer via `PATCH /api/logs/{id}/annotate`, marking it as golden.

### RAGAS evaluation

Export the golden dataset and run RAGAS:

```bash
# Export golden Q&A pairs
GET /api/export/ragas?golden_only=true

# Or export everything (auto-evaluation without ground truth)
GET /api/export/ragas?golden_only=false

# Run the RAGAS harness
python evaluation/ragas_eval.py
```

RAGAS metrics measured: faithfulness, answer relevancy, context precision, context recall.

---

## Development Notes

- **Chunker:** Docling is the primary chunker for all document types (FR, AR, others). It uses IBM's DocLayNet visual layout model to detect section headers in bold even in scanned/complex PDFs, achieving 89%+ fidelity on tested DGI documents. Legacy regex chunkers (`chunker_dgi.py`, `chunker_ar.py`) are kept as fallbacks.
- **Embedding model:** `intfloat/multilingual-e5-large` replaced `OrdalieTech/Solon-embeddings-large-0.1` to support both French and Arabic in the same vector space (1024-dim).
- **LLM provider:** Groq is the recommended provider for production (LPU-based, ultra-low latency). Switch providers by setting `LLM_PROVIDER` in `.env`. Token streaming is natively supported for Groq, OpenAI, and OpenRouter; other providers fall back to single-response.
- **Reranker:** `BAAI/bge-reranker-v2-m3` handles both French and Arabic. Disable with `USE_RERANKER=false` if GPU memory is limited.
- **Query reformulation:** Follow-up questions are automatically rewritten into standalone queries using the same LLM (up to 4 turns of history, truncated). Cross-language reformulation is blocked to prevent topic contamination.
- **Abrogated documents:** Chunks carry an `est_abroge` flag; abrogated chunks are sorted to the bottom of retrieval results.
- **Theme filtering:** Both the dense and BM25 retrievers support an optional `theme` parameter for corpus partitioning.
- **Incremental ingestion:** The manifest at `data/processed/processed_files.json` tracks ingested files. Only new PDFs are processed on each run unless `--force` is passed.
- **Chunk ID stability:** Chunk IDs are deterministic hashes of content + metadata, enabling safe incremental re-ingestion without duplicates.
- **No pytest suite:** Integration testing is done via `ingestion/test_chunker_parser.py` against real DGI PDFs, and `scripts/test_rag.py` for end-to-end smoke tests.
- **GraphRAG (Phase 2):** `retrieval/graph_search.py` is a skeleton. Neo4j integration is planned but not yet active.

---

![System overview](image.png)

---

*Built with the support of the GIZ modernisation programme for DGI Tunisia.*
