"""
audit.py — Tamper-evident hash-chained audit logger for JARVIS.
Every sensitive action, permission decision, credential access, and tool execution
is appended with a SHA-256 chain link (`prev_hash` -> `entry_hash`) in SQLite.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterator, Optional

DEFAULT_AUDIT_DB = Path(__file__).resolve().parent.parent / "jarvis_audit.db"


class AuditLogger:
    """Append-only, hash-chained SQLite audit log."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_AUDIT_DB
        self._lock = threading.Lock()
        self._init_db()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp   REAL NOT NULL,
                    actor       TEXT NOT NULL,
                    action      TEXT NOT NULL,
                    resource    TEXT NOT NULL DEFAULT '',
                    outcome     TEXT NOT NULL,
                    details     TEXT NOT NULL DEFAULT '{}',
                    prev_hash   TEXT NOT NULL,
                    entry_hash  TEXT NOT NULL
                )
                """
            )
            c.execute("CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_logs(timestamp DESC)")

    @staticmethod
    def _compute_hash(
        timestamp: float,
        actor: str,
        action: str,
        resource: str,
        outcome: str,
        details: str,
        prev_hash: str,
    ) -> str:
        canonical = json.dumps(
            [f"{timestamp:.6f}", actor, action, resource, outcome, details, prev_hash],
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def log(
        self,
        action: str,
        outcome: str = "allowed",
        actor: str = "system",
        resource: str = "",
        details: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        ts = time.time()
        details_json = json.dumps(details or {}, sort_keys=True, default=str)[:4000]
        with self._lock:
            with self._conn() as c:
                row = c.execute(
                    "SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1"
                ).fetchone()
                prev_hash = row["entry_hash"] if row else "0" * 64
                entry_hash = self._compute_hash(ts, actor, action, resource, outcome, details_json, prev_hash)
                cur = c.execute(
                    """
                    INSERT INTO audit_logs
                    (timestamp, actor, action, resource, outcome, details, prev_hash, entry_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ts, actor, action, resource, outcome, details_json, prev_hash, entry_hash),
                )
                return {
                    "id": cur.lastrowid,
                    "timestamp": ts,
                    "actor": actor,
                    "action": action,
                    "resource": resource,
                    "outcome": outcome,
                    "entry_hash": entry_hash,
                }

    def list_recent(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 1000)),),
            ).fetchall()
            return [dict(r) for r in rows]

    def verify_chain(self) -> dict[str, Any]:
        """Verify the integrity of the entire hash chain."""
        with self._conn() as c:
            rows = c.execute("SELECT * FROM audit_logs ORDER BY id ASC").fetchall()
        expected_prev = "0" * 64
        for r in rows:
            if r["prev_hash"] != expected_prev:
                return {"ok": False, "broken_at_id": r["id"], "reason": "prev_hash mismatch"}
            recomputed = self._compute_hash(
                r["timestamp"],
                r["actor"],
                r["action"],
                r["resource"],
                r["outcome"],
                r["details"],
                r["prev_hash"],
            )
            if recomputed != r["entry_hash"]:
                return {"ok": False, "broken_at_id": r["id"], "reason": "entry_hash mismatch"}
            expected_prev = r["entry_hash"]
        return {"ok": True, "verified_count": len(rows)}


audit_logger = AuditLogger()
