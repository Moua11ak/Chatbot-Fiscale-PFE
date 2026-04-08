# RAG Fiscal DGI

**Conversational AI assistant for Tunisian fiscal law — built on a hybrid Retrieval-Augmented Generation architecture.**

Developed as part of a modernisation initiative between the **Direction Générale des Impôts (DGI) Tunisia** and **GIZ**, this system allows practitioners and citizens to query official *fiches documentaires* — structured fiscal and legal reference documents — in natural language, in both French and Arabic.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Running the Pipeline](#running-the-pipeline)
- [API](#api)
- [Evaluation](#evaluation)
- [Development Notes](#development-notes)

---

## Overview

DGI publishes a large corpus of fiscal guidance documents (fiches documentaires) in PDF format. These documents are dense, legally structured, and critical for tax practitioners. This project turns that static corpus into an interactive knowledge base:

1. **Ingest** — PDFs are parsed, hierarchically chunked, and embedded into a vector database.
2. **Retrieve** — Queries are answered using a hybrid retriever combining dense vector search, BM25 keyword search, and graph-based search, fused via Reciprocal Rank Fusion (RRF) and re-ranked with a cross-encoder.
3. **Generate** — A Mistral-powered LLM composes a grounded, cited answer from the retrieved chunks.

The system supports both **French** and **Arabic** fiscal documents, with dedicated parsers and chunkers for each language.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        INGESTION PIPELINE                       │
│                                                                 │
│  PDF (data/raw/)                                                │
│       │                                                         │
│       ▼                                                         │
│  parser_dgi.py / parser_ar.py                                   │
│  (PyMuPDF + Tesseract / PaddleOCR / EasyOCR / Marker-PDF)      │
│       │                                                         │
│       ▼                                                         │
│  chunker_dgi.py / chunker_ar.py                                 │
│  (Hierarchical section detection — chapitre / section /         │
│   article / références légales)                                 │
│       │                                                         │
│       ▼                                                         │
│  embedder.py                                                    │
│  (Solon-embeddings-large-0.1 / multilingual-e5-large)           │
│       │                                                         │
│       ▼                                                         │
│  PostgreSQL + pgvector (HNSW cosine index)                      │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                       RETRIEVAL PIPELINE                        │
│                                                                 │
│  User Query                                                     │
│       │                                                         │
│       ├──► Dense Search    (pgvector / vector_search.py)        │
│       ├──► BM25 Search     (rank-bm25 / bm25_search.py)         │
│       └──► Graph Search    (Neo4j / graph_search.py)            │
│                 │                                               │
│                 ▼                                               │
│          RRF Fusion         (hybrid_retriever.py)               │
│                 │                                               │
│                 ▼                                               │
│          BGE Cross-Encoder Reranker  (reranker.py)              │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      GENERATION PIPELINE                        │
│                                                                 │
│  Reranked chunks + Query                                        │
│       │                                                         │
│       ▼                                                         │
│  prompt_builder.py  →  llm_client.py (Mistral API)              │
│       │                                                         │
│       ▼                                                         │
│  Cited, grounded answer  →  chat_engine.py  →  API / Streamlit  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Package manager | **uv** (with `pyproject.toml` + `uv.lock`) |
| Language | Python 3.12 |
| PDF parsing | PyMuPDF, Tesseract, PaddleOCR, EasyOCR, Marker-PDF |
| Embeddings | `OrdalieTech/Solon-embeddings-large-0.1` (French legal, 1024-dim) / `intfloat/multilingual-e5-large` |
| Vector store | PostgreSQL + **pgvector** (HNSW index, cosine similarity) |
| Keyword search | `rank-bm25` |
| Graph search | Neo4j |
| Reranker | BGE cross-encoder |
| LLM | Mistral API (dev) — local Mistral (production) |
| API server | FastAPI + Uvicorn |
| UI | Streamlit |
| Evaluation | RAGAS |

---

## Project Structure

```
rag-fiscal-dgi/
│
├── pyproject.toml          # Project metadata and dependencies (uv-managed)
├── uv.lock                 # Locked dependency graph
├── .env.example            # Environment variable template
│
├── data/                   # NOT committed (.gitignore)
│   ├── raw/                # Source documents (PDF, Word)
│   └── processed/
│       └── chunks/         # JSON chunk exports + test reports
│
├── ingestion/
│   ├── parser_dgi.py       # French PDF → ParsedDocument (text, highlights, footnotes)
│   ├── parser_ar.py        # Arabic PDF parser (RTL-aware, bidi)
│   ├── chunker_dgi.py      # Hierarchical chunker for French fiches
│   ├── chunker_ar.py       # Hierarchical chunker for Arabic documents
│   ├── embedder.py         # Sentence-transformer encoder + pgvector upsert
│   ├── metadata.py         # DocumentMetadata / ChunkMetadata dataclasses
│   ├── ingest_fiche.py     # Pipeline orchestration (parse → chunk → embed)
│   └── test_chunker_parser.py  # Integration test against real PDFs
│
├── retrieval/
│   ├── vector_search.py    # Dense retrieval via pgvector
│   ├── bm25_search.py      # BM25 keyword retrieval
│   ├── graph_search.py     # Neo4j graph traversal
│   ├── hybrid_retriever.py # RRF fusion of all retrievers
│   └── reranker.py         # BGE cross-encoder reranking
│
├── generation/
│   ├── llm_client.py       # Mistral API client
│   ├── prompt_builder.py   # Context-aware prompt construction
│   └── chat_engine.py      # Conversational orchestration
│
├── evaluation/             # RAGAS-based evaluation harness
├── api/                    # FastAPI application
├── config/                 # Centralised settings (pydantic-settings)
├── notebooks/              # Exploratory notebooks
├── scripts/
│   └── ingest.py           # CLI entry point for ingestion
└── tests/
```

---

## Getting Started

This project uses **[uv](https://docs.astral.sh/uv/)** — a fast, modern Python package and project manager. Make sure it is installed before proceeding.

### 1. Install uv

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### 2. Clone and set up the project

```bash
git clone <repo-url>
cd rag-fiscal-dgi

# Create virtual environment and install all dependencies from uv.lock
uv sync
```

`uv sync` reads `pyproject.toml` and `uv.lock` to reproduce the exact dependency graph — no separate `pip install` step needed.

### 3. Configure environment variables

```bash
cp .env.example .env
# Edit .env and fill in the required values (see Configuration section)
```

### 4. Set up PostgreSQL with pgvector

```bash
psql -U postgres -h <host> -c "CREATE DATABASE rag_fiscal;"
psql -U postgres -h <host> -d rag_fiscal -c "CREATE EXTENSION vector;"
```

> **WSL users:** Use the Windows host IP address (found via `cat /etc/resolv.conf | grep nameserver`) rather than `localhost` in your `POSTGRES_URL`.

---

## Configuration

All settings live in `.env`. Key variables:

| Variable | Description |
|---|---|
| `POSTGRES_URL` | PostgreSQL connection string with pgvector enabled |
| `EMBEDDING_MODEL` | Embedding model identifier (default: `OrdalieTech/Solon-embeddings-large-0.1`) |
| `MISTRAL_API_KEY` | API key for Mistral AI (required for generation) |
| `NEO4J_URI` | Neo4j connection URI (required for graph search) |
| `NEO4J_USER` | Neo4j username |
| `NEO4J_PASSWORD` | Neo4j password |

---

## Running the Pipeline

All commands are run inside the `uv` environment. Prefix with `uv run` or activate the environment first with `source .venv/bin/activate`.

### Ingestion

```bash
# Place source PDFs in data/raw/, then run:
uv run python scripts/ingest.py
```

This parses every PDF, detects the document hierarchy (chapitres, sections, articles, références légales), encodes each chunk, and upserts into pgvector.

### Testing the parser and chunker

```bash
# Test on the first PDF found in data/raw/
uv run python ingestion/test_chunker_parser.py

# Test on all PDFs
uv run python ingestion/test_chunker_parser.py --all

# Test on a specific file
uv run python ingestion/test_chunker_parser.py nom_du_fichier.pdf
```

Test reports are written as JSON to `data/processed/chunks/test_reports/`.

### API server

```bash
uv run uvicorn api.main:app --reload
```

The API will be available at `http://localhost:8000`. Interactive docs at `/docs`.

### Streamlit UI

```bash
uv run streamlit run app.py
```

### Notebooks

```bash
uv run jupyter notebook notebooks/
```

---

## API

The FastAPI application exposes a conversational endpoint over the full RAG pipeline. Key routes (see `/docs` for full schema):

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/chat` | Submit a question; returns a grounded answer with source citations |
| `GET` | `/health` | Liveness check |

---

## Evaluation

The `evaluation/` module uses **RAGAS** to measure retrieval and generation quality across standard RAG metrics: faithfulness, answer relevancy, context precision, and context recall.

```bash
uv run python evaluation/run_eval.py
```

---

## Development Notes

- **Python version:** 3.12 is required. The `.python-version` file enforces this via pyenv / uv.
- **Active ingestion pipeline:** `ingest_fiche.py` + `scripts/ingest.py` (pgvector-backed). The legacy `ingest_pipeline.py` using FAISS is retained for reference but is no longer used.
- **Embedding model:** `OrdalieTech/Solon-embeddings-large-0.1` is the primary model (French legal domain, 1024-dim). Fall back to `intfloat/multilingual-e5-large` for multilingual coverage.
- **Arabic support:** `parser_ar.py` and `chunker_ar.py` handle RTL documents using `arabic-reshaper` and `python-bidi`.
- **OCR fallback chain:** Tesseract → PaddleOCR → EasyOCR → Marker-PDF, depending on document quality.
- **No pytest suite:** Integration testing is done via `test_chunker_parser.py` against real DGI PDFs.
- **Chunk ID stability:** Chunk IDs are deterministic hashes of content + metadata, enabling safe incremental re-ingestion without duplicates.

---

![System overview](image.png)

---

*Built with the support of the GIZ modernisation programme for DGI Tunisia.*
