"""Credentials for RightSize Cloud: passwords, Console sessions, Access tokens and encrypted Upstream keys."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta

from cryptography.fernet import Fernet, InvalidToken

from rightsize.cloud.db import Database, iso, now

TOKEN_PREFIX = "rs_"
SESSION_COOKIE = "rs_session"
SESSION_DAYS = 14
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    """scrypt with a random salt, stored as ``scrypt$<salt hex>$<hash hex>``."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, expected = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), expected)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def new_access_token() -> str:
    """``rs_`` followed by 32 url-safe random characters."""
    return TOKEN_PREFIX + secrets.token_urlsafe(24)


class KeyBox:
    """Encrypts Upstream keys with Fernet, using a key derived from RIGHTSIZE_SECRET_KEY."""

    def __init__(self, secret: str):
        self.fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
        self.secret = secret

    def encrypt(self, plain: str) -> str:
        return self.fernet.encrypt(plain.encode()).decode()

    def decrypt(self, token: str) -> str | None:
        try:
            return self.fernet.decrypt(token.encode()).decode()
        except (InvalidToken, ValueError):
            return None

    def ip_hash(self, ip: str) -> str:
        """Keyed hash of a client IP: the raw address is never stored."""
        return hmac.new(self.secret.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def create_session(db: Database, user_id: int) -> str:
    """Start a Console session; returns the cookie value (only its hash is stored)."""
    cookie = secrets.token_urlsafe(32)
    db.run(
        "INSERT INTO sessions (id, user_id, expires_at) VALUES (?, ?, ?)",
        (sha256(cookie), user_id, iso(now() + timedelta(days=SESSION_DAYS))),
    )
    return cookie


def session_user(db: Database, cookie: str | None) -> int | None:
    if not cookie:
        return None
    row = db.one("SELECT user_id FROM sessions WHERE id = ? AND expires_at > ?", (sha256(cookie), iso()))
    return int(row["user_id"]) if row else None


def end_session(db: Database, cookie: str | None) -> None:
    if cookie:
        db.run("DELETE FROM sessions WHERE id = ?", (sha256(cookie),))
