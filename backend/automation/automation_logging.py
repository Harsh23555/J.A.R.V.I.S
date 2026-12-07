"""
automation_logging.py — Action and event logging for Windows Application Automation.
Maintains persistent SQLite logs and in-memory streams for auditing, UI activity feeds,
and error diagnosis.
"""
from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("jarvis.automation.logging")

LOGS_DB = Path(__file__).resolve().parent.parent / "jarvis_automation_logs.db"


def _init_db() -> None:
    try:
        with sqlite3.connect(str(LOGS_DB)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS automation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    action_type TEXT NOT NULL,
                    application_name TEXT DEFAULT '',
                    target TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    status TEXT NOT NULL,
                    duration_ms INTEGER DEFAULT 0,
                    error TEXT DEFAULT ''
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auto_logs_ts ON automation_logs(timestamp DESC)"
            )
    except Exception as exc:
        logger.warning("Failed to initialize automation_logs db: %s", exc)


_init_db()

_LAST_ACTION: dict[str, Any] = {
    "action_type": "idle",
    "application_name": "",
    "status": "ready",
    "timestamp": time.time(),
    "details": "System ready",
}


def log_action(
    action_type: str,
    application_name: str = "",
    target: str = "",
    details: str = "",
    status: str = "success",
    duration_ms: int = 0,
    error: str = "",
) -> dict[str, Any]:
    """Log an automation action into SQLite and update in-memory last action."""
    global _LAST_ACTION
    ts = time.time()
    entry = {
        "timestamp": ts,
        "action_type": action_type,
        "application_name": application_name,
        "target": target,
        "details": details,
        "status": status,
        "duration_ms": duration_ms,
        "error": error,
    }
    _LAST_ACTION = entry.copy()

    try:
        with sqlite3.connect(str(LOGS_DB)) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO automation_logs
                (timestamp, action_type, application_name, target, details, status, duration_ms, error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    action_type,
                    application_name,
                    target,
                    str(details)[:2000],
                    status,
                    duration_ms,
                    str(error)[:1000],
                ),
            )
            entry["id"] = cursor.lastrowid
    except Exception as exc:
        logger.debug("Failed to record automation log to DB: %s", exc)
        entry["id"] = 0

    return entry


def get_last_action() -> dict[str, Any]:
    """Return the most recently executed automation action."""
    return _LAST_ACTION.copy()


def get_recent_logs(
    limit: int = 50,
    action_type: Optional[str] = None,
    status: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Fetch recent automation logs with optional filters."""
    query = "SELECT id, timestamp, action_type, application_name, target, details, status, duration_ms, error FROM automation_logs"
    params: list[Any] = []
    conditions: list[str] = []

    if action_type:
        conditions.append("action_type = ?")
        params.append(action_type)
    if status:
        conditions.append("status = ?")
        params.append(status)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(max(1, min(500, limit)))

    logs: list[dict[str, Any]] = []
    try:
        with sqlite3.connect(str(LOGS_DB)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()
            for r in rows:
                logs.append(dict(r))
    except Exception as exc:
        logger.warning("Error fetching automation logs: %s", exc)

    return logs


def clear_logs() -> bool:
    """Clear all automation logs."""
    try:
        with sqlite3.connect(str(LOGS_DB)) as conn:
            conn.execute("DELETE FROM automation_logs")
        return True
    except Exception as exc:
        logger.warning("Failed to clear automation logs: %s", exc)
        return False
