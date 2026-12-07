"""
personal_memory.py — User-controlled Local Personal Memory & Knowledge Base.
Supports short-term, long-term, conversation, project, task, preference,
and knowledge-base scopes with SQLite + FTS5 search, CRUD, backup/restore,
and per-scope permissions.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).parent / "jarvis_memory.db"
MEMORY_SCOPES = (
    "short_term",
    "long_term",
    "conversation",
    "project",
    "task",
    "preference",
    "knowledge_base",
)


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_personal_memory_db() -> None:
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                scope       TEXT NOT NULL DEFAULT 'long_term',
                title       TEXT NOT NULL DEFAULT '',
                content     TEXT NOT NULL,
                tags        TEXT NOT NULL DEFAULT '[]',
                importance  INTEGER NOT NULL DEFAULT 1,
                pinned      INTEGER NOT NULL DEFAULT 0,
                created_at  REAL NOT NULL,
                updated_at  REAL NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                title, content, tags,
                content='memories',
                content_rowid='id'
            );

            CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                INSERT INTO memories_fts(rowid, title, content, tags)
                VALUES (new.id, new.title, new.content, new.tags);
            END;

            CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
                VALUES ('delete', old.id, old.title, old.content, old.tags);
            END;

            CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
                VALUES ('delete', old.id, old.title, old.content, old.tags);
                INSERT INTO memories_fts(rowid, title, content, tags)
                VALUES (new.id, new.title, new.content, new.tags);
            END;

            CREATE TABLE IF NOT EXISTS memory_permissions (
                scope       TEXT PRIMARY KEY,
                can_read    INTEGER NOT NULL DEFAULT 1,
                can_write   INTEGER NOT NULL DEFAULT 1,
                auto_save   INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        for s in MEMORY_SCOPES:
            c.execute(
                "INSERT OR IGNORE INTO memory_permissions(scope, can_read, can_write, auto_save) VALUES (?, 1, 1, 1)",
                (s,),
            )


init_personal_memory_db()


def get_permissions() -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM memory_permissions ORDER BY scope").fetchall()
        return [
            {
                "scope": r["scope"],
                "can_read": bool(r["can_read"]),
                "can_write": bool(r["can_write"]),
                "auto_save": bool(r["auto_save"]),
            }
            for r in rows
        ]


def set_permission(scope: str, can_read: Optional[bool] = None, can_write: Optional[bool] = None, auto_save: Optional[bool] = None) -> dict[str, Any]:
    if scope not in MEMORY_SCOPES:
        return {"ok": False, "error": f"Invalid scope: {scope}"}
    with _conn() as c:
        row = c.execute("SELECT * FROM memory_permissions WHERE scope = ?", (scope,)).fetchone()
        r = int(row["can_read"] if can_read is None else can_read)
        w = int(row["can_write"] if can_write is None else can_write)
        a = int(row["auto_save"] if auto_save is None else auto_save)
        c.execute(
            "UPDATE memory_permissions SET can_read = ?, can_write = ?, auto_save = ? WHERE scope = ?",
            (r, w, a, scope),
        )
    return {"ok": True, "scope": scope, "can_read": bool(r), "can_write": bool(w), "auto_save": bool(a)}


def add_memory_item(
    content: str,
    scope: str = "long_term",
    title: str = "",
    tags: Optional[list[str]] = None,
    importance: int = 1,
    pinned: bool = False,
) -> dict[str, Any]:
    if scope not in MEMORY_SCOPES:
        scope = "long_term"
    with _conn() as c:
        perm = c.execute("SELECT can_write FROM memory_permissions WHERE scope = ?", (scope,)).fetchone()
        if perm and not perm["can_write"]:
            return {"ok": False, "error": f"Write permission disabled for scope '{scope}'."}
        now = time.time()
        cur = c.execute(
            "INSERT INTO memories (scope, title, content, tags, importance, pinned, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (scope, title, content, json.dumps(tags or []), importance, int(pinned), now, now),
        )
        return {"ok": True, "id": cur.lastrowid, "scope": scope}


def list_memories(scope: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
    with _conn() as c:
        if scope:
            rows = c.execute(
                "SELECT * FROM memories WHERE scope = ? ORDER BY pinned DESC, updated_at DESC LIMIT ?",
                (scope, limit),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM memories ORDER BY pinned DESC, updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [_row_to_dict(r) for r in rows]


def search_memories(query: str, scope: Optional[str] = None, limit: int = 20) -> list[dict[str, Any]]:
    if not query.strip():
        return list_memories(scope=scope, limit=limit)
    with _conn() as c:
        try:
            if scope:
                rows = c.execute(
                    """
                    SELECT m.* FROM memories m
                    JOIN memories_fts f ON m.id = f.rowid
                    WHERE memories_fts MATCH ? AND m.scope = ?
                    ORDER BY rank LIMIT ?
                    """,
                    (query, scope, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    """
                    SELECT m.* FROM memories m
                    JOIN memories_fts f ON m.id = f.rowid
                    WHERE memories_fts MATCH ?
                    ORDER BY rank LIMIT ?
                    """,
                    (query, limit),
                ).fetchall()
        except sqlite3.OperationalError:
            like = f"%{query}%"
            rows = c.execute(
                "SELECT * FROM memories WHERE (title LIKE ? OR content LIKE ?) ORDER BY updated_at DESC LIMIT ?",
                (like, like, limit),
            ).fetchall()
        return [_row_to_dict(r) for r in rows]


def update_memory_item(memory_id: int, title: Optional[str] = None, content: Optional[str] = None, pinned: Optional[bool] = None) -> dict[str, Any]:
    with _conn() as c:
        row = c.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        if not row:
            return {"ok": False, "error": "Memory not found"}
        new_title = row["title"] if title is None else title
        new_content = row["content"] if content is None else content
        new_pinned = row["pinned"] if pinned is None else int(pinned)
        c.execute(
            "UPDATE memories SET title = ?, content = ?, pinned = ?, updated_at = ? WHERE id = ?",
            (new_title, new_content, new_pinned, time.time(), memory_id),
        )
    return {"ok": True, "id": memory_id}


def delete_memory_item(memory_id: int) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        return {"ok": cur.rowcount > 0, "id": memory_id}


def clear_memories(scope: Optional[str] = None) -> dict[str, Any]:
    with _conn() as c:
        if scope:
            c.execute("DELETE FROM memories WHERE scope = ?", (scope,))
        else:
            c.execute("DELETE FROM memories")
        c.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")
    return {"ok": True, "cleared": True, "scope": scope or "all"}


def export_memory_backup() -> dict[str, Any]:
    return {
        "exported_at": time.time(),
        "permissions": get_permissions(),
        "memories": list_memories(limit=5000),
    }


def restore_memory_backup(payload: dict[str, Any], merge: bool = True) -> dict[str, Any]:
    items = payload.get("memories", [])
    restored = 0
    with _conn() as c:
        if not merge:
            c.execute("DELETE FROM memories")
        for item in items:
            now = time.time()
            c.execute(
                "INSERT INTO memories (scope, title, content, tags, importance, pinned, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item.get("scope", "long_term"),
                    item.get("title", ""),
                    item.get("content", ""),
                    json.dumps(item.get("tags", [])),
                    int(item.get("importance", 1)),
                    int(item.get("pinned", False)),
                    float(item.get("created_at", now)),
                    float(item.get("updated_at", now)),
                ),
            )
            restored += 1
    return {"ok": True, "restored": restored}


def _row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
    tags: list[str] = []
    try:
        tags = json.loads(r["tags"])
    except Exception:
        pass
    return {
        "id": r["id"],
        "scope": r["scope"],
        "title": r["title"],
        "content": r["content"],
        "tags": tags,
        "importance": r["importance"],
        "pinned": bool(r["pinned"]),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }
