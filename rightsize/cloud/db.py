"""RightSize Cloud storage: one SQLite file (stdlib sqlite3), shared by the Proxy and the Console API.

Only routing Decisions are stored, never prompt or response text, session-affinity hashes, raw IPs or request headers.
Decision records are purged after ``RETENTION_DAYS``.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

RETENTION_DAYS = 35

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    owner_user_id INTEGER NOT NULL REFERENCES users(id),
    upstream_url TEXT,
    upstream_key_enc TEXT,
    house_spent_usd REAL NOT NULL DEFAULT 0,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    org_id INTEGER NOT NULL REFERENCES organizations(id),
    name TEXT NOT NULL,
    floor_mode TEXT NOT NULL DEFAULT 'difficulty',
    floor_value REAL,
    objective TEXT NOT NULL DEFAULT 'balanced',
    metric TEXT NOT NULL DEFAULT 'carbon',
    max_ttft_s REAL NOT NULL DEFAULT 30,
    monthly_budget_usd REAL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS access_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    name TEXT NOT NULL,
    prefix TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    token_id INTEGER,
    created_at TEXT NOT NULL,
    task TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    length TEXT NOT NULL,
    model TEXT NOT NULL,
    replaced_model TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    cost_usd REAL,
    footprint REAL NOT NULL,
    replaced_footprint REAL NOT NULL,
    metric TEXT NOT NULL,
    fallbacks INTEGER NOT NULL DEFAULT 0,
    outcome TEXT NOT NULL,
    via_house_key INTEGER NOT NULL DEFAULT 0,
    grade TEXT
);
CREATE INDEX IF NOT EXISTS decisions_project ON decisions(project_id, id);
CREATE INDEX IF NOT EXISTS decisions_created ON decisions(created_at);
CREATE TABLE IF NOT EXISTS signups (
    ip_hash TEXT NOT NULL,
    day TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (ip_hash, day)
);
CREATE TABLE IF NOT EXISTS house_ledger (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    spent_usd REAL NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO house_ledger (id, spent_usd) VALUES (1, 0);
"""


def now() -> datetime:
    return datetime.now(UTC)


def iso(moment: datetime | None = None) -> str:
    """ISO 8601 UTC timestamp with seconds precision, e.g. 2026-12-06T10:00:00Z."""
    return (moment or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def month_start(moment: datetime | None = None) -> str:
    moment = moment or now()
    return iso(moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0))


class Database:
    """A thread-safe wrapper around one SQLite connection (the app runs a single process)."""

    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)

    def all(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
        with self.lock:
            return self.conn.execute(sql, params).fetchone()

    def run(self, sql: str, params: tuple | dict = ()) -> int:
        """Execute a write; returns the last inserted row id."""
        with self.lock:
            return self.conn.execute(sql, params).lastrowid or 0

    def many(self, sql: str, rows: list[tuple]) -> None:
        with self.lock:
            self.conn.execute("BEGIN")
            try:
                self.conn.executemany(sql, rows)
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------------------------------------- domain helpers
    def project(self, project_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM projects WHERE id = ?", (project_id,))

    def org(self, org_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM organizations WHERE id = ?", (org_id,))

    def month_spent(self, project_id: int) -> float:
        row = self.one(
            "SELECT COALESCE(SUM(cost_usd), 0) AS spent FROM decisions WHERE project_id = ? AND created_at >= ?",
            (project_id, month_start()),
        )
        return float(row["spent"]) if row else 0.0

    def house_pool_spent(self) -> float:
        row = self.one("SELECT spent_usd FROM house_ledger WHERE id = 1")
        return float(row["spent_usd"]) if row else 0.0

    def add_house_spend(self, org_id: int, cost: float) -> None:
        with self.lock:
            self.conn.execute("BEGIN")
            self.conn.execute(
                "UPDATE organizations SET house_spent_usd = house_spent_usd + ? WHERE id = ?", (cost, org_id)
            )
            self.conn.execute("UPDATE house_ledger SET spent_usd = spent_usd + ? WHERE id = 1", (cost,))
            self.conn.execute("COMMIT")

    def purge(self, days: int = RETENTION_DAYS) -> int:
        """Delete Decisions older than ``days`` and expired sessions and signup counters; returns decisions deleted."""
        cutoff = iso(now() - timedelta(days=days))
        with self.lock:
            deleted = self.conn.execute("DELETE FROM decisions WHERE created_at < ?", (cutoff,)).rowcount
            self.conn.execute("DELETE FROM sessions WHERE expires_at < ?", (iso(),))
            self.conn.execute("DELETE FROM signups WHERE day < ?", (iso(now() - timedelta(days=2))[:10],))
        return deleted
