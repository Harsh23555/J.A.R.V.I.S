"""
voice_logs.py — Local SQLite Voice Command Logs for JARVIS.
Records recognized text (with sensitive payload redaction), intent,
selected tool, action, timestamp, execution status, error, and verification.
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any

LOG_DB = Path(__file__).parent / "jarvis_voice_logs.db"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(LOG_DB))
    conn.row_factory = sqlite3.Row
    return conn


def init_voice_logs_db() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_logs (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp           REAL NOT NULL,
                command_received    TEXT NOT NULL,
                recognized_text     TEXT NOT NULL,
                intent              TEXT NOT NULL,
                selected_tool       TEXT NOT NULL,
                action              TEXT NOT NULL,
                status              TEXT NOT NULL,
                error               TEXT DEFAULT '',
                verification_result TEXT DEFAULT ''
            )
            """
        )


init_voice_logs_db()


def sanitize_for_log(text: str) -> str:
    """Redact credentials, tokens, and private WhatsApp message bodies from logs."""
    redacted = re.sub(
        r"(?i)(password|passwd|secret|api[_\s]?key|token)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        text,
    )
    redacted = re.sub(
        r"(?i)(whatsapp.*?(?:saying|message|:)\s+)(.+)$",
        r"\1[PRIVATE_MESSAGE_REDACTED]",
        redacted,
    )
    return redacted[:400]


def log_voice_command(
    command_received: str,
    recognized_text: str,
    intent: str,
    selected_tool: str,
    action: str,
    status: str,
    error: str = "",
    verification_result: str = "",
) -> dict[str, Any]:
    ts = time.time()
    with _conn() as c:
        cur = c.execute(
            """
            INSERT INTO voice_logs
            (timestamp, command_received, recognized_text, intent, selected_tool, action, status, error, verification_result)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts,
                sanitize_for_log(command_received),
                sanitize_for_log(recognized_text),
                intent,
                selected_tool,
                action,
                status,
                error[:400],
                verification_result[:300],
            ),
        )
        return {"ok": True, "id": cur.lastrowid, "timestamp": ts}


def get_voice_logs(limit: int = 100) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM voice_logs ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def clear_voice_logs() -> dict[str, Any]:
    with _conn() as c:
        c.execute("DELETE FROM voice_logs")
    return {"ok": True}
