"""
Notifications email — SMTP standard (smtplib)
"""
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from loguru import logger

SMTP_HOST     = os.getenv("SMTP_HOST", "")
SMTP_PORT     = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER     = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM     = os.getenv("SMTP_FROM", "") or SMTP_USER
ADMIN_EMAIL   = os.getenv("ADMIN_EMAIL", "")
APP_URL       = os.getenv("APP_URL", "http://localhost:3000")


def _send(to: str, subject: str, body_html: str) -> None:
    if not all([SMTP_HOST, SMTP_USER, SMTP_PASSWORD, to]):
        logger.warning(f"SMTP non configuré — email ignoré → {to} | {subject}")
        logger.info(f"[dev] Contenu de l'email qui aurait été envoyé à {to} :\n{body_html}")
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = SMTP_FROM
        msg["To"]      = to
        msg.attach(MIMEText(body_html, "html", "utf-8"))
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
            s.starttls()
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.sendmail(SMTP_FROM, [to], msg.as_string())
        logger.info(f"Email envoyé → {to} | {subject}")
    except Exception as exc:
        logger.error(f"Échec envoi email → {to} : {exc}")


def notify_admin_pending_user(name: str, email: str) -> None:
    """Alerte le super_admin qu'une nouvelle demande d'accès est en attente."""
    users_url = f"{APP_URL}/admin/users"
    _send(
        to=ADMIN_EMAIL,
        subject=f"[DGI RAG] Nouvelle demande d'accès — {name}",
        body_html=f"""
        <p>Bonjour,</p>
        <p>Une nouvelle demande d'accès a été soumise :</p>
        <ul>
          <li><strong>Nom :</strong> {name}</li>
          <li><strong>Email :</strong> {email}</li>
        </ul>
        <p>Rendez-vous sur le panneau d'administration pour approuver ou rejeter :</p>
        <p><a href="{users_url}">{users_url}</a></p>
        <p>— Système RAG DGI</p>
        """,
    )


def notify_user_approved(name: str, email: str) -> None:
    """Informe l'agent que son compte est actif."""
    login_url = f"{APP_URL}/admin/login"
    _send(
        to=email,
        subject="[DGI RAG] Votre accès a été approuvé",
        body_html=f"""
        <p>Bonjour {name},</p>
        <p>Votre demande d'accès à l'assistant fiscal DGI a été <strong>approuvée</strong>.</p>
        <p>Vous pouvez maintenant vous connecter :</p>
        <p><a href="{login_url}">{login_url}</a></p>
        <p>— Direction Générale des Impôts</p>
        """,
    )


def send_verification_email(name: str, email: str, token: str) -> None:
    """Lien de vérification pour un compte 'user' auto-inscrit (accès chat)."""
    verify_url = f"{APP_URL}/verify-email?token={token}"
    _send(
        to=email,
        subject="[DGI RAG] Bienvenue — confirmez votre email",
        body_html=f"""
        <p>Bonjour {name},</p>
        <p>Bienvenue sur l'assistant fiscal DGI. Confirmez votre adresse email pour activer votre compte :</p>
        <p><a href="{verify_url}">{verify_url}</a></p>
        <p>— Direction Générale des Impôts</p>
        """,
    )


def notify_admin_upgrade_request(name: str, email: str) -> None:
    """Alerte le super_admin qu'un compte 'user' existant demande l'accès administrateur."""
    users_url = f"{APP_URL}/admin/users"
    _send(
        to=ADMIN_EMAIL,
        subject=f"[DGI RAG] Demande d'accès administrateur — {name}",
        body_html=f"""
        <p>Bonjour,</p>
        <p>Un compte utilisateur existant demande l'accès administrateur :</p>
        <ul>
          <li><strong>Nom :</strong> {name}</li>
          <li><strong>Email :</strong> {email}</li>
        </ul>
        <p>Rendez-vous sur le panneau d'administration pour promouvoir ce compte :</p>
        <p><a href="{users_url}">{users_url}</a></p>
        <p>— Système RAG DGI</p>
        """,
    )


def notify_user_promoted(name: str, email: str) -> None:
    """Informe l'agent que son compte a été promu administrateur."""
    admin_url = f"{APP_URL}/admin"
    _send(
        to=email,
        subject="[DGI RAG] Votre compte a été promu administrateur",
        body_html=f"""
        <p>Bonjour {name},</p>
        <p>Votre compte dispose désormais de l'accès administrateur.</p>
        <p>Rendez-vous sur le panneau d'administration :</p>
        <p><a href="{admin_url}">{admin_url}</a></p>
        <p>— Direction Générale des Impôts</p>
        """,
    )


def notify_alert(title: str, message: str, level: str = "warning") -> None:
    """Pousse une alerte du tableau de bord au super_admin (ADMIN_EMAIL)."""
    dashboard_url = f"{APP_URL}/admin/analytics"
    badge = "🔴 Critique" if level == "critical" else "🟠 Avertissement"
    accent = "#b91c1c" if level == "critical" else "#b45309"
    _send(
        to=ADMIN_EMAIL,
        subject=f"[DGI RAG] Alerte — {title}",
        body_html=f"""
        <p>Bonjour,</p>
        <p>Une alerte a été déclenchée sur le tableau de bord analytique :</p>
        <p style="border-left:4px solid {accent};padding:8px 14px;background:#f9fafb;">
          <strong style="color:{accent};">{badge} — {title}</strong><br/>
          {message}
        </p>
        <p>Consulter le tableau de bord :</p>
        <p><a href="{dashboard_url}">{dashboard_url}</a></p>
        <p>— Système RAG DGI</p>
        """,
    )


def notify_user_disabled(name: str, email: str) -> None:
    """Informe l'agent que son compte a été désactivé."""
    _send(
        to=email,
        subject="[DGI RAG] Votre accès a été désactivé",
        body_html=f"""
        <p>Bonjour {name},</p>
        <p>Votre accès à l'assistant fiscal DGI a été <strong>désactivé</strong>.</p>
        <p>Contactez votre responsable pour plus d'informations.</p>
        <p>— Direction Générale des Impôts</p>
        """,
    )
