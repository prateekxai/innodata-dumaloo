"""User accounts for the web app: sign up, sign in, sessions. One SQLite file, standard library only.

Passwords are never stored: each one is hashed with scrypt and its own random salt. Session tokens are
random; the database keeps only their SHA-256, so a copied database can't be used to sign in.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$")
MIN_PASSWORD = 6
SESSION_DAYS = 30
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


class AccountError(Exception):
    """A message to show on the sign-up or sign-in page."""


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def _check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, _ = stored.split("$")
    except ValueError:
        return False
    return scheme == "scrypt" and hmac.compare_digest(_hash_password(password, bytes.fromhex(salt)), stored)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    created REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires REAL NOT NULL
                );
                """
            )
        # A wrong guess costs the same time whether or not the username exists.
        self._dummy_hash = _hash_password(secrets.token_hex(8))

    @staticmethod
    def _user(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return {"id": row["id"], "username": row["username"]} if row else None

    def sign_up(self, username: str, password: str) -> dict[str, Any]:
        username = username.strip()
        if not USERNAME.match(username):
            raise AccountError("Usernames are 3 to 32 letters, digits, '.', '_' or '-', starting with a letter or digit.")
        if len(password) < MIN_PASSWORD:
            raise AccountError(f"Use a password of at least {MIN_PASSWORD} characters.")
        if len(password) > 200:
            raise AccountError("That password is too long.")
        hashed = _hash_password(password)
        with self.lock:
            try:
                cur = self.db.execute(
                    "INSERT INTO users (username, password_hash, created) VALUES (?, ?, ?)", (username, hashed, time.time())
                )
            except sqlite3.IntegrityError:
                raise AccountError("That username is taken. If it's yours, sign in instead.") from None
            return {"id": cur.lastrowid, "username": username}

    def sign_in(self, username: str, password: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.db.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
        if row is None:
            _check_password(password, self._dummy_hash)
            return None
        return self._user(row) if _check_password(password, row["password_hash"]) else None

    def exists(self, username: str) -> bool:
        with self.lock:
            return self.db.execute("SELECT 1 FROM users WHERE username = ?", (username.strip(),)).fetchone() is not None

    def new_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self.lock:
            self.db.execute("DELETE FROM sessions WHERE expires < ?", (now,))
            self.db.execute(
                "INSERT INTO sessions (token_hash, user_id, expires) VALUES (?, ?, ?)",
                (_token_hash(token), user_id, now + SESSION_DAYS * 86400),
            )
        return token

    def user_for(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        with self.lock:
            row = self.db.execute(
                "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id WHERE token_hash = ? AND expires > ?",
                (_token_hash(token), time.time()),
            ).fetchone()
        return self._user(row)

    def end_session(self, token: str | None) -> None:
        if token:
            with self.lock:
                self.db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
