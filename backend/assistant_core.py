"""
assistant_core.py — Offline-First Windows Personal Assistant Core.
Handles tasks/to-dos, daily planning, notes, reminders, local calendar &
meeting scheduling, plus AI-powered email drafting, document/report generation,
translation, summarization, research, and decision support.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from local_ai import local_ai
from personal_memory import search_memories

DB_PATH = Path(__file__).parent / "jarvis_assistant.db"
OUTPUTS_DIR = Path.home() / "Desktop" / "JARVIS_Outputs"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_assistant_db() -> None:
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                notes       TEXT DEFAULT '',
                priority    TEXT DEFAULT 'medium',
                due_date    TEXT DEFAULT '',
                status      TEXT DEFAULT 'pending',
                category    TEXT DEFAULT 'general',
                created_at  REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                body        TEXT NOT NULL,
                tags        TEXT DEFAULT '',
                created_at  REAL NOT NULL,
                updated_at  REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reminders (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                remind_at   TEXT NOT NULL,
                triggered   INTEGER DEFAULT 0,
                created_at  REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS calendar_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                start_time  TEXT NOT NULL,
                end_time    TEXT DEFAULT '',
                location    TEXT DEFAULT '',
                attendees   TEXT DEFAULT '',
                description TEXT DEFAULT '',
                created_at  REAL NOT NULL
            );
            """
        )


init_assistant_db()


# ── Tasks / To-Do ─────────────────────────────────────────────────────────────

def create_task(title: str, priority: str = "medium", due_date: str = "", category: str = "general", notes: str = "") -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO tasks (title, notes, priority, due_date, status, category, created_at) VALUES (?, ?, ?, ?, 'pending', ?, ?)",
            (title, notes, priority, due_date, category, time.time()),
        )
        return {"ok": True, "id": cur.lastrowid, "title": title}


def list_tasks(status: Optional[str] = None) -> list[dict[str, Any]]:
    with _conn() as c:
        if status:
            rows = c.execute("SELECT * FROM tasks WHERE status = ? ORDER BY id DESC", (status,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM tasks ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, id DESC").fetchall()
        return [dict(r) for r in rows]


def update_task_status(task_id: int, status: str) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        return {"ok": cur.rowcount > 0, "id": task_id, "status": status}


def delete_task(task_id: int) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return {"ok": cur.rowcount > 0}


# ── Notes ─────────────────────────────────────────────────────────────────────

def save_note(title: str, body: str, tags: str = "") -> dict[str, Any]:
    now = time.time()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO notes (title, body, tags, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (title, body, tags, now, now),
        )
        return {"ok": True, "id": cur.lastrowid, "title": title}


def list_notes(limit: int = 50) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM notes ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def delete_note(note_id: int) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        return {"ok": cur.rowcount > 0}


# ── Reminders ─────────────────────────────────────────────────────────────────

def create_reminder(title: str, remind_at: str) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO reminders (title, remind_at, triggered, created_at) VALUES (?, ?, 0, ?)",
            (title, remind_at, time.time()),
        )
        return {"ok": True, "id": cur.lastrowid, "title": title, "remind_at": remind_at}


def list_reminders() -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM reminders ORDER BY remind_at ASC").fetchall()
        return [dict(r) for r in rows]


def check_due_reminders() -> list[dict[str, Any]]:
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
    due: list[dict[str, Any]] = []
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM reminders WHERE triggered = 0 AND remind_at <= ?",
            (now_iso,),
        ).fetchall()
        for r in rows:
            due.append(dict(r))
            c.execute("UPDATE reminders SET triggered = 1 WHERE id = ?", (r["id"],))
    return due


# ── Local Calendar & Meeting Scheduling ───────────────────────────────────────

def create_calendar_event(
    title: str,
    start_time: str,
    end_time: str = "",
    location: str = "",
    attendees: str = "",
    description: str = "",
) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO calendar_events (title, start_time, end_time, location, attendees, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (title, start_time, end_time, location, attendees, description, time.time()),
        )
        return {"ok": True, "id": cur.lastrowid, "title": title, "start_time": start_time}


def list_calendar_events() -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM calendar_events ORDER BY start_time ASC").fetchall()
        return [dict(r) for r in rows]


def delete_calendar_event(event_id: int) -> dict[str, Any]:
    with _conn() as c:
        cur = c.execute("DELETE FROM calendar_events WHERE id = ?", (event_id,))
        return {"ok": cur.rowcount > 0}


# ── AI Productivity Helpers (Offline Local LLM) ───────────────────────────────

async def generate_daily_plan() -> dict[str, Any]:
    tasks = list_tasks("pending")
    events = list_calendar_events()
    reminders = list_reminders()
    prompt = (
        f"Create a clear, time-blocked daily plan for today ({datetime.now().strftime('%Y-%m-%d')}).\n"
        f"Pending tasks: {tasks}\nCalendar events: {events}\nReminders: {reminders}"
    )
    res = await local_ai.chat([
        {"role": "system", "content": "You are JARVIS Daily Planner. Produce an actionable schedule."},
        {"role": "user", "content": prompt},
    ])
    return {"ok": res["ok"], "plan": res.get("content", ""), "tasks": tasks, "events": events}


async def draft_email(recipient: str, subject: str, context: str, tone: str = "professional") -> dict[str, Any]:
    res = await local_ai.chat([
        {"role": "system", "content": f"Draft a concise, {tone} email. Include Subject and Body."},
        {"role": "user", "content": f"To: {recipient}\nSubject: {subject}\nContext: {context}"},
    ])
    return {"ok": res["ok"], "draft": res.get("content", "")}


async def generate_document(title: str, instructions: str, fmt: str = "markdown") -> dict[str, Any]:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    res = await local_ai.chat([
        {"role": "system", "content": f"Generate a structured {fmt} document/report."},
        {"role": "user", "content": f"Title: {title}\nInstructions: {instructions}"},
    ])
    content = res.get("content", "")
    safe_name = "".join(c if c.isalnum() or c in " -_" else "_" for c in title).strip() or "document"
    ext = "md" if fmt == "markdown" else "txt"
    out_path = OUTPUTS_DIR / f"{safe_name}.{ext}"
    if content:
        out_path.write_text(content, encoding="utf-8")
    return {"ok": res["ok"], "content": content, "path": str(out_path) if content else ""}


async def translate_text(text: str, target_language: str) -> dict[str, Any]:
    res = await local_ai.chat([
        {"role": "system", "content": f"Translate the user's text accurately into {target_language}. Output only the translation."},
        {"role": "user", "content": text},
    ])
    return {"ok": res["ok"], "translation": res.get("content", ""), "target_language": target_language}


async def summarize_text(text: str, style: str = "bullet") -> dict[str, Any]:
    res = await local_ai.chat([
        {"role": "system", "content": f"Summarize the following text clearly in {style} format."},
        {"role": "user", "content": text},
    ])
    return {"ok": res["ok"], "summary": res.get("content", "")}


async def local_research_and_decide(topic: str, mode: str = "research") -> dict[str, Any]:
    kb_hits = search_memories(topic, limit=8)
    sys_msg = (
        "Provide structured decision support with pros, cons, risks, and a recommendation."
        if mode == "decision"
        else "Provide thorough offline research synthesis using local knowledge and reasoning."
    )
    res = await local_ai.chat([
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": f"Topic: {topic}\nLocal Memory Context: {kb_hits}"},
    ])
    return {"ok": res["ok"], "result": res.get("content", ""), "memory_hits": kb_hits}
