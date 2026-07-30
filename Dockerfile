# syntax=docker/dockerfile:1

# ── Stage 1: grab the uv binary (no need to pip-install it) ─────────────────
FROM ghcr.io/astral-sh/uv:0.11.28 AS uv

# ── Stage 2: runtime image ───────────────────────────────────────────────────
FROM python:3.12-slim

# torch's CPU wheel needs libgomp at runtime; ca-certificates for HTTPS calls
# to Groq/OpenAI/HuggingFace.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app

# Dependencies first, code second: this layer only invalidates when
# pyproject.toml/uv.lock change, not on every source edit.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Now the actual application code — only the packages api/main.py's import
# chain touches (see conversation: ingestion/embedder.py is used, but the
# OCR/parsing modules elsewhere in ingestion/ are not imported at runtime).
COPY api/ ./api/
COPY config/ ./config/
COPY generation/ ./generation/
COPY ingestion/ ./ingestion/
COPY retrieval/ ./retrieval/
COPY storage/ ./storage/

# Create the HF cache dir (mounted as a volume in compose) and chown the
# whole home dir *before* switching users — Docker copies this ownership
# into the named volume the first time it's mounted here. Without this,
# Docker creates that path as root and appuser can't write to it (or to
# uv's own cache dir, which lives alongside it under ~/.cache).
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /home/appuser/.cache/huggingface \
    && chown -R appuser:appuser /home/appuser /app
USER appuser

ENV PATH="/app/.venv/bin:$PATH"
ENV UV_CACHE_DIR="/app/.cache/uv"

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
