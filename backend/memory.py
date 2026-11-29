"""
SQLite + FTS5 conversation memory for JARVIS.
Stores all messages and supports full-text search over past conversations.
"""
import sqlite3
from pathlib import Path
from typing import List, Dict
from datetime import datetime

DB_PATH = Path(__file__).parent / "jarvis_memory.db"


def init_memory_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            role      TEXT    NOT NULL,
            content   TEXT    NOT NULL,
            timestamp TEXT    NOT NULL,
            session_id TEXT   DEFAULT 'default'
        )
    """)
    # FTS5 virtual table for semantic search
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS conversations_fts
        USING fts5(content, content='conversations', content_rowid='id')
    """)
    # Sync triggers
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS conversations_ai
        AFTER INSERT ON conversations BEGIN
            INSERT INTO conversations_fts(rowid, content) VALUES (new.id, new.content);
        END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS conversations_ad
        AFTER DELETE ON conversations BEGIN
            INSERT INTO conversations_fts(conversations_fts, rowid, content)
            VALUES ('delete', old.id, old.content);
        END
    """)
    conn.commit()
    conn.close()


init_memory_db()


def add_message(role: str, content: str, session_id: str = "default") -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO conversations (role, content, timestamp, session_id) VALUES (?, ?, ?, ?)",
        (role, content, datetime.now().isoformat(), session_id),
    )
    conn.commit()
    conn.close()


def get_recent_messages(limit: int = 20, session_id: str = "default") -> List[Dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT role, content FROM conversations WHERE session_id=? ORDER BY id DESC LIMIT ?",
        (session_id, limit),
    ).fetchall()
    conn.close()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]


def search_memory(query: str, limit: int = 5) -> List[Dict]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        """
        SELECT c.role, c.content, c.timestamp
        FROM conversations c
        JOIN conversations_fts fts ON c.id = fts.rowid
        WHERE conversations_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (query, limit),
    ).fetchall()
    conn.close()
    return [{"role": r[0], "content": r[1], "timestamp": r[2]} for r in rows]


def get_conversation_summary() -> Dict:
    conn = sqlite3.connect(DB_PATH)
    total = conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
    conn.close()
    return {"total_messages": total}
