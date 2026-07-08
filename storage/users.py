"""
Gestion de la table users — PostgreSQL
États : pending → active → disabled
Rôles : admin | super_admin
"""
import psycopg2
from typing import Optional
from loguru import logger

from config.settings import POSTGRES_URL


def init_users_table():
    """Crée la table users si elle n'existe pas."""
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            SERIAL PRIMARY KEY,
            email         TEXT NOT NULL UNIQUE,
            name          TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role          TEXT NOT NULL DEFAULT 'admin',
            status        TEXT NOT NULL DEFAULT 'pending',
            created_at    TIMESTAMPTZ DEFAULT NOW(),
            approved_at   TIMESTAMPTZ,
            approved_by   TEXT
        )
    """)
    conn.commit()
    cur.close()
    conn.close()
    logger.info("Table users prête")


def create_user(
    email: str,
    name: str,
    password_hash: str,
    role: str = "admin",
    status: str = "pending",
) -> dict:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO users (email, name, password_hash, role, status)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id, email, name, role, status, created_at
        """,
        (email.lower().strip(), name, password_hash, role, status),
    )
    row = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return {"id": row[0], "email": row[1], "name": row[2], "role": row[3], "status": row[4], "created_at": row[5]}


def get_user_by_email(email: str) -> Optional[dict]:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, email, name, password_hash, role, status, created_at, approved_at, approved_by
        FROM users WHERE email = %s
        """,
        (email.lower().strip(),),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    return {
        "id": row[0], "email": row[1], "name": row[2], "password_hash": row[3],
        "role": row[4], "status": row[5], "created_at": row[6],
        "approved_at": row[7], "approved_by": row[8],
    }


def get_user_by_id(user_id: int) -> Optional[dict]:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, email, name, password_hash, role, status, created_at, approved_at, approved_by
        FROM users WHERE id = %s
        """,
        (user_id,),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    return {
        "id": row[0], "email": row[1], "name": row[2], "password_hash": row[3],
        "role": row[4], "status": row[5], "created_at": row[6],
        "approved_at": row[7], "approved_by": row[8],
    }


def list_users() -> list[dict]:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, email, name, role, status, created_at, approved_at, approved_by
        FROM users ORDER BY created_at DESC
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [
        {
            "id": r[0], "email": r[1], "name": r[2], "role": r[3],
            "status": r[4], "created_at": r[5], "approved_at": r[6], "approved_by": r[7],
        }
        for r in rows
    ]


def update_user_status(user_id: int, status: str, approved_by: Optional[str] = None) -> bool:
    conn = psycopg2.connect(POSTGRES_URL)
    cur = conn.cursor()
    if status == "active" and approved_by:
        cur.execute(
            "UPDATE users SET status = %s, approved_at = NOW(), approved_by = %s WHERE id = %s",
            (status, approved_by, user_id),
        )
    else:
        cur.execute("UPDATE users SET status = %s WHERE id = %s", (status, user_id))
    affected = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    return affected > 0
