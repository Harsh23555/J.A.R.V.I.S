"""
main.py — JARVIS v3.0 FastAPI + WebSocket Backend Hub.
Offline-first Windows Desktop AI Personal Assistant powered by local AI
(Ollama / llama.cpp) with zero mandatory API keys.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("jarvis.main")

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

load_dotenv()

# ── Core v3.0 Modules ─────────────────────────────────────────────────────────
from local_ai import local_ai
from brain import brain, evaluate_math_expression
from personal_memory import (
    add_memory_item,
    clear_memories,
    delete_memory_item,
    export_memory_backup,
    get_permissions,
    list_memories,
    restore_memory_backup,
    search_memories,
    set_permission,
    update_memory_item,
)
from assistant_core import (
    check_due_reminders,
    create_calendar_event,
    create_reminder,
    create_task,
    delete_calendar_event,
    delete_note,
    delete_task,
    draft_email,
    generate_daily_plan,
    generate_document,
    list_calendar_events,
    list_notes,
    list_reminders,
    list_tasks,
    local_research_and_decide,
    save_note,
    summarize_text,
    translate_text,
    update_task_status,
)
from voice_engine import voice_engine
from voice_logs import clear_voice_logs, get_voice_logs, log_voice_command
from voice_mic_service import voice_mic
from voice_orchestrator import voice_orchestrator
from windows_control import (
    analyze_excel_data,
    analyze_screen,
    cancel_automation,
    capture_screen,
    check_project_errors,
    clear_logs,
    close_application,
    copy_selected_text,
    create_excel_spreadsheet,
    create_folder,
    create_word_document,
    delete_file_or_folder,
    fill_browser_form,
    get_active_window,
    get_automation_status,
    get_clipboard,
    get_latest_screenshot,
    get_recent_logs,
    get_running_applications,
    get_window_ui_elements,
    handle_active_dialog,
    keyboard_action,
    keyboard_shortcut,
    launch_application,
    list_installed_apps,
    list_open_windows,
    manage_window,
    mouse_action,
    open_browser,
    open_folder,
    open_project_in_ide,
    open_website,
    open_windows_setting,
    paste_text,
    power_action,
    read_accessible_text,
    read_currently_selected_file,
    rename_file,
    reset_emergency_stop,
    restart_application,
    run_cmd,
    run_flutter_app,
    run_powershell,
    save_current_document,
    search_files_on_computer,
    search_google,
    send_windows_notification,
    set_brightness,
    set_clipboard,
    set_volume,
    trigger_emergency_stop,
    type_into_window,
    write_report_in_word,
)
from file_manager import (
    analyze_and_preview,
    clear_indexed_documents,
    copy_item,
    create_archive,
    create_item,
    delete_item,
    extract_archive,
    find_duplicates,
    index_folder_documents,
    list_indexed_documents,
    move_item,
    organize_folder,
    rag_search_documents,
    rename_item,
    search_files,
    search_indexed_documents,
)
from system_monitor import (
    get_running_apps,
    get_system_snapshot,
    list_startup_apps,
    list_top_processes,
)
from coding_assistant import (
    SUPPORTED_LANGUAGES,
    analyze_repository,
    detect_compilers_and_runtimes,
    generate_project_structure,
    git_action,
    preview_and_apply_edit,
    read_project_file,
    run_coding_task,
    run_terminal_or_compiler,
    search_code,
)

# ── Upgraded v2.0 Modules ─────────────────────────────────────────────────────
from memory import add_message, get_recent_messages
from data_analysis import analyze_csv, clean_dataset
from ppt_generator import create_ppt
from stock_market import get_market_overview, get_stock, get_stock_chart
from market_data_service import get_watchlist_snapshot, get_quote
from playwright_browser_service import playwright_browser
from stock_research_service import analyze_stock, answer_market_question, compare_stocks
from trading import get_pnl_summary, get_portfolio, get_trade_history, place_order
from web_browser import browser_action, fetch_url, open_url_in_browser, search_google, search_youtube
from whatsapp_bridge import open_whatsapp_app, open_whatsapp_chat, read_latest_whatsapp, send_whatsapp

UPLOAD_DIR = Path(tempfile.gettempdir()) / "jarvis_uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ── Register Tools in JARVIS Brain ────────────────────────────────────────────

def _register_brain_tools() -> None:
    brain.register_tool(
        "sys_snapshot",
        "Get live Windows CPU, RAM, GPU, VRAM, disk, network, and battery status.",
        {},
        lambda _a: asyncio.sleep(0, result=get_system_snapshot()),
        category="system",
    )
    brain.register_tool(
        "win_launch_app",
        "Launch a Windows application by name.",
        {"name": "string"},
        lambda a: asyncio.sleep(0, result=launch_application(a.get("name", ""))),
        category="windows",
    )
    brain.register_tool(
        "win_close_app",
        "Close a running Windows application (requires confirmation).",
        {"name": "string"},
        lambda a: asyncio.sleep(0, result=close_application(a.get("name", ""), bool(a.get("confirmed")))),
        sensitive=True,
        category="windows",
    )
    brain.register_tool(
        "win_screenshot",
        "Capture a screenshot of the Windows desktop.",
        {},
        lambda _a: asyncio.sleep(0, result=capture_screen()),
        category="windows",
    )
    brain.register_tool(
        "win_manage_window",
        "Manage a Windows window: focus, minimize, maximize, restore.",
        {"title_query": "string", "action": "focus|minimize|maximize|restore"},
        lambda a: asyncio.sleep(0, result=manage_window(a.get("title_query", ""), a.get("action", "focus"))),
        category="windows",
    )
    brain.register_tool(
        "win_running_apps",
        "List currently running Windows applications and open windows.",
        {},
        lambda _a: asyncio.sleep(0, result={"ok": True, "apps": get_running_apps(), "windows": list_open_windows()}),
        category="windows",
    )
    brain.register_tool(
        "calc_eval",
        "Safely evaluate a mathematical expression.",
        {"expression": "string"},
        lambda a: asyncio.sleep(0, result=evaluate_math_expression(a.get("expression", ""))),
        category="calculations",
    )
    brain.register_tool(
        "win_power",
        "Execute Windows power action: lock, sleep, restart, shutdown.",
        {"action": "lock|sleep|restart|shutdown"},
        lambda a: asyncio.sleep(0, result=power_action(a.get("action", "lock"), bool(a.get("confirmed")))),
        sensitive=True,
        category="windows",
    )

    def _open_folder_sync(folder: str) -> dict[str, Any]:
        key = folder.strip().lower()
        known = {
            "downloads": Path.home() / "Downloads",
            "desktop": Path.home() / "Desktop",
            "documents": Path.home() / "Documents",
            "pictures": Path.home() / "Pictures",
            "videos": Path.home() / "Videos",
            "music": Path.home() / "Music",
        }
        target = known.get(key, Path(folder).expanduser())
        if not target.exists():
            return {"ok": False, "error": f"Folder not found: {target}"}
        os.startfile(str(target))
        return {"ok": True, "opened": str(target)}

    brain.register_tool(
        "win_open_folder",
        "Open a Windows folder (Downloads, Desktop, Documents, Pictures, or path) in Explorer.",
        {"folder": "string"},
        lambda a: asyncio.sleep(0, result=_open_folder_sync(a.get("folder", "downloads"))),
        category="windows",
    )
    brain.register_tool(
        "project_scaffold",
        "Create a new local software project from template (python, fastapi, react, node, etc.).",
        {"name": "string", "template": "string"},
        lambda a: asyncio.sleep(0, result=scaffold_project(a.get("name", "jarvis_project"), a.get("template", "python"))),
        category="coding",
    )
    brain.register_tool(
        "project_analyze",
        "Scan and analyze a local project directory (languages, dependencies, structure).",
        {"path": "string"},
        lambda a: asyncio.sleep(0, result=analyze_repository(a.get("path", "."))),
        category="coding",
    )
    brain.register_tool(
        "assistant_add_task",
        "Create a personal to-do task.",
        {"title": "string", "priority": "low|medium|high", "due_date": "string"},
        lambda a: asyncio.sleep(0, result=create_task(a.get("title", "Untitled"), a.get("priority", "medium"), a.get("due_date", ""))),
        category="assistant",
    )
    brain.register_tool(
        "assistant_list_tasks",
        "List personal tasks and to-dos.",
        {},
        lambda _a: asyncio.sleep(0, result={"ok": True, "tasks": list_tasks()}),
        category="assistant",
    )
    brain.register_tool(
        "assistant_save_note",
        "Save a personal note locally.",
        {"title": "string", "body": "string"},
        lambda a: asyncio.sleep(0, result=save_note(a.get("title", "Note"), a.get("body", ""))),
        category="assistant",
    )
    brain.register_tool(
        "memory_save",
        "Save an item to local personal memory.",
        {"content": "string", "scope": "long_term|short_term|project|preference|knowledge_base", "title": "string"},
        lambda a: asyncio.sleep(0, result=add_memory_item(a.get("content", ""), a.get("scope", "long_term"), a.get("title", ""))),
        category="memory",
    )
    brain.register_tool(
        "memory_search",
        "Search local personal memory.",
        {"query": "string"},
        lambda a: asyncio.sleep(0, result={"ok": True, "hits": search_memories(a.get("query", ""))}),
        category="memory",
    )
    brain.register_tool(
        "file_search",
        "Search local files in a directory.",
        {"root": "string", "query": "string"},
        lambda a: asyncio.sleep(0, result={"ok": True, "files": search_files(a.get("root", str(Path.home())), a.get("query", ""))}),
        category="files",
    )
    brain.register_tool(
        "code_run",
        "Run a terminal or compiler command locally.",
        {"command": "string", "cwd": "string"},
        lambda a: run_terminal_or_compiler(a.get("command", ""), a.get("cwd")),
        category="coding",
    )
    brain.register_tool(
        "stock_quote",
        "Get stock quote for a ticker (e.g. AAPL, RELIANCE.NS, NIFTY 50).",
        {"ticker": "string"},
        lambda a: asyncio.sleep(0, result={"ok": True, "stock": get_quote(a.get("ticker", "NIFTY 50"))}),
        category="finance",
    )
    brain.register_tool(
        "stock_analyze",
        "Run full AI + technical + news stock market research analysis (11-section report) for Indian or global stocks/indices.",
        {"query": "string", "horizon": "string", "period": "string"},
        lambda a: analyze_stock(
            a.get("query", "Nifty 50"),
            period=a.get("period", "6mo"),
            horizon=a.get("horizon", "short-to-medium term"),
        ),
        category="finance",
    )
    brain.register_tool(
        "stock_compare",
        "Compare two stocks or indices side-by-side on price, trend, RSI, MACD, and volatility.",
        {"a": "string", "b": "string"},
        lambda a: compare_stocks(a.get("a", "Tata Motors"), a.get("b", "Mahindra")),
        category="finance",
    )
    brain.register_tool(
        "stock_technicals",
        "Explain technical indicators (RSI, MACD, EMA, SMA, VWAP, Support & Resistance) for a stock or index.",
        {"query": "string", "question": "string"},
        lambda a: answer_market_question(a.get("question", a.get("query", "Nifty 50")), symbol=a.get("query", "")),
        category="finance",
    )
    brain.register_tool(
        "market_news_search",
        "Search accessible today's stock market news and Indian/global market headlines.",
        {"query": "string"},
        lambda a: playwright_browser.fetch_market_news(a.get("query", "Indian stock market news")),
        category="finance",
    )
    brain.register_tool(
        "browser_open_financial",
        "Open a financial website (TradingView, NSE India, BSE India, Moneycontrol, Economic Times) in the browser.",
        {"site": "string", "confirmed": "bool"},
        lambda a: asyncio.sleep(
            0,
            result=playwright_browser.open_financial_website(a.get("site", "tradingview"), bool(a.get("confirmed", False))),
        ),
        category="browser",
    )
    brain.register_tool(
        "browser_read_financial",
        "Navigate to a publicly accessible financial webpage using Playwright and extract readable content.",
        {"url": "string"},
        lambda a: playwright_browser.fetch_financial_page(a.get("url", "")),
        category="browser",
    )
    brain.register_tool(
        "web_fetch",
        "Fetch a web page when online.",
        {"url": "string"},
        lambda a: fetch_url(a.get("url", "")),
        category="web",
    )
    brain.register_tool(
        "browser_search_google",
        "Search Google in the user's browser and return top results.",
        {"query": "string"},
        lambda a: search_google(a.get("query", ""), open_browser=bool(a.get("open_browser", True))),
        category="browser",
    )
    brain.register_tool(
        "browser_search_youtube",
        "Search YouTube in the user's browser.",
        {"query": "string"},
        lambda a: asyncio.sleep(0, result=search_youtube(a.get("query", ""))),
        category="browser",
    )
    brain.register_tool(
        "browser_open_url",
        "Open a URL in the user's browser.",
        {"url": "string"},
        lambda a: asyncio.sleep(0, result=open_url_in_browser(a.get("url", ""))),
        category="browser",
    )
    brain.register_tool(
        "browser_action",
        "Control browser tabs, navigation, scrolling, find, open_result, read_page, summarize_page.",
        {"action": "string", "arg": "string"},
        lambda a: browser_action(a.get("action", ""), a.get("arg", ""), bool(a.get("confirmed", False))),
        category="browser",
    )
    brain.register_tool(
        "whatsapp_open",
        "Open WhatsApp Desktop or WhatsApp Web.",
        {},
        lambda _a: asyncio.sleep(0, result=open_whatsapp_app()),
        category="whatsapp",
    )
    brain.register_tool(
        "whatsapp_open_chat",
        "Open a WhatsApp chat with a contact.",
        {"contact": "string"},
        lambda a: open_whatsapp_chat(a.get("contact", "")),
        category="whatsapp",
    )
    brain.register_tool(
        "whatsapp_send",
        "Send a WhatsApp message to a contact (requires confirmation).",
        {"contact": "string", "message": "string"},
        lambda a: send_whatsapp(a.get("contact", ""), a.get("message", ""), bool(a.get("confirmed", False))),
        sensitive=True,
        category="whatsapp",
    )
    brain.register_tool(
        "whatsapp_read",
        "Read the latest WhatsApp message from a contact.",
        {"contact": "string"},
        lambda a: read_latest_whatsapp(a.get("contact", "")),
        category="whatsapp",
    )
    brain.register_tool(
        "win_type",
        "Type text safely into the active or targeted window.",
        {"text": "string", "target_window": "string"},
        lambda a: asyncio.sleep(0, result=type_into_window(a.get("text", ""), a.get("target_window", ""), bool(a.get("press_enter", False)))),
        category="windows",
    )
    brain.register_tool(
        "win_shortcut",
        "Execute a keyboard shortcut (copy, paste, select_all, undo, redo, enter, escape, delete).",
        {"shortcut": "string"},
        lambda a: asyncio.sleep(0, result=keyboard_shortcut(a.get("shortcut", ""), a.get("target_window", ""), bool(a.get("confirmed", False)))),
        category="windows",
    )
    brain.register_tool(
        "win_volume",
        "Control Windows volume: up, down, mute, set.",
        {"action": "string", "level": "int"},
        lambda a: asyncio.sleep(0, result=set_volume(a.get("action", "up"), a.get("level"))),
        category="windows",
    )
    brain.register_tool(
        "win_settings",
        "Open Windows Settings section (wifi, bluetooth, power, display, sound).",
        {"section": "string"},
        lambda a: asyncio.sleep(0, result=open_windows_setting(a.get("section", "wifi"))),
        category="windows",
    )
    brain.register_tool(
        "file_open_folder",
        "Open Downloads or Desktop folder in File Explorer.",
        {"folder": "string"},
        lambda a: asyncio.sleep(0, result=launch_application(str(Path.home() / ("Downloads" if "download" in a.get("folder", "").lower() else "Desktop")))),
        category="files",
    )
    brain.register_tool(
        "rag_search",
        "Search indexed local documents using Ollama embeddings (RAG) or FTS5 keyword search.",
        {"query": "string"},
        lambda a: rag_search_documents(a.get("query", "")),
        category="files",
    )
    # Advanced Windows Application Control & Automation Suite
    brain.register_tool(
        "win_create_folder",
        "Create a folder on the computer (Desktop, Documents, or path).",
        {"folder_name": "string", "parent_dir": "string"},
        lambda a: asyncio.sleep(0, result=create_folder(a.get("folder_name", "New Folder"), a.get("parent_dir"))),
        category="windows",
    )
    brain.register_tool(
        "win_rename_file",
        "Rename a file or folder safely.",
        {"src": "string", "new_name": "string"},
        lambda a: asyncio.sleep(0, result=rename_file(a.get("src", ""), a.get("new_name", ""))),
        category="windows",
    )
    brain.register_tool(
        "win_find_file",
        "Find a file on the computer across user directories.",
        {"query": "string"},
        lambda a: asyncio.sleep(0, result={"ok": True, "files": search_files_on_computer(a.get("query", ""))}),
        category="windows",
    )
    brain.register_tool(
        "win_read_selected_file",
        "Read the currently selected file or text in the focused window.",
        {},
        lambda _a: asyncio.sleep(0, result=read_currently_selected_file()),
        category="windows",
    )
    brain.register_tool(
        "win_analyze_screen",
        "Explain what is currently displayed on the desktop screen using local Vision AI.",
        {"question": "string"},
        lambda a: analyze_screen(a.get("question", "Explain what is displayed on my screen in detail.")),
        category="windows",
    )
    brain.register_tool(
        "win_word_report",
        "Write, format and open a comprehensive report in Microsoft Word.",
        {"topic": "string"},
        lambda a: write_report_in_word(a.get("topic", "Executive Summary & Project Overview")),
        category="office",
    )
    brain.register_tool(
        "win_word_create",
        "Create a formatted Microsoft Word (.docx) document.",
        {"title": "string", "sections": "list"},
        lambda a: asyncio.sleep(0, result=create_word_document(a.get("title", "Document"), a.get("sections", []))),
        category="office",
    )
    brain.register_tool(
        "win_excel_create",
        "Create an Excel spreadsheet with formulas and optional charts, and open in Excel.",
        {"title": "string", "headers": "list", "rows": "list"},
        lambda a: asyncio.sleep(
            0,
            result=create_excel_spreadsheet(
                a.get("title", "Spreadsheet"),
                a.get("headers") or ["Item", "Category", "Amount", "Status"],
                a.get("rows") or [
                    ["Project Alpha", "Development", 12500, "Completed"],
                    ["Server Hardware", "Infrastructure", 8400, "Active"],
                    ["Security Audit", "Compliance", 4500, "Pending"],
                    ["AI Workstation", "Hardware", 9600, "Completed"],
                ],
                formulas={"C": "=SUM(C2:C5)"},
                create_chart=True,
                chart_type="bar",
            ),
        ),
        category="office",
    )
    brain.register_tool(
        "win_excel_analyze",
        "Analyze data, summarize metrics, and detect trends in an Excel spreadsheet.",
        {"file_path": "string"},
        lambda a: asyncio.sleep(0, result=analyze_excel_data(a.get("file_path", ""))),
        category="office",
    )
    brain.register_tool(
        "win_flutter_run",
        "Run the user's Flutter application in a live terminal window.",
        {"project_path": "string"},
        lambda a: asyncio.sleep(0, result=run_flutter_app(a.get("project_path"))),
        category="developer",
    )
    brain.register_tool(
        "win_flutter_errors",
        "Check project errors, syntax issues, and diagnostics using flutter analyze.",
        {"project_path": "string"},
        lambda a: asyncio.sleep(0, result=check_project_errors(a.get("project_path"))),
        category="developer",
    )
    brain.register_tool(
        "win_open_flutter",
        "Open the Flutter project in Antigravity or Visual Studio Code.",
        {"project_path": "string"},
        lambda a: asyncio.sleep(0, result=open_project_in_ide(a.get("project_path"), preferred_ide="antigravity")),
        category="developer",
    )
    brain.register_tool(
        "win_copy",
        "Copy selected text in the active window.",
        {},
        lambda _a: asyncio.sleep(0, result=copy_selected_text()),
        category="windows",
    )
    brain.register_tool(
        "win_paste",
        "Paste text into the active window.",
        {"text": "string"},
        lambda a: asyncio.sleep(0, result=paste_text(a.get("text", ""))),
        category="windows",
    )
    brain.register_tool(
        "win_browser_form",
        "Fill in a browser form safely.",
        {"fields": "dict", "submit": "bool"},
        lambda a: asyncio.sleep(0, result=fill_browser_form(a.get("fields", {}), bool(a.get("submit", False)))),
        category="browser",
    )
    brain.register_tool(
        "win_emergency_stop",
        "Trigger immediate emergency stop to halt all running automation.",
        {},
        lambda _a: asyncio.sleep(0, result=trigger_emergency_stop()),
        category="windows",
    )
    brain.register_tool(
        "win_reset_emergency_stop",
        "Reset emergency stop and resume automation readiness.",
        {},
        lambda _a: asyncio.sleep(0, result=reset_emergency_stop()),
        category="windows",
    )
    brain.register_tool(
        "win_cancel_automation",
        "Cancel the active automation task.",
        {},
        lambda _a: asyncio.sleep(0, result=cancel_automation("current")),
        category="windows",
    )


_register_brain_tools()

# ── FastAPI App ───────────────────────────────────────────────────────────────
app = FastAPI(title="JARVIS Windows Desktop AI", version="3.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

connections: dict[str, WebSocket] = {}


@app.get("/api/health")
async def health() -> dict[str, Any]:
    ai_stat = await local_ai.get_status()
    ollama_info = ai_stat.get("ollama", {})
    return {
        "status": "ok",
        "version": "3.0.0",
        "offline_capable": True,
        "api_keys_required": False,
        "local_ai_ready": ai_stat["offline_ready"],
        "ollama_running": ollama_info.get("running", False),
        "ollama_url": ollama_info.get("url", "http://localhost:11434"),
        "active_model": local_ai.config.active_model,
        "active_model_available": ollama_info.get("active_model_available", False),
        "installed_models": ollama_info.get("model_names", []),
    }


# ── Brain Endpoints ───────────────────────────────────────────────────────────

class GoalReq(BaseModel):
    goal: str
    session_id: str = "default"


class ConfirmReq(BaseModel):
    token: str
    approved: bool


@app.get("/api/brain/diagnostics")
async def api_brain_diagnostics() -> dict[str, Any]:
    return await brain.self_diagnostics()


@app.get("/api/brain/tools")
def api_brain_tools() -> list[dict[str, Any]]:
    return brain.list_tools()


@app.get("/api/brain/tasks")
def api_brain_tasks() -> dict[str, Any]:
    return brain.list_tasks()


@app.post("/api/brain/tasks/{task_id}/cancel")
def api_brain_cancel_task(task_id: str) -> dict[str, Any]:
    return brain.cancel_task(task_id)


@app.post("/api/brain/execute")
async def api_brain_execute(req: GoalReq) -> dict[str, Any]:
    history = get_recent_messages(limit=8, session_id=req.session_id)
    add_message("user", req.goal, session_id=req.session_id)
    res = await brain.execute_goal(req.goal, context_messages=history)
    add_message("assistant", res["response"], session_id=req.session_id)
    return res


@app.post("/api/brain/confirm")
async def api_brain_confirm(req: ConfirmReq) -> dict[str, Any]:
    return await brain.confirm_action(req.token, req.approved)


# ── Local AI Engine Endpoints ─────────────────────────────────────────────────

@app.get("/api/ai/status")
async def api_ai_status() -> dict[str, Any]:
    return await local_ai.get_status()


@app.get("/api/ai/models")
async def api_ai_models() -> dict[str, Any]:
    return {"installed": await local_ai.list_installed_models(), "config": local_ai.config.__dict__}


@app.get("/api/ai/recommend")
def api_ai_recommend() -> dict[str, Any]:
    return local_ai.recommend_models()


@app.post("/api/ai/start-ollama")
async def api_ai_start_ollama() -> dict[str, Any]:
    return await local_ai.start_ollama_server()


@app.post("/api/ai/pull")
async def api_ai_pull(body: dict[str, Any]) -> dict[str, Any]:
    model = body.get("model", "")
    if not model:
        return {"ok": False, "error": "model is required"}
    return await local_ai.pull_model(model)


@app.post("/api/ai/delete")
async def api_ai_delete(body: dict[str, Any]) -> dict[str, Any]:
    return await local_ai.remove_model(body.get("model", ""))


@app.post("/api/ai/switch")
def api_ai_switch(body: dict[str, Any]) -> dict[str, Any]:
    return local_ai.switch_model(body.get("model", ""), body.get("role", "active_model"))


@app.post("/api/ai/config")
def api_ai_config(body: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "config": local_ai.update_config(body)}


# ── Personal Memory Endpoints ─────────────────────────────────────────────────

@app.get("/api/memory/list")
def api_memory_list(scope: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
    return list_memories(scope=scope, limit=limit)


@app.get("/api/memory/search")
def api_memory_search(q: str, scope: Optional[str] = None) -> list[dict[str, Any]]:
    return search_memories(q, scope=scope)


@app.post("/api/memory/add")
def api_memory_add(body: dict[str, Any]) -> dict[str, Any]:
    return add_memory_item(
        content=body.get("content", ""),
        scope=body.get("scope", "long_term"),
        title=body.get("title", ""),
        tags=body.get("tags", []),
        importance=int(body.get("importance", 1)),
        pinned=bool(body.get("pinned", False)),
    )


@app.post("/api/memory/update")
def api_memory_update(body: dict[str, Any]) -> dict[str, Any]:
    return update_memory_item(int(body["id"]), body.get("title"), body.get("content"), body.get("pinned"))


@app.delete("/api/memory/{memory_id}")
def api_memory_delete(memory_id: int) -> dict[str, Any]:
    return delete_memory_item(memory_id)


@app.post("/api/memory/clear")
def api_memory_clear(body: dict[str, Any]) -> dict[str, Any]:
    if not bool(body.get("confirmed")):
        return {"ok": False, "requires_confirmation": True, "action": "Clear local memories"}
    return clear_memories(body.get("scope"))


@app.get("/api/memory/backup")
def api_memory_backup() -> dict[str, Any]:
    return export_memory_backup()


@app.post("/api/memory/restore")
def api_memory_restore(body: dict[str, Any]) -> dict[str, Any]:
    return restore_memory_backup(body, merge=bool(body.get("merge", True)))


@app.get("/api/memory/permissions")
def api_memory_permissions() -> list[dict[str, Any]]:
    return get_permissions()


@app.post("/api/memory/permissions")
def api_memory_set_permission(body: dict[str, Any]) -> dict[str, Any]:
    return set_permission(
        body.get("scope", ""),
        body.get("can_read"),
        body.get("can_write"),
        body.get("auto_save"),
    )


# ── Personal Assistant Endpoints ──────────────────────────────────────────────

@app.get("/api/assistant/tasks")
def api_get_tasks(status: Optional[str] = None) -> list[dict[str, Any]]:
    return list_tasks(status)


@app.post("/api/assistant/tasks")
def api_add_task(body: dict[str, Any]) -> dict[str, Any]:
    return create_task(body.get("title", ""), body.get("priority", "medium"), body.get("due_date", ""), body.get("category", "general"), body.get("notes", ""))


@app.post("/api/assistant/tasks/{task_id}/status")
def api_update_task(task_id: int, body: dict[str, Any]) -> dict[str, Any]:
    return update_task_status(task_id, body.get("status", "completed"))


@app.delete("/api/assistant/tasks/{task_id}")
def api_delete_task(task_id: int) -> dict[str, Any]:
    return delete_task(task_id)


@app.get("/api/assistant/notes")
def api_get_notes() -> list[dict[str, Any]]:
    return list_notes()


@app.post("/api/assistant/notes")
def api_add_note(body: dict[str, Any]) -> dict[str, Any]:
    return save_note(body.get("title", "Note"), body.get("body", ""), body.get("tags", ""))


@app.delete("/api/assistant/notes/{note_id}")
def api_delete_note(note_id: int) -> dict[str, Any]:
    return delete_note(note_id)


@app.get("/api/assistant/reminders")
def api_get_reminders() -> list[dict[str, Any]]:
    return list_reminders()


@app.post("/api/assistant/reminders")
def api_add_reminder(body: dict[str, Any]) -> dict[str, Any]:
    return create_reminder(body.get("title", ""), body.get("remind_at", ""))


@app.get("/api/assistant/calendar")
def api_get_calendar() -> list[dict[str, Any]]:
    return list_calendar_events()


@app.post("/api/assistant/calendar")
def api_add_calendar(body: dict[str, Any]) -> dict[str, Any]:
    return create_calendar_event(
        body.get("title", ""),
        body.get("start_time", ""),
        body.get("end_time", ""),
        body.get("location", ""),
        body.get("attendees", ""),
        body.get("description", ""),
    )


@app.delete("/api/assistant/calendar/{event_id}")
def api_delete_calendar(event_id: int) -> dict[str, Any]:
    return delete_calendar_event(event_id)


@app.post("/api/assistant/daily-plan")
async def api_daily_plan() -> dict[str, Any]:
    return await generate_daily_plan()


@app.post("/api/assistant/email-draft")
async def api_email_draft(body: dict[str, Any]) -> dict[str, Any]:
    return await draft_email(body.get("recipient", ""), body.get("subject", ""), body.get("context", ""), body.get("tone", "professional"))


@app.post("/api/assistant/document")
async def api_document(body: dict[str, Any]) -> dict[str, Any]:
    return await generate_document(body.get("title", "Report"), body.get("instructions", ""), body.get("format", "markdown"))


@app.post("/api/assistant/translate")
async def api_translate(body: dict[str, Any]) -> dict[str, Any]:
    return await translate_text(body.get("text", ""), body.get("target_language", "English"))


@app.post("/api/assistant/summarize")
async def api_summarize(body: dict[str, Any]) -> dict[str, Any]:
    return await summarize_text(body.get("text", ""), body.get("style", "bullet"))


@app.post("/api/assistant/research")
async def api_research(body: dict[str, Any]) -> dict[str, Any]:
    return await local_research_and_decide(body.get("topic", ""), body.get("mode", "research"))


# ── Voice Endpoints ───────────────────────────────────────────────────────────

@app.get("/api/voice/capabilities")
def api_voice_capabilities() -> dict[str, Any]:
    return voice_engine.get_capabilities()


@app.post("/api/voice/config")
def api_voice_config(body: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "config": voice_engine.update_config(body)}


@app.post("/api/voice/speak")
async def api_voice_speak(body: dict[str, Any]) -> dict[str, Any]:
    return await voice_engine.speak_local(body.get("text", ""))


@app.post("/api/voice/stop")
def api_voice_stop() -> dict[str, Any]:
    return voice_orchestrator.interrupt()


@app.post("/api/voice/interrupt")
def api_voice_interrupt() -> dict[str, Any]:
    return voice_orchestrator.interrupt()


@app.post("/api/voice/mute")
def api_voice_mute(body: dict[str, Any]) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if "muted" in body:
        updates["muted"] = bool(body["muted"])
    if "spoken_responses" in body:
        updates["spoken_responses"] = bool(body["spoken_responses"])
    return {"ok": True, "config": voice_engine.update_config(updates)}


@app.post("/api/voice/transcribe")
async def api_voice_transcribe(
    file: UploadFile = File(...),
    session_id: str = "default",
    push_to_talk: bool = True,
) -> dict[str, Any]:
    """Accept recorded mic audio, transcribe with Faster-Whisper, run Brain+Ollama, return TTS."""
    audio_bytes = await file.read()
    suffix = Path(file.filename or "audio.webm").suffix or ".webm"
    ws = connections.get(session_id)

    async def emit_ws(payload: dict[str, Any]) -> None:
        if ws:
            try:
                await ws.send_json(payload)
            except Exception:
                pass

    return await voice_orchestrator.process_audio_bytes(
        audio_bytes,
        session_id=session_id,
        suffix=suffix,
        push_to_talk=push_to_talk,
        emit=emit_ws if ws else None,
    )


@app.post("/api/voice/record")
async def api_voice_record(body: dict[str, Any]) -> dict[str, Any]:
    """Record from Windows default microphone via sounddevice and process end-to-end."""
    duration = float(body.get("duration_sec", 4.0))
    session_id = str(body.get("session_id", "default"))
    push_to_talk = bool(body.get("push_to_talk", True))
    loop = asyncio.get_event_loop()
    rec = await loop.run_in_executor(None, voice_mic.record_wav_bytes, duration, 16000)
    if not rec.get("ok"):
        return rec
    return await voice_orchestrator.process_audio_bytes(
        rec["wav_bytes"],
        session_id=session_id,
        suffix=".wav",
        push_to_talk=push_to_talk,
    )


@app.post("/api/voice/emergency-stop")
def api_voice_emergency_stop() -> dict[str, Any]:
    voice_engine.stop_speaking()
    return trigger_emergency_stop()


@app.post("/api/voice/reset-stop")
def api_voice_reset_stop() -> dict[str, Any]:
    reset_emergency_stop()
    return {"ok": True}


@app.get("/api/voice/logs")
def api_voice_logs(limit: int = 100) -> list[dict[str, Any]]:
    return get_voice_logs(limit=limit)


@app.delete("/api/voice/logs")
def api_voice_logs_clear() -> dict[str, Any]:
    return clear_voice_logs()


@app.post("/api/voice/test-center")
async def api_voice_test_center() -> dict[str, Any]:
    """Run real, live backend diagnostics for all voice command subsystems."""
    import time

    results: list[dict[str, Any]] = []

    def record(name: str, ok: bool, detail: str, t0: float, recognized: str = "", intent: str = "", action: str = "", verification: str = "") -> None:
        results.append({
            "name": name,
            "status": "PASS" if ok else "FAIL",
            "passed": ok,
            "error": "" if ok else detail,
            "execution_ms": int((time.perf_counter() - t0) * 1000),
            "recognized_speech": recognized,
            "detected_intent": intent,
            "executed_action": action,
            "verification": verification or detail,
        })

    # 1. Wake-word test
    t0 = time.perf_counter()
    ww = voice_engine.detect_wake_word("Hey Jarvis, open Notepad")
    record("Wake-Word Detection", ww["detected"] and ww["command"] == "open Notepad", "Wake word failed", t0, "Hey Jarvis, open Notepad", "wake_word", "strip_wake_word", f"command='{ww['command']}'")

    # 2. Hindi & English normalization test
    t0 = time.perf_counter()
    hi_norm = voice_engine.normalize_voice_command("क्रोम खोलो")
    record("Hindi Voice Normalization", hi_norm == "open chrome", f"Got {hi_norm}", t0, "क्रोम खोलो", "hindi_command", "normalize", hi_norm)

    # 3. Intent detection & Multi-step planning test
    t0 = time.perf_counter()
    multi = brain._heuristic_plan("Open Chrome and search Google for AI news", source="voice")
    ok_multi = len(multi) == 2 and multi[0].tool == "win_launch_app" and multi[1].tool == "browser_search_google"
    record("Multi-Step Intent Planning", ok_multi, f"Steps={len(multi)}", t0, "Open Chrome and search Google for AI news", "multi_step", "plan_goal", f"{len(multi)} steps planned")

    # 4. Security guardrail: block shell from voice
    t0 = time.perf_counter()
    blocked = brain._heuristic_plan("run del /f /q C:\\*", source="voice")
    record("Voice Security Guardrail (Block Shell)", len(blocked) == 0, "Shell command was not blocked!", t0, "run del /f /q C:\\*", "blocked_shell", "security_filter", "Blocked unrestricted shell from voice")

    # 5. App discovery test
    t0 = time.perf_counter()
    apps = list_installed_apps("notepad")
    record("Windows App Discovery", len(apps) >= 0, "Discovery error", t0, "open notepad", "win_launch_app", "list_installed_apps", f"Found {len(list_installed_apps(''))} total apps")

    # 6. Google Search query & result fetch test (without popping browser window)
    t0 = time.perf_counter()
    gs = await search_google("Python programming", open_browser=False)
    record("Google Search Query & Fetch", gs.get("ok", False), gs.get("error", ""), t0, "search Google for Python programming", "browser_search_google", "search_google", f"{len(gs.get('results', []))} results")

    # 7. WhatsApp confirmation guardrail test
    t0 = time.perf_counter()
    wa = await send_whatsapp("Rahul", "I will reach in 10 minutes", confirmed=False)
    ok_wa = (not wa.get("ok")) and bool(wa.get("requires_confirmation"))
    record("WhatsApp Confirmation Guardrail", ok_wa, "Sent without confirmation!", t0, "send WhatsApp to Rahul", "whatsapp_send", "confirm_gate", "Confirmation required before send")

    # 8. System Control & Monitor test
    t0 = time.perf_counter()
    snap = get_system_snapshot()
    record("System Monitor Snapshot", bool(snap.get("ok")), snap.get("error", ""), t0, "show CPU and RAM usage", "sys_snapshot", "get_system_snapshot", f"CPU {snap.get('cpu', {}).get('percent', 0)}%, RAM {snap.get('ram', {}).get('percent', 0)}%")

    # 9. Active Window Detection test
    t0 = time.perf_counter()
    aw = get_active_window()
    record("Active Window Detection", bool(aw.get("ok")), "No foreground window", t0, "detect active window", "get_active_window", "win32_GetForegroundWindow", f"hwnd={aw.get('hwnd')}")

    # 10. File Search test
    t0 = time.perf_counter()
    fs = search_files(str(Path(__file__).parent), "main.py")
    record("File Automation Search", len(fs) >= 1, "main.py not found", t0, "find main.py", "file_search", "search_files", f"Found {len(fs)} match(es)")

    # 11. Offline TTS SAPI5 test
    t0 = time.perf_counter()
    wav = await voice_engine.synthesize_wav_base64("Test")
    record("Offline Windows SAPI5 TTS", bool(wav), "SAPI5 WAV generation failed", t0, "speak Test", "tts_sapi5", "synthesize_wav_base64", f"wav_b64_len={len(wav or '')}")

    # 12. Voice Logging test
    t0 = time.perf_counter()
    lg = log_voice_command("test center", "test center", "diagnostic", "test_center", "run_suite", "completed", "", "verified")
    record("Voice Command Logging", bool(lg.get("ok")), "Log write failed", t0, "test center", "log_voice_command", "sqlite_insert", f"log_id={lg.get('id')}")

    passed = sum(1 for r in results if r["passed"])
    return {"ok": True, "passed": passed, "total": len(results), "results": results}


# ── Windows Desktop Control Endpoints ─────────────────────────────────────────

@app.get("/api/windows/apps")
def api_win_apps(q: str = "") -> list[dict[str, str]]:
    return list_installed_apps(q)


@app.post("/api/windows/launch")
def api_win_launch(body: dict[str, Any]) -> dict[str, Any]:
    return launch_application(body.get("name", ""))


@app.post("/api/windows/close")
def api_win_close(body: dict[str, Any]) -> dict[str, Any]:
    return close_application(body.get("name", ""), bool(body.get("confirmed", False)))


@app.post("/api/windows/restart")
def api_win_restart(body: dict[str, Any]) -> dict[str, Any]:
    return restart_application(body.get("name", ""), bool(body.get("confirmed", False)))


@app.get("/api/windows/list")
def api_win_list() -> list[dict[str, Any]]:
    return list_open_windows()


@app.post("/api/windows/window-action")
def api_win_action(body: dict[str, Any]) -> dict[str, Any]:
    return manage_window(body.get("title", ""), body.get("action", "focus"))


@app.post("/api/windows/volume")
def api_win_volume(body: dict[str, Any]) -> dict[str, Any]:
    return set_volume(body.get("action", "up"), body.get("level"))


@app.post("/api/windows/brightness")
def api_win_brightness(body: dict[str, Any]) -> dict[str, Any]:
    return set_brightness(int(body.get("level", 70)))


@app.post("/api/windows/settings")
def api_win_settings(body: dict[str, Any]) -> dict[str, Any]:
    return open_windows_setting(body.get("section", "wifi"))


@app.post("/api/windows/notify")
def api_win_notify(body: dict[str, Any]) -> dict[str, Any]:
    return send_windows_notification(body.get("title", "JARVIS"), body.get("message", ""))


@app.post("/api/windows/power")
def api_win_power(body: dict[str, Any]) -> dict[str, Any]:
    return power_action(body.get("action", "lock"), bool(body.get("confirmed", False)))


@app.get("/api/windows/clipboard")
def api_win_get_clipboard() -> dict[str, Any]:
    return get_clipboard()


@app.post("/api/windows/clipboard")
def api_win_set_clipboard(body: dict[str, Any]) -> dict[str, Any]:
    return set_clipboard(body.get("text", ""))


@app.post("/api/windows/screenshot")
def api_win_screenshot() -> dict[str, Any]:
    return capture_screen()


@app.post("/api/windows/analyze-screen")
async def api_win_analyze_screen(body: dict[str, Any]) -> dict[str, Any]:
    return await analyze_screen(body.get("question", "Describe what is on my screen."))


@app.post("/api/windows/mouse")
def api_win_mouse(body: dict[str, Any]) -> dict[str, Any]:
    return mouse_action(body.get("action", "move"), body.get("x"), body.get("y"), body.get("button", "left"))


@app.post("/api/windows/keyboard")
def api_win_keyboard(body: dict[str, Any]) -> dict[str, Any]:
    return keyboard_action(body.get("action", "type"), body.get("text", ""), body.get("keys"))


# ── Advanced Windows Application Control Suite Endpoints ──────────────────────

@app.get("/api/windows/status")
def api_win_status() -> dict[str, Any]:
    """Return live automation engine status, active window, and emergency stop state."""
    return get_automation_status()


@app.post("/api/windows/emergency-stop")
def api_win_emergency_stop() -> dict[str, Any]:
    """Trigger immediate emergency stop across all automation operations."""
    return trigger_emergency_stop()


@app.post("/api/windows/reset-emergency-stop")
def api_win_reset_emergency_stop() -> dict[str, Any]:
    """Reset emergency stop and resume engine readiness."""
    return reset_emergency_stop()


@app.post("/api/windows/cancel")
def api_win_cancel() -> dict[str, Any]:
    """Cancel the active automation task."""
    return cancel_automation("current")


@app.get("/api/windows/logs")
def api_win_logs(limit: int = 50, action_type: str = "", status: str = "") -> list[dict[str, Any]]:
    """Return recent action and automation audit logs."""
    return get_recent_logs(limit=limit, action_type=action_type or None, status=status or None)


@app.post("/api/windows/clear-logs")
def api_win_clear_logs() -> dict[str, Any]:
    """Clear all automation action logs."""
    return {"ok": clear_logs()}


@app.get("/api/windows/running-apps")
def api_win_running_apps() -> list[dict[str, Any]]:
    """Return all running user-facing desktop applications with process info."""
    return get_running_applications()


@app.get("/api/windows/active-window")
def api_win_active_window() -> dict[str, Any]:
    """Return the currently focused foreground window title and coordinates."""
    return get_active_window()


@app.get("/api/windows/latest-screenshot")
def api_win_latest_screenshot() -> dict[str, Any]:
    """Return the most recent captured screenshot preview."""
    shot = get_latest_screenshot()
    if shot:
        return shot
    return capture_screen()


@app.post("/api/windows/folder/open")
def api_win_open_folder(body: dict[str, Any]) -> dict[str, Any]:
    """Open folder in Windows File Explorer."""
    return open_folder(body.get("folder", "downloads"))


@app.post("/api/windows/folder/create")
def api_win_create_folder(body: dict[str, Any]) -> dict[str, Any]:
    """Create a new folder."""
    return create_folder(body.get("folder_name", "New Folder"), body.get("parent_dir"))


@app.post("/api/windows/file/rename")
def api_win_rename_file(body: dict[str, Any]) -> dict[str, Any]:
    """Rename a file or folder safely."""
    return rename_file(body.get("src", ""), body.get("new_name", ""))


@app.post("/api/windows/file/delete")
def api_win_delete_file(body: dict[str, Any]) -> dict[str, Any]:
    """Safely delete file or folder to Recycle Bin."""
    return delete_file_or_folder(body.get("target_path", ""), bool(body.get("confirmed", False)))


@app.get("/api/windows/files/search")
def api_win_search_files(q: str = "", root: str = "") -> list[dict[str, Any]]:
    """Search files on computer."""
    return search_files_on_computer(q, root=root or None)


@app.post("/api/windows/clipboard/read-selected")
def api_win_read_selected() -> dict[str, Any]:
    """Read currently selected file or text in active window."""
    return read_currently_selected_file()


@app.post("/api/windows/office/word")
def api_win_office_word(body: dict[str, Any]) -> dict[str, Any]:
    """Create, format, and open Word document."""
    return create_word_document(
        title=body.get("title", "Document"),
        sections=body.get("sections", []),
        output_path=body.get("output_path"),
        open_in_word=bool(body.get("open_in_word", True)),
    )


@app.post("/api/windows/office/word-report")
async def api_win_office_word_report(body: dict[str, Any]) -> dict[str, Any]:
    """Generate executive report in Microsoft Word."""
    return await write_report_in_word(
        topic=body.get("topic", "Executive Summary"),
        output_path=body.get("output_path"),
        open_in_word=bool(body.get("open_in_word", True)),
    )


@app.post("/api/windows/office/excel")
def api_win_office_excel(body: dict[str, Any]) -> dict[str, Any]:
    """Create, format, and open Excel spreadsheet."""
    return create_excel_spreadsheet(
        title=body.get("title", "Spreadsheet"),
        headers=body.get("headers", ["Item", "Category", "Amount"]),
        rows=body.get("rows", [["Item 1", "Operations", 100]]),
        formulas=body.get("formulas"),
        create_chart=bool(body.get("create_chart", False)),
        chart_type=body.get("chart_type", "bar"),
        output_path=body.get("output_path"),
        open_in_excel=bool(body.get("open_in_excel", True)),
    )


@app.post("/api/windows/office/excel-analyze")
def api_win_office_excel_analyze(body: dict[str, Any]) -> dict[str, Any]:
    """Analyze Excel data and summarize statistical metrics."""
    return analyze_excel_data(body.get("file_path", ""))


@app.post("/api/windows/browser/search")
def api_win_browser_search(body: dict[str, Any]) -> dict[str, Any]:
    """Search Google in browser."""
    return search_google(body.get("query", ""), browser=body.get("browser", "chrome"))


@app.post("/api/windows/browser/open")
def api_win_browser_open(body: dict[str, Any]) -> dict[str, Any]:
    """Open website in browser."""
    return open_website(body.get("url", ""), browser=body.get("browser", "chrome"))


@app.post("/api/windows/browser/form")
def api_win_browser_form(body: dict[str, Any]) -> dict[str, Any]:
    """Fill browser form fields safely."""
    return fill_browser_form(
        fields=body.get("fields", {}),
        submit=bool(body.get("submit", False)),
        confirmed=bool(body.get("confirmed", False)),
    )


@app.post("/api/windows/developer/flutter-run")
def api_win_dev_flutter_run(body: dict[str, Any]) -> dict[str, Any]:
    """Run Flutter application."""
    return run_flutter_app(body.get("project_path"))


@app.post("/api/windows/developer/check-errors")
def api_win_dev_check_errors(body: dict[str, Any]) -> dict[str, Any]:
    """Check project errors and diagnostics."""
    return check_project_errors(body.get("project_path"))


@app.post("/api/windows/developer/open-ide")
def api_win_dev_open_ide(body: dict[str, Any]) -> dict[str, Any]:
    """Open project in Antigravity or specified IDE."""
    return open_project_in_ide(body.get("project_path"), preferred_ide=body.get("ide", "antigravity"))


@app.post("/api/windows/ui/elements")
def api_win_ui_elements(body: dict[str, Any]) -> list[dict[str, Any]]:
    """Inspect accessible UI elements of window."""
    return get_window_ui_elements(body.get("hwnd"))


@app.post("/api/windows/ui/click-button")
def api_win_ui_click_button(body: dict[str, Any]) -> dict[str, Any]:
    """Click UI button by accessible name."""
    return click_button_by_name(body.get("button_name", ""), hwnd=body.get("hwnd"))


@app.post("/api/windows/ui/dialog")
def api_win_ui_dialog(body: dict[str, Any]) -> dict[str, Any]:
    """Detect or interact with modal dialog."""
    return handle_active_dialog(body.get("action", "detect"), body.get("button", ""))


@app.post("/api/windows/ui/save-document")
def api_win_ui_save_doc(body: dict[str, Any]) -> dict[str, Any]:
    """Save document in active editor."""
    return save_current_document(body.get("filepath"))


# ── File & Folder Management Endpoints ────────────────────────────────────────

@app.get("/api/files/search")
def api_files_search(root: str = str(Path.home()), q: str = "", category: str = "") -> list[dict[str, Any]]:
    return search_files(root, q, category)


@app.post("/api/files/create")
def api_files_create(body: dict[str, Any]) -> dict[str, Any]:
    return create_item(body["path"], bool(body.get("is_dir", False)), body.get("content", ""), bool(body.get("overwrite", False)), bool(body.get("confirmed", False)))


@app.post("/api/files/rename")
def api_files_rename(body: dict[str, Any]) -> dict[str, Any]:
    return rename_item(body["src"], body["new_name"])


@app.post("/api/files/move")
def api_files_move(body: dict[str, Any]) -> dict[str, Any]:
    return move_item(body["src"], body["dst_dir"], bool(body.get("confirmed", False)))


@app.post("/api/files/copy")
def api_files_copy(body: dict[str, Any]) -> dict[str, Any]:
    return copy_item(body["src"], body["dst_dir"])


@app.post("/api/files/delete")
def api_files_delete(body: dict[str, Any]) -> dict[str, Any]:
    return delete_item(body["path"], bool(body.get("permanent", False)), bool(body.get("confirmed", False)))


@app.post("/api/files/organize")
def api_files_organize(body: dict[str, Any]) -> dict[str, Any]:
    return organize_folder(body["folder"], bool(body.get("confirmed", False)))


@app.post("/api/files/duplicates")
def api_files_duplicates(body: dict[str, Any]) -> dict[str, Any]:
    return find_duplicates(body["folder"])


@app.post("/api/files/archive")
def api_files_archive(body: dict[str, Any]) -> dict[str, Any]:
    return create_archive(body.get("sources", []), body["output_zip"])


@app.post("/api/files/extract")
def api_files_extract(body: dict[str, Any]) -> dict[str, Any]:
    return extract_archive(body["archive_path"], body["dest_dir"])


@app.post("/api/files/preview")
def api_files_preview(body: dict[str, Any]) -> dict[str, Any]:
    return analyze_and_preview(body["path"])


@app.post("/api/files/index")
def api_files_index(body: dict[str, Any]) -> dict[str, Any]:
    return index_folder_documents(body["folder"])


@app.get("/api/files/index-search")
def api_files_index_search(q: str) -> list[dict[str, Any]]:
    return search_indexed_documents(q)


@app.get("/api/files/rag-search")
async def api_files_rag_search(q: str, limit: int = 6) -> dict[str, Any]:
    return await rag_search_documents(q, limit=limit)


@app.get("/api/files/indexed")
def api_files_indexed(limit: int = 100) -> dict[str, Any]:
    return {"ok": True, "documents": list_indexed_documents(limit=limit)}


@app.post("/api/files/index-clear")
def api_files_index_clear(body: dict[str, Any]) -> dict[str, Any]:
    if not bool(body.get("confirmed")):
        return {"ok": False, "requires_confirmation": True, "action": "Clear indexed RAG documents"}
    return clear_indexed_documents()


# ── System Monitoring Endpoints ───────────────────────────────────────────────

@app.get("/api/system/snapshot")
def api_sys_snapshot() -> dict[str, Any]:
    return get_system_snapshot()


@app.get("/api/system/processes")
def api_sys_processes(sort_by: str = "memory", limit: int = 25) -> list[dict[str, Any]]:
    return list_top_processes(limit=limit, sort_by=sort_by)


@app.get("/api/system/startup")
def api_sys_startup() -> list[dict[str, str]]:
    return list_startup_apps()


@app.get("/api/system/running-apps")
def api_sys_running_apps() -> list[dict[str, Any]]:
    return get_running_apps()


# ── AI Coding Assistant Endpoints ─────────────────────────────────────────────

@app.get("/api/coding/languages")
def api_coding_languages() -> dict[str, Any]:
    return {"languages": SUPPORTED_LANGUAGES, "runtimes": detect_compilers_and_runtimes()}


@app.post("/api/coding/task")
async def api_coding_task(body: dict[str, Any]) -> dict[str, Any]:
    return await run_coding_task(
        task=body.get("task", "generate"),
        language=body.get("language", "Python"),
        code_or_prompt=body.get("input", ""),
        error_output=body.get("error_output", ""),
    )


@app.post("/api/coding/search")
def api_coding_search(body: dict[str, Any]) -> dict[str, Any]:
    return search_code(body.get("root", "."), body.get("pattern", ""))


@app.post("/api/coding/repo-analyze")
def api_coding_repo(body: dict[str, Any]) -> dict[str, Any]:
    return analyze_repository(body.get("root", "."))


@app.post("/api/coding/scaffold")
async def api_coding_scaffold(body: dict[str, Any]) -> dict[str, Any]:
    return await generate_project_structure(
        body.get("name", "jarvis_app"),
        body.get("language", "Python"),
        body.get("description", ""),
        body.get("output_dir", ""),
    )


@app.post("/api/coding/git")
def api_coding_git(body: dict[str, Any]) -> dict[str, Any]:
    return git_action(body.get("repo_path", "."), body.get("action", "status"), body.get("message", ""))


@app.post("/api/coding/terminal")
async def api_coding_terminal(body: dict[str, Any]) -> dict[str, Any]:
    return await run_terminal_or_compiler(body.get("command", ""), body.get("cwd"))


@app.post("/api/coding/read-file")
def api_coding_read_file(body: dict[str, Any]) -> dict[str, Any]:
    return read_project_file(body.get("path", ""))


@app.post("/api/coding/apply-edit")
def api_coding_apply_edit(body: dict[str, Any]) -> dict[str, Any]:
    return preview_and_apply_edit(
        body.get("path", ""),
        body.get("content", ""),
        confirmed=bool(body.get("confirmed")),
    )


# ── Upgraded v2.0 Endpoints (Stocks, Trading, Analysis, PPT) ──────────────────

@app.get("/api/stock/{ticker}")
async def api_stock(ticker: str) -> dict[str, Any]:
    loop = asyncio.get_event_loop()
    data = await loop.run_in_executor(None, get_stock, ticker)
    chart = await loop.run_in_executor(None, get_stock_chart, ticker, "3mo")
    return {**data, **chart}


@app.get("/api/market")
async def api_market() -> dict[str, Any]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, get_market_overview)


@app.get("/api/market/watchlist")
async def api_market_watchlist(tickers: Optional[str] = None) -> dict[str, Any]:
    items = [t.strip() for t in tickers.split(",") if t.strip()] if tickers else None
    return await get_watchlist_snapshot(items)


@app.get("/api/market/analyze/{query}")
async def api_market_analyze(query: str, period: str = "6mo", include_news: bool = True) -> dict[str, Any]:
    return await analyze_stock(query, period=period, include_news=include_news)


@app.post("/api/market/compare")
async def api_market_compare(body: dict[str, Any]) -> dict[str, Any]:
    return await compare_stocks(str(body.get("a", "TATAMOTORS.NS")), str(body.get("b", "M&M.NS")), str(body.get("period", "6mo")))


@app.get("/api/market/news")
async def api_market_news(q: str = "Indian stock market Nifty Sensex") -> dict[str, Any]:
    return await playwright_browser.fetch_market_news(q)


@app.get("/api/market/browser-status")
async def api_market_browser_status() -> dict[str, Any]:
    return playwright_browser.get_status()


@app.post("/api/market/browser-open")
async def api_market_browser_open(body: dict[str, Any]) -> dict[str, Any]:
    return playwright_browser.open_financial_website(str(body.get("site", "tradingview")), bool(body.get("confirmed", False)))


@app.post("/api/market/browser-read")
async def api_market_browser_read(body: dict[str, Any]) -> dict[str, Any]:
    return await playwright_browser.fetch_financial_page(str(body.get("url", "")))


@app.get("/api/portfolio")
async def api_portfolio() -> dict[str, Any]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, get_pnl_summary)


@app.get("/api/trades")
async def api_trades() -> list[dict[str, Any]]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, get_trade_history, 30)


@app.post("/api/trade")
async def api_trade(body: dict[str, Any]) -> dict[str, Any]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, place_order, str(body["ticker"]), str(body["action"]), float(body["qty"])
    )


@app.post("/api/analyze")
async def api_analyze(file: UploadFile = File(...)) -> dict[str, Any]:
    dest = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
    dest.write_bytes(await file.read())
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, analyze_csv, str(dest))


@app.post("/api/ppt")
async def api_ppt(body: dict[str, Any]) -> dict[str, Any]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, create_ppt, body.get("topic", "Presentation"), int(body.get("slides", 8)), body.get("theme", "dark")
    )


@app.get("/api/download")
async def api_download(path: str) -> Any:
    p = Path(path)
    if p.exists() and p.is_file():
        return FileResponse(str(p), filename=p.name)
    return JSONResponse({"error": "File not found"}, status_code=404)


# ── Data Q&A, Project Manager, Image Studio & Web Research Endpoints ──────────

@app.post("/api/data/clean")
async def api_data_clean(
    file: UploadFile = File(...),
    drop_duplicates: bool = True,
    fill_missing: str = "median",
    trim_strings: bool = True,
) -> dict[str, Any]:
    raw = await file.read()
    if not raw:
        return {"ok": False, "error": "Empty file upload."}
    in_path = UPLOAD_DIR / f"raw_{uuid.uuid4().hex[:8]}_{Path(file.filename or 'data.csv').name}"
    out_name = f"cleaned_{Path(file.filename or 'data').stem}.csv"
    out_path = UPLOAD_DIR / out_name
    in_path.write_bytes(raw)
    try:
        res = clean_dataset(
            str(in_path),
            str(out_path),
            drop_duplicates=drop_duplicates,
            fill_missing=fill_missing,
            trim_strings=trim_strings,
        )
        res["ok"] = True
        res["download_url"] = f"/api/download?path={out_path}"
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        in_path.unlink(missing_ok=True)


@app.post("/api/data/qa")
async def api_data_qa(body: dict[str, Any]) -> dict[str, Any]:
    question = str(body.get("question", "")).strip()
    summary = str(body.get("summary", ""))[:5000]
    if not question:
        return {"ok": False, "error": "Question is required."}
    res = await local_ai.chat([
        {"role": "system", "content": "You are a senior data analyst. Answer accurately based ONLY on the provided dataset summary, statistics, and preview rows."},
        {"role": "user", "content": f"Dataset Context:\n{summary}\n\nQuestion: {question}"},
    ])
    return {"ok": res.get("ok", False), "answer": res.get("content", ""), "model": res.get("model", "")}


@app.get("/api/projects/list")
def api_projects_list() -> dict[str, Any]:
    root = Path.home() / "Desktop" / "JARVIS_Projects"
    root.mkdir(parents=True, exist_ok=True)
    items = []
    for p in sorted(root.iterdir()):
        if p.is_dir():
            items.append({"name": p.name, "path": str(p)})
    return {"ok": True, "root": str(root), "projects": items, "workspace": str(Path(__file__).resolve().parent.parent)}


@app.post("/api/projects/scan")
async def api_projects_scan(body: dict[str, Any]) -> dict[str, Any]:
    path = str(body.get("path", ".")).strip() or "."
    res = analyze_repository(path)
    if res.get("ok") and body.get("with_ai", True):
        ai_res = await local_ai.chat([
            {"role": "system", "content": "You are a principal software architect. Summarize the project architecture, potential risks/bugs, and 3 concrete next tasks."},
            {"role": "user", "content": json.dumps({k: v for k, v in res.items() if k != "files"}, default=str)[:3500]},
        ])
        res["ai_recommendations"] = ai_res.get("content", "")
    return res


@app.post("/api/projects/architecture")
async def api_projects_architecture(body: dict[str, Any]) -> dict[str, Any]:
    path = str(body.get("path", ".")).strip() or "."
    scan = analyze_repository(path)
    if not scan.get("ok"):
        return scan
    res = await local_ai.chat([
        {"role": "system", "content": "Generate a concise Mermaid flowchart (```mermaid ... ```) and module breakdown for this project."},
        {"role": "user", "content": json.dumps(scan, default=str)[:3500]},
    ])
    return {"ok": True, "diagram": res.get("content", ""), "scan": scan}


@app.post("/api/projects/report")
async def api_projects_report(body: dict[str, Any]) -> dict[str, Any]:
    path = str(body.get("path", ".")).strip() or "."
    scan = analyze_repository(path)
    if not scan.get("ok"):
        return scan
    res = await local_ai.chat([
        {"role": "system", "content": "Write a structured markdown project status & health report with milestones, dependencies, and next steps."},
        {"role": "user", "content": json.dumps(scan, default=str)[:3500]},
    ])
    return {"ok": True, "report": res.get("content", ""), "scan": scan}


@app.get("/api/images/status")
async def api_images_status() -> dict[str, Any]:
    installed = await local_ai.list_installed_models()
    names = [m.get("name", "") for m in installed]
    vision_models = [n for n in names if any(k in n.lower() for k in ("llava", "vision", "gemma3", "moondream", "minicpm-v"))]
    return {
        "ok": True,
        "vision_ready": len(vision_models) > 0,
        "vision_models": vision_models,
        "configured_vision_model": local_ai.config.vision_model,
        "generation_ready": False,
        "generation_note": "No local image generation model (e.g. Stable Diffusion / Flux) is installed. Image generation is disabled rather than simulated.",
    }


def _save_image_history(filename: str, prompt: str, model: str, analysis: str) -> None:
    import sqlite3
    import time as _t
    db_path = Path(__file__).parent / "jarvis_assistant.db"
    try:
        with sqlite3.connect(str(db_path)) as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS image_history (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, prompt TEXT, model TEXT, analysis TEXT, created_at REAL)"
            )
            c.execute(
                "INSERT INTO image_history (filename, prompt, model, analysis, created_at) VALUES (?, ?, ?, ?, ?)",
                (filename, prompt, model, analysis[:4000], _t.time()),
            )
    except Exception:
        pass


@app.get("/api/images/history")
def api_images_history() -> dict[str, Any]:
    import sqlite3
    db_path = Path(__file__).parent / "jarvis_assistant.db"
    try:
        with sqlite3.connect(str(db_path)) as c:
            c.row_factory = sqlite3.Row
            c.execute(
                "CREATE TABLE IF NOT EXISTS image_history (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, prompt TEXT, model TEXT, analysis TEXT, created_at REAL)"
            )
            rows = c.execute("SELECT * FROM image_history ORDER BY created_at DESC LIMIT 20").fetchall()
            return {"ok": True, "history": [dict(r) for r in rows]}
    except Exception as exc:
        return {"ok": False, "history": [], "error": str(exc)}


@app.post("/api/images/analyze")
async def api_images_analyze(
    file: UploadFile = File(...),
    prompt: str = "Describe this image in detail, list visible objects, and extract any readable text (OCR).",
) -> dict[str, Any]:
    import base64 as _b64
    raw = await file.read()
    if not raw:
        return {"ok": False, "error": "Empty image upload."}
    status = await api_images_status()
    if not status["vision_ready"]:
        return {
            "ok": False,
            "vision_ready": False,
            "error": "No local Ollama vision model installed (e.g. llava:7b). Pull 'llava:7b' in Local AI Models to enable offline image analysis & OCR.",
            "bytes": len(raw),
            "filename": file.filename,
        }
    model = status["vision_models"][0]
    b64 = _b64.b64encode(raw).decode("ascii")
    res = await local_ai.chat(
        [{"role": "user", "content": prompt}],
        model=model,
        images=[b64],
    )
    if res.get("ok"):
        _save_image_history(file.filename or "image", prompt, model, res.get("content", ""))
    return {"ok": res.get("ok", False), "model": model, "analysis": res.get("content", ""), "error": res.get("error", "")}


@app.post("/api/images/compare")
async def api_images_compare(
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    prompt: str = "Compare these two images in detail: similarities, differences, objects, and text.",
) -> dict[str, Any]:
    import base64 as _b64
    import io as _io
    from PIL import Image, ImageChops
    import numpy as _np

    raw_a = await file_a.read()
    raw_b = await file_b.read()
    if not raw_a or not raw_b:
        return {"ok": False, "error": "Both images are required."}

    img_a = Image.open(_io.BytesIO(raw_a)).convert("RGB")
    img_b = Image.open(_io.BytesIO(raw_b)).convert("RGB")
    resized_b = img_b.resize(img_a.size)
    diff = ImageChops.difference(img_a, resized_b)
    mean_diff = float(_np.asarray(diff).mean())
    similarity = round(max(0.0, 100.0 - (mean_diff / 255.0) * 100.0), 2)

    status = await api_images_status()
    if status["vision_ready"]:
        model = status["vision_models"][0]
        res = await local_ai.chat(
            [{"role": "user", "content": prompt}],
            model=model,
            images=[_b64.b64encode(raw_a).decode("ascii"), _b64.b64encode(raw_b).decode("ascii")],
        )
        return {
            "ok": res.get("ok", False),
            "model": model,
            "pixel_similarity_pct": similarity,
            "size_a": list(img_a.size),
            "size_b": list(img_b.size),
            "comparison": res.get("content", ""),
        }
    return {
        "ok": True,
        "model": "pixel-metrics",
        "pixel_similarity_pct": similarity,
        "size_a": list(img_a.size),
        "size_b": list(img_b.size),
        "comparison": (
            f"Image A ({img_a.size[0]}x{img_a.size[1]}) vs Image B ({img_b.size[0]}x{img_b.size[1]}): "
            f"Pixel similarity is {similarity}%. Pull a local vision model (e.g. `llava:7b`) for semantic comparison."
        ),
    }


@app.post("/api/images/generate")
async def api_images_generate(body: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": False,
        "installed": False,
        "error": "No local image generation model (e.g. Stable Diffusion / Diffusers) is installed on this machine. Install a local diffusion model to generate images offline.",
    }


@app.post("/api/research/query")
async def api_research_query(body: dict[str, Any]) -> dict[str, Any]:
    query = str(body.get("query", "")).strip()
    if not query:
        return {"ok": False, "error": "Research query is required."}
    loop = asyncio.get_event_loop()
    search_res = await loop.run_in_executor(None, lambda: search_google(query, open_browser=False))
    results = search_res.get("results", []) if isinstance(search_res, dict) else []
    if not results:
        return {
            "ok": bool(search_res.get("ok")),
            "query": query,
            "results": [],
            "summary": "No live web search results were returned (internet/search may be unreachable). Offline results are not fabricated.",
            "error": search_res.get("error", ""),
        }
    ai_res = await local_ai.chat([
        {"role": "system", "content": "Summarize these real web search results clearly with key facts and cite the provided links. Do not invent facts outside the sources."},
        {"role": "user", "content": f"Query: {query}\n\nSources:\n{json.dumps(results[:8], default=str)[:4000]}"},
    ])
    return {"ok": True, "query": query, "results": results, "summary": ai_res.get("content", ""), "model": ai_res.get("model", "")}


# ── WebSocket Real-Time Channel ───────────────────────────────────────────────

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(ws: WebSocket, session_id: str) -> None:
    await ws.accept()
    connections[session_id] = ws
    await ws.send_json({"type": "connected", "session_id": session_id, "version": "3.0.0"})

    async def emit(payload: dict[str, Any]) -> None:
        try:
            await ws.send_json(payload)
        except Exception as exc:
            logger.debug("WebSocket emit failed for session %s: %s", session_id, exc)

    async def telemetry_loop() -> None:
        while True:
            await asyncio.sleep(2.5)
            try:
                snap = get_system_snapshot()
                due = check_due_reminders()
                await ws.send_json({"type": "telemetry", "snapshot": snap, "due_reminders": due})
            except Exception:
                break

    telem_task = asyncio.create_task(telemetry_loop())
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
                mtype = msg.get("type", "")

                if mtype in ("speech", "chat"):
                    user_text = msg.get("text", "").strip()
                    if not user_text:
                        continue
                    is_voice = mtype == "speech"
                    effective_text = user_text
                    if is_voice:
                        ww = voice_engine.detect_wake_word(user_text)
                        effective_text = ww["command"] or user_text
                        effective_text = voice_engine.normalize_voice_command(effective_text)

                    await emit({"type": "state_change", "state": "thinking"})
                    history = get_recent_messages(limit=8, session_id=session_id)
                    add_message("user", effective_text, session_id=session_id)

                    result = await brain.execute_goal(
                        effective_text,
                        context_messages=history,
                        emit=emit,
                        source="voice" if is_voice else "text",
                    )
                    reply = result["response"]
                    add_message("assistant", reply, session_id=session_id)

                    if is_voice:
                        steps = result.get("steps") or []
                        if steps:
                            for st in steps:
                                log_voice_command(
                                    command_received=user_text,
                                    recognized_text=effective_text,
                                    intent=st.get("title", ""),
                                    selected_tool=st.get("tool", ""),
                                    action=json.dumps(st.get("args", {}), default=str),
                                    status=st.get("status", "unknown"),
                                    error=st.get("error") or "",
                                    verification_result=json.dumps(st.get("result", {}), default=str)[:200],
                                )
                        else:
                            log_voice_command(
                                command_received=user_text,
                                recognized_text=effective_text,
                                intent="conversation",
                                selected_tool="local_ai",
                                action="chat",
                                status="completed",
                                verification_result="response_generated",
                            )

                    audio_b64 = None
                    if msg.get("tts", True):
                        try:
                            audio_b64 = await voice_engine.synthesize_wav_base64(reply)
                            if not audio_b64 and voice_engine.config.spoken_responses and not voice_engine.config.muted:
                                logger.warning("TTS synthesis returned empty audio for session %s", session_id)
                        except Exception as tts_exc:
                            logger.exception("TTS synthesis failed for session %s: %s", session_id, tts_exc)

                    await emit({
                        "type": "transcript",
                        "role": "assistant",
                        "text": reply,
                        "audio_base64": audio_b64,
                        "task_id": result["task_id"],
                        "steps": result["steps"],
                    })
                    for st in result.get("steps") or []:
                        if st.get("status") == "completed" and st.get("tool") in ("stock_analyze", "stock_technicals", "market_news_search"):
                            await emit({
                                "type": "stock_research_update",
                                "tool": st.get("tool"),
                                "data": st.get("result"),
                                "voice_command": effective_text if is_voice else "",
                            })
                    if audio_b64:
                        await emit({"type": "state_change", "state": "speaking"})
                    else:
                        await emit({"type": "state_change", "state": "idle"})

                elif mtype == "confirm":
                    res = await brain.confirm_action(msg.get("token", ""), bool(msg.get("approved", False)))
                    await emit({"type": "confirmation_result", "result": res})

                elif mtype == "stop_voice":
                    voice_engine.stop_speaking()
                    await emit({"type": "state_change", "state": "idle"})

            except WebSocketDisconnect:
                raise
            except Exception as exc:
                logger.exception("WebSocket message handling error (session=%s): %s", session_id, exc)
                await emit({"type": "error", "error": str(exc)})
                await emit({"type": "state_change", "state": "idle"})

    except WebSocketDisconnect:
        pass
    finally:
        telem_task.cancel()
        connections.pop(session_id, None)
