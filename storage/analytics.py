"""
Agrégations analytiques (lecture seule) sur qa_logs + users.

Alimente le tableau de bord d'administration (GET /api/analytics).
Toutes les requêtes sont en LECTURE SEULE : aucune écriture, aucune
modification de schéma. Chaque métrique est isolée dans son propre bloc
try/except — une ligne inattendue ou une table vide ne peut jamais faire
échouer l'ensemble du tableau de bord ; dans ce cas la métrique retombe
simplement sur sa valeur par défaut (0 / liste vide).

Les « tokens » ne sont pas journalisés par le pipeline : ils sont ESTIMÉS
à partir de la longueur des textes stockés (~4 caractères par token), et
présentés comme tels côté interface.
"""
from typing import Dict, List

import psycopg2
import psycopg2.extras
from loguru import logger

from config.settings import POSTGRES_URL

# Heuristique d'estimation : ~4 caractères par token (ordre de grandeur usuel).
_CHARS_PER_TOKEN = 4.0


def _default_payload(days: int) -> Dict:
    """Structure complète avec valeurs neutres — jamais de clé manquante."""
    return {
        "total_questions": 0,
        "total_golden": 0,
        "total_annotated": 0,
        "annotation_rate": 0.0,
        "total_users": 0,
        "active_users": 0,
        "pending_users": 0,
        "abroge_exposed": 0,
        "avg_latency_retrieval_ms": 0.0,
        "avg_latency_generation_ms": 0.0,
        "tokens_est_total": 0,
        "tokens_est_prompt": 0,
        "tokens_est_completion": 0,
        "window_days": days,
        "by_model": [],
        "by_provider": [],
        "by_language": [],
        "by_day": [],
        "top_documents": [],
        "first_question_at": None,
        "last_question_at": None,
    }


def get_analytics(days: int = 30) -> Dict:
    """
    Retourne toutes les métriques d'usage du tableau de bord.

    `days` borne la série temporelle (volume par jour) ; les totaux globaux
    (questions, dorées, tokens…) portent sur l'intégralité de l'historique.
    """
    days = max(1, min(int(days), 365))   # garde-fou
    out = _default_payload(days)

    try:
        conn = psycopg2.connect(POSTGRES_URL)
    except Exception as e:
        logger.error(f"[analytics] connexion DB impossible : {e}")
        return out

    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # ── Totaux globaux qa_logs ───────────────────────────────────────────
        try:
            cur.execute("""
                SELECT
                    COUNT(*)                                              AS total,
                    COUNT(*) FILTER (WHERE is_golden)                     AS golden,
                    COUNT(*) FILTER (WHERE ground_truth IS NOT NULL
                                       AND ground_truth <> '')            AS annotated,
                    MIN(created_at)                                       AS first_at,
                    MAX(created_at)                                       AS last_at
                FROM qa_logs;
            """)
            row = cur.fetchone() or {}
            out["total_questions"] = int(row.get("total") or 0)
            out["total_golden"] = int(row.get("golden") or 0)
            out["total_annotated"] = int(row.get("annotated") or 0)
            out["first_question_at"] = row.get("first_at")
            out["last_question_at"] = row.get("last_at")
            if out["total_questions"]:
                out["annotation_rate"] = round(
                    100.0 * out["total_annotated"] / out["total_questions"], 1
                )
        except Exception as e:
            logger.warning(f"[analytics] totaux qa_logs : {e}")

        # ── Latence moyenne (retrieval vs génération) ────────────────────────
        try:
            cur.execute("""
                SELECT
                    COALESCE(AVG(latency_retrieval_ms), 0)  AS avg_ret,
                    COALESCE(AVG(latency_generation_ms), 0) AS avg_gen
                FROM qa_logs;
            """)
            row = cur.fetchone() or {}
            out["avg_latency_retrieval_ms"] = round(float(row.get("avg_ret") or 0), 1)
            out["avg_latency_generation_ms"] = round(float(row.get("avg_gen") or 0), 1)
        except Exception as e:
            logger.warning(f"[analytics] latence : {e}")

        # ── Tokens estimés (≈ 4 car./token) ──────────────────────────────────
        try:
            cur.execute("""
                SELECT
                    COALESCE(SUM(length(question)), 0)         AS q_chars,
                    COALESCE(SUM(length(answer)), 0)           AS a_chars,
                    COALESCE(SUM(length(contexts::text)), 0)   AS ctx_chars
                FROM qa_logs;
            """)
            row = cur.fetchone() or {}
            q_chars = float(row.get("q_chars") or 0)
            a_chars = float(row.get("a_chars") or 0)
            ctx_chars = float(row.get("ctx_chars") or 0)
            prompt = int((q_chars + ctx_chars) / _CHARS_PER_TOKEN)
            completion = int(a_chars / _CHARS_PER_TOKEN)
            out["tokens_est_prompt"] = prompt
            out["tokens_est_completion"] = completion
            out["tokens_est_total"] = prompt + completion
        except Exception as e:
            logger.warning(f"[analytics] tokens estimés : {e}")

        # ── Répartition par modèle ───────────────────────────────────────────
        try:
            cur.execute("""
                SELECT
                    COALESCE(NULLIF(model, ''), '—')    AS model,
                    COALESCE(NULLIF(provider, ''), '—') AS provider,
                    COUNT(*)                            AS count
                FROM qa_logs
                GROUP BY 1, 2
                ORDER BY count DESC
                LIMIT 12;
            """)
            out["by_model"] = [
                {"model": r["model"], "provider": r["provider"], "count": int(r["count"])}
                for r in cur.fetchall()
            ]
        except Exception as e:
            logger.warning(f"[analytics] par modèle : {e}")

        # ── Répartition par fournisseur ──────────────────────────────────────
        try:
            cur.execute("""
                SELECT COALESCE(NULLIF(provider, ''), '—') AS label, COUNT(*) AS count
                FROM qa_logs
                GROUP BY 1
                ORDER BY count DESC;
            """)
            out["by_provider"] = [
                {"label": r["label"], "count": int(r["count"])} for r in cur.fetchall()
            ]
        except Exception as e:
            logger.warning(f"[analytics] par fournisseur : {e}")

        # ── Répartition par langue ───────────────────────────────────────────
        try:
            cur.execute("""
                SELECT COALESCE(NULLIF(langue, ''), '?') AS label, COUNT(*) AS count
                FROM qa_logs
                GROUP BY 1
                ORDER BY count DESC;
            """)
            out["by_language"] = [
                {"label": r["label"], "count": int(r["count"])} for r in cur.fetchall()
            ]
        except Exception as e:
            logger.warning(f"[analytics] par langue : {e}")

        # ── Volume par jour (série continue, jours vides inclus) ─────────────
        try:
            cur.execute("""
                SELECT
                    to_char(gs.d, 'YYYY-MM-DD') AS date,
                    COALESCE(c.n, 0)            AS count
                FROM generate_series(
                        CURRENT_DATE - (%(days)s - 1) * INTERVAL '1 day',
                        CURRENT_DATE,
                        INTERVAL '1 day'
                     ) AS gs(d)
                LEFT JOIN (
                    SELECT created_at::date AS day, COUNT(*) AS n
                    FROM qa_logs
                    WHERE created_at >= CURRENT_DATE - (%(days)s - 1) * INTERVAL '1 day'
                    GROUP BY 1
                ) c ON c.day = gs.d::date
                ORDER BY gs.d;
            """, {"days": days})
            out["by_day"] = [
                {"date": r["date"], "count": int(r["count"])} for r in cur.fetchall()
            ]
        except Exception as e:
            logger.warning(f"[analytics] volume par jour : {e}")

        # ── Documents les plus cités (via chunks_meta JSONB) ─────────────────
        try:
            cur.execute("""
                SELECT elem->>'source_file' AS label, COUNT(*) AS count
                FROM qa_logs, LATERAL jsonb_array_elements(chunks_meta) AS elem
                WHERE COALESCE(elem->>'source_file', '') <> ''
                GROUP BY 1
                ORDER BY count DESC
                LIMIT 12;
            """)
            out["top_documents"] = [
                {"label": r["label"], "count": int(r["count"])} for r in cur.fetchall()
            ]
        except Exception as e:
            logger.warning(f"[analytics] documents cités : {e}")

        # ── Réponses exposées à au moins un chunk abrogé ─────────────────────
        try:
            cur.execute("""
                SELECT COUNT(*) AS n
                FROM qa_logs q
                WHERE EXISTS (
                    SELECT 1
                    FROM jsonb_array_elements(q.chunks_meta) AS e
                    WHERE e->>'est_abroge' = 'true'
                );
            """)
            row = cur.fetchone() or {}
            out["abroge_exposed"] = int(row.get("n") or 0)
        except Exception as e:
            logger.warning(f"[analytics] exposition abrogés : {e}")

        # ── Utilisateurs ─────────────────────────────────────────────────────
        try:
            cur.execute("""
                SELECT
                    COUNT(*)                                   AS total,
                    COUNT(*) FILTER (WHERE status = 'active')  AS active,
                    COUNT(*) FILTER (WHERE status = 'pending') AS pending
                FROM users;
            """)
            row = cur.fetchone() or {}
            out["total_users"] = int(row.get("total") or 0)
            out["active_users"] = int(row.get("active") or 0)
            out["pending_users"] = int(row.get("pending") or 0)
        except Exception as e:
            logger.warning(f"[analytics] utilisateurs : {e}")

        cur.close()
    finally:
        conn.close()

    return out
