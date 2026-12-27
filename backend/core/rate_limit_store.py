"""Persistent store for security-critical rate limits (PROTOTYPE — NOT WIRED).

Status (M9 audit, 2026-08-16; re-verified 2026-09-07):

- ``RateLimitStore`` is currently **NOT wired** into the application: no
  production code imports or instantiates it (``main.py`` rate limiting is
  process-local by design, single uvicorn worker — see README, "Stato
  condiviso tra worker"). The M7 rate-limit contract (AD-7) is implemented
  and tested against the in-memory sliding-window middleware in ``main.py``.
- The reset limit (``AEON_RESET_RATE_LIMIT`` / ``AEON_RESET_RATE_WINDOW``)
  is wired to the destructive ``/reset`` endpoints via
  ``core.security.reset_rate_allowed`` (in-process sliding window).
- This module is kept as a **prototype / building block** for a possible
  future multi-worker hardening milestone (shared, restart-proof counters
  backed by SQLite with WAL). Any future wiring requires an explicit
  architectural decision on multi-worker semantics.

Implementation notes (for the future wiring):

- Backed by SQLite (stdlib) with WAL mode.
- ``check_and_record`` runs prune + count + insert in a single
  ``BEGIN IMMEDIATE`` transaction so concurrent workers cannot overshoot the
  counter; it fails OPEN on DB lock contention (the request is never 500'ed).
- The general per-minute request budget and the short GET response cache stay
  process-local on purpose (the reference deployment is a single uvicorn
  worker).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time

log = logging.getLogger("aeon.rate_limit")

_DEFAULT_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rate_limit.db"
)


class RateLimitStore:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or os.environ.get("AEON_RATE_LIMIT_DB") or _DEFAULT_DB
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS rate_limit_hits (
                        key TEXT NOT NULL,
                        hit_at REAL NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_rate_limit_hits_key ON rate_limit_hits(key)"
                )
                conn.commit()
            finally:
                conn.close()

    def prune_and_count(self, key: str, window: float, now: float | None = None) -> int:
        """Remove stale hits and return how many recent hits ``key`` has."""
        now = now if now is not None else time.time()
        cutoff = now - window
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("DELETE FROM rate_limit_hits WHERE hit_at < ?", (cutoff,))
                row = conn.execute(
                    "SELECT COUNT(*) FROM rate_limit_hits WHERE key = ? AND hit_at >= ?",
                    (key, cutoff),
                ).fetchone()
                conn.commit()
                return int(row[0] if row else 0)
            finally:
                conn.close()

    def record(self, key: str, now: float | None = None) -> None:
        now = now if now is not None else time.time()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO rate_limit_hits (key, hit_at) VALUES (?, ?)", (key, now)
                )
                conn.commit()
            finally:
                conn.close()

    def check_and_record(
        self,
        key: str,
        window: float,
        limit: int,
        now: float | None = None,
    ) -> bool:
        """Atomically prune, count and (if under the limit) record a hit.

        Runs in a single ``BEGIN IMMEDIATE`` transaction so concurrent
        workers cannot overshoot the counter (check-then-act race). Returns
        False when the caller is over the limit (no hit recorded); True
        otherwise. On DB lock contention it fails OPEN (returns True) so the
        request is never 500'ed.
        """
        now = now if now is not None else time.time()
        cutoff = now - window
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("DELETE FROM rate_limit_hits WHERE hit_at < ?", (cutoff,))
                row = conn.execute(
                    "SELECT COUNT(*) FROM rate_limit_hits WHERE key = ? AND hit_at >= ?",
                    (key, cutoff),
                ).fetchone()
                count = int(row[0] if row else 0)
                if count >= limit:
                    conn.rollback()
                    return False
                conn.execute(
                    "INSERT INTO rate_limit_hits (key, hit_at) VALUES (?, ?)",
                    (key, now),
                )
                conn.commit()
                return True
            except sqlite3.OperationalError:
                try:
                    conn.rollback()
                except sqlite3.OperationalError:
                    pass
                log.warning("RateLimitStore lock contention — failing open for %s", key)
                return True
            finally:
                conn.close()
