"""
Authentification JWT — cookie httpOnly `admin_token`
"""
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Cookie, HTTPException, status
from jose import JWTError, jwt
from passlib.context import CryptContext

from storage.users import get_user_by_id

SECRET_KEY  = os.getenv("JWT_SECRET", "CHANGE_ME_IN_PRODUCTION_MINIMUM_32_CHARS")
ALGORITHM   = "HS256"
TOKEN_TTL_H = int(os.getenv("JWT_TTL_HOURS", "8"))

ALLOWED_DOMAINS = {
    "finances.gov.tn",
    "impots.gov.tn",
    "douane.gov.tn",
    "giz.de",
}

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    return pwd_ctx.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_ctx.verify(plain, hashed)


def create_token(user_id: int, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_H)
    return jwt.encode(
        {"sub": str(user_id), "role": role, "exp": expire},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def is_domain_allowed(email: str) -> bool:
    domain = email.split("@")[-1].lower()
    return domain in ALLOWED_DOMAINS


def generate_verification_token() -> str:
    return secrets.token_urlsafe(32)


def _resolve_user(admin_token: Optional[str]) -> dict:
    if not admin_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Non authentifié")
    try:
        payload = jwt.decode(admin_token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalide ou expiré")
    user = get_user_by_id(int(payload["sub"]))
    if not user or user["status"] != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Compte inactif ou introuvable")
    return user


def require_authenticated(admin_token: Optional[str] = Cookie(default=None)) -> dict:
    """Any active account, regardless of role — chat access, /auth/me."""
    return _resolve_user(admin_token)


def require_admin(admin_token: Optional[str] = Cookie(default=None)) -> dict:
    """Active account with admin panel access — role admin or super_admin."""
    user = _resolve_user(admin_token)
    if user["role"] not in ("admin", "super_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux administrateurs",
        )
    return user


def require_super_admin(admin_token: Optional[str] = Cookie(default=None)) -> dict:
    user = _resolve_user(admin_token)
    if user["role"] != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé au super administrateur",
        )
    return user
