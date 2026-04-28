"""
Stockage des paires Q/R dans PostgreSQL pour evaluation et constitution
du dataset doré (golden dataset) utilisé par RAGAS.

Schema :
    qa_logs(id, question, answer, contexts, chunks_meta, langue,
            top_k, top_n, latency_retrieval_ms, latency_generation_ms,
            provider, model, ground_truth, is_golden, created_at)
"""
import json
from typing import List, Dict, Optional

import psycopg2
import psycopg2.extras
from loguru import logger

from config.settings import POSTGRES_URL


# ── Table ─────────────────────────────────────────────────────────────────────

def init_table():
    """Crée la table qa_logs si elle n'existe pas."""
    sql = """
    CREATE TABLE IF NOT EXISTS qa_logs (
        id                    SERIAL PRIMARY KEY,
        question              TEXT NOT NULL,
        answer                TEXT NOT NULL,
        contexts              JSONB NOT NULL DEFAULT '[]',
        chunks_meta           JSONB NOT NULL DEFAULT '[]',
        langue                VARCHAR(10),
        top_k                 INTEGER,
        top_n                 INTEGER,
        latency_retrieval_ms  FLOAT,
        latency_generation_ms FLOAT,
        provider              VARCHAR(50),
        model                 VARCHAR(100),
        ground_truth          TEXT,
        is_golden             BOOLEAN NOT NULL DEFAULT FALSE,
        created_at            TIMESTAMP NOT NULL DEFAULT NOW()
    );
    """
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(sql)
    conn.commit()
    cur.close()
    conn.close()
    logger.info("Table qa_logs prete")


# ── Ecriture ──────────────────────────────────────────────────────────────────

def log_qa(
    question: str,
    answer: str,
    chunks: List[Dict],
    langue: Optional[str],
    top_k: int,
    top_n: int,
    latency_retrieval_ms: float,
    latency_generation_ms: float,
    provider: str,
    model: str,
) -> int:
    """
    Enregistre une paire Q/R dans qa_logs.
    Retourne l'id du nouvel enregistrement.

    chunks peut etre une liste de ChunkInfo (API) ou de dicts bruts (retriever).
    """
    # Extraire les textes des chunks (contextes pour RAGAS)
    contexts: List[str] = []
    for c in chunks:
        if isinstance(c, dict):
            contexts.append(c.get("excerpt") or c.get("text") or "")
        else:
            contexts.append(getattr(c, "excerpt", "") or getattr(c, "text", ""))

    # Métadonnées légères des chunks (source, score, abrogé)
    chunks_meta: List[Dict] = []
    for c in chunks:
        if isinstance(c, dict):
            chunks_meta.append({
                "source_file":  c.get("source_file", ""),
                "context":      c.get("context", ""),
                "rerank_score": c.get("rerank_score"),
                "rrf_score":    c.get("rrf_score"),
                "est_abroge":   c.get("est_abroge", False),
            })
        else:
            chunks_meta.append({
                "source_file":  getattr(c, "source_file", ""),
                "context":      getattr(c, "context", ""),
                "rerank_score": getattr(c, "rerank_score", None),
                "rrf_score":    getattr(c, "rrf_score", None),
                "est_abroge":   getattr(c, "est_abroge", False),
            })

    sql = """
        INSERT INTO qa_logs (
            question, answer, contexts, chunks_meta,
            langue, top_k, top_n,
            latency_retrieval_ms, latency_generation_ms,
            provider, model
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
    """
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(sql, (
        question, answer,
        json.dumps(contexts, ensure_ascii=False),
        json.dumps(chunks_meta, ensure_ascii=False),
        langue, top_k, top_n,
        latency_retrieval_ms, latency_generation_ms,
        provider, model,
    ))
    record_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    logger.debug(f"QA loggé id={record_id} | '{question[:60]}'")
    return record_id


# ── Annotation ────────────────────────────────────────────────────────────────

def annotate(log_id: int, ground_truth: str, is_golden: bool = True):
    """
    Ajoute la réponse de référence et marque l'entrée comme dorée.
    Appelé manuellement par un expert DGI via l'interface.
    """
    sql = """
        UPDATE qa_logs
        SET ground_truth = %s, is_golden = %s
        WHERE id = %s;
    """
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(sql, (ground_truth, is_golden, log_id))
    conn.commit()
    cur.close()
    conn.close()
    logger.info(f"QA id={log_id} annote (is_golden={is_golden})")


# ── Lecture ───────────────────────────────────────────────────────────────────

def get_logs(limit: int = 100, only_golden: bool = False) -> List[Dict]:
    """Retourne les derniers logs (tous ou uniquement les dorés)."""
    sql = "SELECT * FROM qa_logs"
    if only_golden:
        sql += " WHERE is_golden = TRUE"
    sql += " ORDER BY created_at DESC LIMIT %s;"

    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(sql, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    conn.close()
    return rows


# ── Export RAGAS ──────────────────────────────────────────────────────────────

def export_ragas(only_golden: bool = True) -> List[Dict]:
    """
    Exporte les paires Q/R au format RAGAS :
        [{ question, answer, contexts, ground_truth }]

    Si only_golden=True (défaut), n'exporte que les entrées validées par un expert.
    Si only_golden=False, exporte tout (utile pour évaluation automatique sans GT).
    """
    rows = get_logs(limit=10_000, only_golden=only_golden)
    result = []
    for r in rows:
        contexts = r["contexts"]
        if isinstance(contexts, str):
            contexts = json.loads(contexts)
        result.append({
            "question":     r["question"],
            "answer":       r["answer"],
            "contexts":     contexts,
            "ground_truth": r["ground_truth"] or "",
        })
    return result
