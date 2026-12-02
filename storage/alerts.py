"""
Alertes du tableau de bord — évaluation de seuils + anti-spam email.

Les règles sont évaluées à la volée au chargement du tableau de bord analytique
(GET /api/analytics) : aucune tâche planifiée, aucun pipeline. Chaque règle
compare une métrique déjà calculée par `storage.analytics.get_analytics` (ou,
pour les tokens, une petite requête « mois courant ») à un seuil configuré dans
`config.settings`. Un seuil à 0 désactive la règle.

Les alertes qui se déclenchent sont :
  • renvoyées dans la réponse analytique → bannière in-app ;
  • poussées par email au super_admin, avec un verrou anti-spam (`alert_state`)
    qui empêche de ré-émettre la même règle avant `ALERT_COOLDOWN_HOURS`.

Comme pour l'analytique, chaque bloc est isolé : une erreur sur une règle ne
peut jamais faire échouer le tableau de bord.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, List

import psycopg2
import psycopg2.extras
from loguru import logger

from config.settings import (
    POSTGRES_URL,
    ALERT_ABROGE_MAX,
    ALERT_TOKENS_MONTHLY_BUDGET,
    ALERT_LATENCY_MAX_MS,
    ALERT_COOLDOWN_HOURS,
)

# Même heuristique que storage.analytics (~4 caractères par token).
_CHARS_PER_TOKEN = 4.0


def init_alerts_table() -> None:
    """Crée la table d'état anti-spam si absente (idempotent)."""
    try:
        conn = psycopg2.connect(POSTGRES_URL)
    except Exception as e:
        logger.error(f"[alerts] connexion DB impossible (init) : {e}")
        return
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS alert_state (
                rule_key     TEXT PRIMARY KEY,
                last_sent_at TIMESTAMPTZ NOT NULL
            );
        """)
        conn.commit()
        cur.close()
    except Exception as e:
        logger.error(f"[alerts] init table : {e}")
    finally:
        conn.close()


def _tokens_this_month() -> int:
    """Tokens ESTIMÉS (≈4 car./token) sur le mois calendaire courant."""
    try:
        conn = psycopg2.connect(POSTGRES_URL)
    except Exception as e:
        logger.warning(f"[alerts] connexion DB (tokens mois) : {e}")
        return 0
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT COALESCE(SUM(
                       length(question) + length(answer) + length(contexts::text)
                   ), 0) AS chars
            FROM qa_logs
            WHERE created_at >= date_trunc('month', CURRENT_DATE);
        """)
        row = cur.fetchone()
        cur.close()
        chars = float(row[0]) if row and row[0] else 0.0
        return int(chars / _CHARS_PER_TOKEN)
    except Exception as e:
        logger.warning(f"[alerts] tokens mois : {e}")
        return 0
    finally:
        conn.close()


def evaluate_alerts(payload: Dict) -> List[Dict]:
    """
    Applique les règles de seuil aux métriques du tableau de bord.

    `payload` est le dict retourné par `get_analytics`. Retourne une liste
    d'alertes déclenchées, chacune : {key, level, title, message, value, threshold}.
    `level` ∈ {'warning', 'critical'}.
    """
    alerts: List[Dict] = []

    # ── Règle 1 : exposition à des textes abrogés ────────────────────────────
    try:
        exposed = int(payload.get("abroge_exposed") or 0)
        if ALERT_ABROGE_MAX > 0 and exposed > ALERT_ABROGE_MAX:
            alerts.append({
                "key": "abroge_exposed",
                "level": "critical",
                "title": "Réponses citant un texte abrogé",
                "message": (
                    f"{exposed} réponses s'appuient sur au moins un texte abrogé "
                    f"(seuil : {ALERT_ABROGE_MAX}). Risque de conformité — "
                    f"vérifiez le corpus et les chunks marqués abrogés."
                ),
                "value": exposed,
                "threshold": ALERT_ABROGE_MAX,
            })
    except Exception as e:
        logger.warning(f"[alerts] règle abrogés : {e}")

    # ── Règle 2 : budget de tokens estimés (mois courant) ────────────────────
    try:
        if ALERT_TOKENS_MONTHLY_BUDGET > 0:
            monthly = _tokens_this_month()
            if monthly > ALERT_TOKENS_MONTHLY_BUDGET:
                monthly_fmt = f"{monthly:,}".replace(",", " ")
                budget_fmt = f"{ALERT_TOKENS_MONTHLY_BUDGET:,}".replace(",", " ")
                alerts.append({
                    "key": "tokens_monthly",
                    "level": "warning",
                    "title": "Budget de tokens dépassé (mois courant)",
                    "message": (
                        f"≈ {monthly_fmt} tokens estimés ce mois-ci, au-delà du budget "
                        f"de {budget_fmt}. Estimation à partir de la longueur des textes "
                        f"— à confirmer côté fournisseur."
                    ),
                    "value": monthly,
                    "threshold": ALERT_TOKENS_MONTHLY_BUDGET,
                })
    except Exception as e:
        logger.warning(f"[alerts] règle tokens : {e}")

    # ── Règle 3 : latence moyenne de génération ──────────────────────────────
    try:
        gen = float(payload.get("avg_latency_generation_ms") or 0)
        if ALERT_LATENCY_MAX_MS > 0 and gen > ALERT_LATENCY_MAX_MS:
            alerts.append({
                "key": "latency_generation",
                "level": "warning",
                "title": "Latence de génération élevée",
                "message": (
                    f"Latence moyenne de génération de {gen:.0f} ms "
                    f"(seuil : {ALERT_LATENCY_MAX_MS} ms). Le fournisseur de modèle "
                    f"est peut-être dégradé."
                ),
                "value": int(gen),
                "threshold": ALERT_LATENCY_MAX_MS,
            })
    except Exception as e:
        logger.warning(f"[alerts] règle latence : {e}")

    return alerts


def _due_for_email(rule_key: str) -> bool:
    """Vrai si la règle n'a pas été envoyée depuis ALERT_COOLDOWN_HOURS.

    Enregistre l'envoi (UPSERT) dans le même mouvement : renvoyer True implique
    que l'appelant VA envoyer l'email. En cas de souci DB, on renvoie False
    (mieux vaut rater une alerte email que d'en envoyer en boucle).
    """
    try:
        conn = psycopg2.connect(POSTGRES_URL)
    except Exception as e:
        logger.warning(f"[alerts] connexion DB (cooldown) : {e}")
        return False
    try:
        cur = conn.cursor()
        now = datetime.now(timezone.utc)
        cur.execute("SELECT last_sent_at FROM alert_state WHERE rule_key = %s;", (rule_key,))
        row = cur.fetchone()
        if row and row[0]:
            last = row[0]
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if now - last < timedelta(hours=ALERT_COOLDOWN_HOURS):
                cur.close()
                return False
        cur.execute("""
            INSERT INTO alert_state (rule_key, last_sent_at)
            VALUES (%s, %s)
            ON CONFLICT (rule_key) DO UPDATE SET last_sent_at = EXCLUDED.last_sent_at;
        """, (rule_key, now))
        conn.commit()
        cur.close()
        return True
    except Exception as e:
        logger.warning(f"[alerts] cooldown {rule_key} : {e}")
        return False
    finally:
        conn.close()


def dispatch_alert_emails(alerts: List[Dict]) -> None:
    """Envoie un email par alerte déclenchée au super_admin, avec anti-spam.

    Pensé pour tourner en BackgroundTask : ne lève jamais, journalise seulement.
    """
    # Import tardif pour éviter un cycle d'import au démarrage.
    from api.mailer import notify_alert

    for a in alerts:
        try:
            if _due_for_email(a["key"]):
                notify_alert(a["title"], a["message"], a.get("level", "warning"))
        except Exception as e:
            logger.warning(f"[alerts] dispatch email {a.get('key')} : {e}")
