"""
brain.py — Central JARVIS AI Brain & Autonomous Task Orchestrator.
Provides goal understanding, multi-step task planning, tool selection,
parallel & sequential execution, error detection/recovery/retry,
background task management, self-diagnostics, and agent coordination.
"""
from __future__ import annotations

import ast
import asyncio
import json
import logging
import math
import operator
import re
import sqlite3
from pathlib import Path

logger = logging.getLogger("jarvis.brain")
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable, Optional

from local_ai import local_ai

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, str]
    handler: ToolHandler
    sensitive: bool = False
    category: str = "general"


@dataclass
class PlanStep:
    id: str
    title: str
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    priority: int = 1
    parallel_group: int = 0
    retries: int = 1
    status: str = "pending"  # pending | running | completed | failed | awaiting_confirmation | skipped
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    duration_ms: int = 0


@dataclass
class TaskExecution:
    task_id: str
    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "planning"  # planning | running | completed | failed | cancelled
    created_at: float = field(default_factory=time.time)
    finished_at: Optional[float] = None
    summary: str = ""


class JarvisBrain:
    """Central task orchestrator connecting all JARVIS modules."""

    def __init__(self) -> None:
        self.tools: dict[str, ToolSpec] = {}
        self.tasks: dict[str, TaskExecution] = {}
        self.background_jobs: dict[str, asyncio.Task[Any]] = {}
        self.pending_confirmations: dict[str, dict[str, Any]] = {}
        self._history_db = Path(__file__).parent / "jarvis_assistant.db"
        self._init_history_db()

    def _init_history_db(self) -> None:
        try:
            with sqlite3.connect(str(self._history_db)) as c:
                c.execute(
                    """
                    CREATE TABLE IF NOT EXISTS brain_task_history (
                        task_id     TEXT PRIMARY KEY,
                        goal        TEXT NOT NULL,
                        intent      TEXT NOT NULL DEFAULT 'conversation',
                        status      TEXT NOT NULL,
                        steps_json  TEXT NOT NULL,
                        summary     TEXT NOT NULL DEFAULT '',
                        created_at  REAL NOT NULL,
                        finished_at REAL
                    )
                    """
                )
        except Exception as exc:
            logger.warning("Could not init brain_task_history: %s", exc)

    def _save_task_history(self, execution: TaskExecution, intent: str = "conversation") -> None:
        try:
            with sqlite3.connect(str(self._history_db)) as c:
                c.execute(
                    """
                    INSERT OR REPLACE INTO brain_task_history
                    (task_id, goal, intent, status, steps_json, summary, created_at, finished_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        execution.task_id,
                        execution.goal,
                        intent,
                        execution.status,
                        json.dumps([asdict(s) for s in execution.steps], default=str),
                        execution.summary[:4000],
                        execution.created_at,
                        execution.finished_at,
                    ),
                )
        except Exception as exc:
            logger.debug("Failed to save task history: %s", exc)

    def classify_intent(self, goal: str) -> str:
        """Classify user request into one of the 14 JARVIS v4.0 intent categories."""
        g = (goal or "").lower().strip()
        if any(k in g for k in ("calculate", "compute", "evaluate", "what is ")) and re.search(r"\d+\s*[\+\-\*\/\^%]\s*\d+", g):
            return "calculations"
        if any(k in g for k in ("remember", "memory", "forget", "what did i tell you", "my preference")):
            return "memory_retrieval"
        if any(k in g for k in ("screenshot", "volume", "mute", "unmute", "brightness", "lock my", "lock windows", "shutdown", "restart", "open chrome", "open notepad", "open vscode", "open visual studio", "open whatsapp", "open word", "open excel", "open antigravity", "open powershell", "flutter", "switch to", "minimize", "maximize", "running applications", "running apps", "clipboard", "selected file", "my screen")):
            return "windows_control"
        if any(k in g for k in ("cpu", "ram", "gpu", "battery", "disk", "network", "system status", "system health", "system monitor", "temperature")):
            return "system_monitoring"
        if any(k in g for k in ("search my computer", "find file", "rename file", "move file", "copy file", "organize folder", "downloads folder", "documents folder", "desktop folder", "duplicate files")):
            return "file_management"
        if any(k in g for k in ("csv", "xlsx", "excel", "dataset", "correlation", "outlier", "forecast", "histogram", "data analysis")):
            return "data_analysis"
        if any(k in g for k in ("analyze my project", "scan project", "architecture", "dependencies", "git status", "project plan", "scaffold")):
            return "project_analysis"
        if any(k in g for k in ("image", "ocr", "picture", "photo", "describe this image", "generate image")):
            return "image_analysis"
        if any(k in g for k in ("write code", "debug", "refactor", "unit test", "python", "typescript", "javascript", "flutter", "java", "c++", "compile")):
            return "coding"
        if any(k in g for k in ("pdf", "docx", "document", "summarize", "rag", "indexed")):
            return "document_analysis"
        if any(k in g for k in ("search google", "search youtube", "research", "news", "latest on", "look up")):
            return "web_research"
        if any(k in g for k in ("type ", "click ", "shortcut", "automate", "schedule", "every day", "workflow")):
            return "automation"
        if any(k in g for k in ("create a ", "build a ", "task ", "plan ")):
            return "task_execution"
        return "conversation"

    def register_tool(
        self,
        name: str,
        description: str,
        parameters: dict[str, str],
        handler: ToolHandler,
        sensitive: bool = False,
        category: str = "general",
    ) -> None:
        self.tools[name] = ToolSpec(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler,
            sensitive=sensitive,
            category=category,
        )

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
                "sensitive": t.sensitive,
                "category": t.category,
            }
            for t in self.tools.values()
        ]

    # ── Planning ──────────────────────────────────────────────────────────────

    async def plan_goal(
        self,
        goal: str,
        context_messages: Optional[list[dict[str, str]]] = None,
        source: str = "text",
    ) -> list[PlanStep]:
        """Decompose a user request into executable steps using the local LLM or fast heuristic."""
        tool_catalog = "\n".join(
            f"- {t.name} ({t.category}): {t.description} | args: {json.dumps(t.parameters)}"
            for t in self.tools.values()
        )
        system_prompt = (
            "You are JARVIS Brain, an autonomous Windows desktop task planner. "
            "Given a user goal and available tools, output ONLY valid JSON with key 'steps': "
            "a list of objects {title, tool, args, priority, parallel_group}. "
            "Use parallel_group (0, 1, 2...) to run independent steps in parallel. "
            "If no tool is needed (pure conversation/question), return {'steps': []}.\n"
            f"Available tools:\n{tool_catalog}"
        )
        msgs = [{"role": "system", "content": system_prompt}]
        if context_messages:
            msgs.extend(context_messages[-4:])
        msgs.append({"role": "user", "content": goal})

        res = await local_ai.chat(msgs, temperature=0.1, json_mode=True)
        if res.get("ok") and res.get("content"):
            try:
                parsed = self._extract_json(res["content"])
                raw_steps = parsed.get("steps", [])
                steps: list[PlanStep] = []
                for idx, item in enumerate(raw_steps[:12]):
                    tool_name = str(item.get("tool", ""))
                    if source == "voice" and tool_name == "code_run":
                        continue  # Never execute unrestricted shell commands from voice
                    if tool_name in self.tools:
                        steps.append(
                            PlanStep(
                                id=f"step-{idx+1}",
                                title=str(item.get("title", tool_name)),
                                tool=tool_name,
                                args=item.get("args") or {},
                                priority=int(item.get("priority", 1)),
                                parallel_group=int(item.get("parallel_group", idx)),
                            )
                        )
                if steps:
                    return steps
            except Exception:
                pass

        # Fast deterministic fallback if local LLM is offline or returned no structured plan
        return self._heuristic_plan(goal, source=source)

    def _extract_json(self, text: str) -> dict[str, Any]:
        text = text.strip()
        try:
            return json.loads(text)
        except Exception:
            match = re.search(r"\{[\s\S]*\}", text)
            if match:
                return json.loads(match.group(0))
        return {"steps": []}

    def _heuristic_plan(self, goal: str, source: str = "text") -> list[PlanStep]:
        """Parse single or multi-step natural language commands into ordered PlanSteps."""
        raw_goal = goal.strip().rstrip(".?!")
        g_full = raw_goal.lower()

        # 0. Stock Comparison (check before splitting on 'and')
        m_cmp = re.match(
            r"^(?:compare|difference\s+between)\s+(.+?)\s+(?:and|vs\.?|versus|with)\s+(.+?)(?:\s+stocks?|\s+shares?)?$",
            raw_goal,
            flags=re.IGNORECASE,
        )
        if m_cmp and "stock_compare" in self.tools:
            a = m_cmp.group(1).strip()
            b = m_cmp.group(2).strip()
            return [
                PlanStep(
                    id="step-1",
                    title=f"Compare {a} vs {b}",
                    tool="stock_compare",
                    args={"a": a, "b": b},
                    parallel_group=0,
                )
            ]

        # 0b. Stock Market News (check before generic search/file search)
        if any(k in g_full for k in ("stock market news", "market news", "indian stock market", "share market news")) and "market_news_search" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Search financial market news",
                    tool="market_news_search",
                    args={"query": raw_goal},
                    parallel_group=0,
                )
            ]

        # 0c. Financial Websites (TradingView, NSE, BSE, Moneycontrol, Economic Times)
        m_fin_site = re.match(
            r"^(?:open|launch|go\s+to|visit)\s+(tradingview|nse(?:\s+india)?|bse(?:\s+india)?|moneycontrol|economic\s+times|et\s+markets|yahoo\s+finance|screener)\b",
            g_full,
        )
        if m_fin_site and "browser_open_financial" in self.tools:
            site = m_fin_site.group(1).strip()
            return [
                PlanStep(
                    id="step-1",
                    title=f"Open {site.title()}",
                    tool="browser_open_financial",
                    args={"site": site},
                    parallel_group=0,
                )
            ]

        # 0d. Stock / Index Analysis, Technicals, RSI, Support & Resistance
        m_tech = re.match(
            r"^(?:check|show|explain|what\s+is|get)\s+(?:the\s+)?(?:technical\s+indicators?|technicals|rsi|macd|ema|sma|vwap|support\s+and\s+resistance|support\s*&\s*resistance)\s+(?:of|for)\s+(.+)$",
            raw_goal,
            flags=re.IGNORECASE,
        )
        if not m_tech:
            m_tech = re.match(
                r"^(?:check|show|get)\s+(.+?)\s+(?:technical\s+indicators?|technicals|rsi|macd|support\s+and\s+resistance)$",
                raw_goal,
                flags=re.IGNORECASE,
            )
        if m_tech and "stock_technicals" in self.tools:
            sym = m_tech.group(1).strip()
            return [
                PlanStep(
                    id="step-1",
                    title=f"Technical analysis: {sym}",
                    tool="stock_technicals",
                    args={"query": sym, "question": raw_goal},
                    parallel_group=0,
                )
            ]

        m_analyze = re.match(
            r"^(?:analy[sz]e|research|evaluate|review|check\s+stock)\s+(.+?)(?:\s+for\s+(tomorrow|next\s+week|swing|long\s+term|intraday))?$",
            raw_goal,
            flags=re.IGNORECASE,
        )
        if m_analyze and "stock_analyze" in self.tools:
            sym = m_analyze.group(1).strip()
            horizon = (m_analyze.group(2) or "short-to-medium term").strip()
            if sym.lower() in ("this stock", "this", "the stock", "market"):
                sym = "Nifty 50"
            return [
                PlanStep(
                    id="step-1",
                    title=f"Analyze {sym}",
                    tool="stock_analyze",
                    args={"query": sym, "horizon": horizon},
                    parallel_group=0,
                )
            ]

        # 0e. Advanced Windows Application Control & Automation Commands
        # "Open Chrome and search Google [for ...]"
        m_chrome_google = re.match(
            r"^(?:open\s+chrome\s+(?:and\s+)?search\s+google(?:\s+for)?\s*(.*)|search\s+google\s+(?:in\s+chrome\s+)?for\s+(.*))$",
            g_full,
        )
        if m_chrome_google and "browser_search_google" in self.tools:
            q = (m_chrome_google.group(1) or m_chrome_google.group(2) or "Google").strip() or "Google"
            return [
                PlanStep(
                    id="step-1",
                    title=f"Open Chrome and search Google for '{q}'",
                    tool="browser_search_google",
                    args={"query": q},
                    parallel_group=0,
                )
            ]

        # "Copy and paste text"
        if ("copy and paste" in g_full or "copy paste" in g_full) and "win_copy" in self.tools and "win_paste" in self.tools:
            return [
                PlanStep(id="step-1", title="Copy selected text", tool="win_copy", args={}, parallel_group=0),
                PlanStep(id="step-2", title="Paste copied text", tool="win_paste", args={}, parallel_group=1),
            ]

        # "Switch between applications"
        if any(k in g_full for k in ("switch between applications", "switch between apps", "switch applications", "switch app")) and "win_manage_window" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Switch between applications",
                    tool="win_manage_window",
                    args={"title_query": "", "action": "focus"},
                    parallel_group=0,
                )
            ]

        # "Minimize or maximize a window"
        if ("minimize or maximize" in g_full or "maximize or minimize" in g_full) and "win_manage_window" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Toggle window state",
                    tool="win_manage_window",
                    args={"title_query": "", "action": "maximize"},
                    parallel_group=0,
                )
            ]

        # "Increase or decrease volume"
        if ("increase or decrease volume" in g_full or "raise or lower volume" in g_full or "volume up or down" in g_full) and "win_volume" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Adjust Windows volume",
                    tool="win_volume",
                    args={"action": "up"},
                    parallel_group=0,
                )
            ]

        # "Write a report in Word"
        m_word_rep = re.match(r"^(?:write|create|draft|generate)\s+(?:a\s+)?report(?:\s+in\s+word)?(?:\s+(?:about|on|for)\s+(.+))?$", raw_goal, re.IGNORECASE)
        if (m_word_rep or "write a report in word" in g_full or "report in word" in g_full) and "win_word_report" in self.tools:
            topic = m_word_rep.group(1).strip() if (m_word_rep and m_word_rep.group(1)) else "Executive Summary & Project Overview"
            return [
                PlanStep(
                    id="step-1",
                    title=f"Write report in Word: {topic}",
                    tool="win_word_report",
                    args={"topic": topic},
                    parallel_group=0,
                )
            ]

        # "Create an Excel spreadsheet"
        m_excel_rep = re.match(r"^(?:create|make|generate)\s+(?:an?\s+)?(?:excel\s+)?spreadsheet(?:\s+(?:for|about|named)\s+(.+))?$", raw_goal, re.IGNORECASE)
        if (m_excel_rep or "create an excel spreadsheet" in g_full or "excel spreadsheet" in g_full) and "win_excel_create" in self.tools:
            title = m_excel_rep.group(1).strip() if (m_excel_rep and m_excel_rep.group(1)) else "Data & Financial Summary"
            return [
                PlanStep(
                    id="step-1",
                    title=f"Create Excel spreadsheet: {title}",
                    tool="win_excel_create",
                    args={"title": title},
                    parallel_group=0,
                )
            ]

        # "Open my Flutter project"
        if ("open my flutter project" in g_full or "open flutter project" in g_full) and "win_open_flutter" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Open Flutter project in Antigravity/IDE",
                    tool="win_open_flutter",
                    args={},
                    parallel_group=0,
                )
            ]

        # "Run my Flutter application"
        if ("run my flutter application" in g_full or "run flutter application" in g_full or "run flutter app" in g_full or "run my flutter app" in g_full) and "win_flutter_run" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Run Flutter application",
                    tool="win_flutter_run",
                    args={},
                    parallel_group=0,
                )
            ]

        # "Check my project errors"
        if ("check my project errors" in g_full or "check project errors" in g_full or "check errors in project" in g_full or "project errors" in g_full) and "win_flutter_errors" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Check project errors and diagnostics",
                    tool="win_flutter_errors",
                    args={},
                    parallel_group=0,
                )
            ]

        # "Read the currently selected file"
        if ("read the currently selected file" in g_full or "read selected file" in g_full or "read current file" in g_full or "read selected text" in g_full) and "win_read_selected_file" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Read currently selected file or text",
                    tool="win_read_selected_file",
                    args={},
                    parallel_group=0,
                )
            ]

        # "Explain what is displayed on my screen"
        if ("explain what is displayed on my screen" in g_full or "what is displayed on my screen" in g_full or "explain my screen" in g_full or "describe my screen" in g_full or "what is on my screen" in g_full or "explain screen" in g_full) and "win_analyze_screen" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Explain what is displayed on screen",
                    tool="win_analyze_screen",
                    args={"question": "Explain what is displayed on my screen in detail."},
                    parallel_group=0,
                )
            ]

        # "Fill in a form"
        if ("fill in a form" in g_full or "fill form" in g_full or "fill in the form" in g_full or "fill out form" in g_full) and "win_browser_form" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Fill in form",
                    tool="win_browser_form",
                    args={"fields": {"name": "User", "notes": "Completed by Jarvis"}},
                    parallel_group=0,
                )
            ]

        # "Prepare a WhatsApp message"
        m_prep_wa = re.match(r"^(?:prepare|draft)\s+(?:a\s+)?whatsapp\s+message(?:\s+to\s+([a-z0-9 _-]+))?(?:\s+(?:saying|with)\s+(.+))?$", raw_goal, re.IGNORECASE)
        if (m_prep_wa or "prepare a whatsapp message" in g_full or "draft a whatsapp message" in g_full) and "whatsapp_open_chat" in self.tools:
            contact = m_prep_wa.group(1).strip() if (m_prep_wa and m_prep_wa.group(1)) else "contact"
            return [
                PlanStep(
                    id="step-1",
                    title=f"Prepare WhatsApp message for {contact}",
                    tool="whatsapp_open_chat",
                    args={"contact": contact},
                    parallel_group=0,
                )
            ]

        # "Find a file on my computer"
        m_find_pc = re.match(r"^(?:find|search\s+for)\s+(?:a\s+)?file(?:\s+on\s+my\s+computer)?(?:\s+(?:named|called)\s+(.+))?$", raw_goal, re.IGNORECASE)
        if (m_find_pc or "find a file on my computer" in g_full or "find file on computer" in g_full) and "win_find_file" in self.tools:
            fn = m_find_pc.group(1).strip() if (m_find_pc and m_find_pc.group(1)) else ""
            return [
                PlanStep(
                    id="step-1",
                    title=f"Find file on computer: {fn or 'all'}",
                    tool="win_find_file",
                    args={"query": fn},
                    parallel_group=0,
                )
            ]

        # "Create a folder"
        m_mk_fold = re.match(r"^(?:create|make)\s+(?:a\s+)?folder(?:\s+(?:named|called)\s+(.+))?$", raw_goal, re.IGNORECASE)
        if (m_mk_fold or "create a folder" in g_full or "create folder" in g_full) and "win_create_folder" in self.tools:
            f_name = m_mk_fold.group(1).strip() if (m_mk_fold and m_mk_fold.group(1)) else "New Folder"
            return [
                PlanStep(
                    id="step-1",
                    title=f"Create folder '{f_name}'",
                    tool="win_create_folder",
                    args={"folder_name": f_name},
                    parallel_group=0,
                )
            ]

        # "Rename a file"
        m_rn_file = re.match(r"^(?:rename|change\s+name\s+of)\s+(?:a\s+)?file(?:\s+(.+?)\s+to\s+(.+))?$", raw_goal, re.IGNORECASE)
        if (m_rn_file or "rename a file" in g_full or "rename file" in g_full) and "win_rename_file" in self.tools:
            src = m_rn_file.group(1).strip() if (m_rn_file and m_rn_file.group(1)) else ""
            dst = m_rn_file.group(2).strip() if (m_rn_file and m_rn_file.group(2)) else ""
            return [
                PlanStep(
                    id="step-1",
                    title=f"Rename file {src} to {dst}",
                    tool="win_rename_file",
                    args={"src": src, "new_name": dst},
                    parallel_group=0,
                )
            ]

        # "Open a folder"
        if (g_full in ("open a folder", "open folder", "open my folder", "open folders") or g_full.startswith("open folder")) and "win_open_folder" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Open Downloads folder",
                    tool="win_open_folder",
                    args={"folder": "downloads"},
                    parallel_group=0,
                )
            ]

        # "Open PowerShell"
        if ("open powershell" in g_full or "launch powershell" in g_full) and "win_launch_app" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Open PowerShell",
                    tool="win_launch_app",
                    args={"name": "powershell"},
                    parallel_group=0,
                )
            ]

        # "Open Antigravity"
        if ("open antigravity" in g_full or "launch antigravity" in g_full or "start antigravity" in g_full) and "win_launch_app" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Open Antigravity",
                    tool="win_launch_app",
                    args={"name": "antigravity"},
                    parallel_group=0,
                )
            ]

        # "Lock Windows"
        if ("lock windows" in g_full or "lock my pc" in g_full or "lock computer" in g_full) and "win_power" in self.tools:
            return [
                PlanStep(
                    id="step-1",
                    title="Lock Windows workstation",
                    tool="win_power",
                    args={"action": "lock"},
                    parallel_group=0,
                )
            ]

        # Split compound multi-step sentences (e.g. "Open Chrome and search Google for AI")
        clauses = [
            c.strip()
            for c in re.split(r"\s+(?:and then|then|and)\s+", goal.strip(), flags=re.IGNORECASE)
            if c.strip()
        ]
        if not clauses:
            clauses = [goal.strip()]

        steps: list[PlanStep] = []
        last_app = ""
        for idx, clause in enumerate(clauses):
            g = clause.lower().strip()
            step_id = f"step-{len(steps)+1}"

            # 1. Google Search
            m_google = re.match(r"^(?:search\s+google\s+for|google\s+search|search\s+for|google)\s+(.+)$", g)
            if m_google and "browser_search_google" in self.tools:
                q = clause[m_google.start(1):].strip()
                steps.append(PlanStep(id=step_id, title=f"Search Google for '{q}'", tool="browser_search_google", args={"query": q}, parallel_group=idx))
                continue

            # 1b. Open Windows folder (Downloads, Desktop, Documents, Pictures)
            m_folder = re.match(r"^(?:open|show)\s+(?:my\s+)?(downloads|desktop|documents|pictures|videos|music)(?:\s+folder)?$", g)
            if m_folder and "win_open_folder" in self.tools:
                folder_name = m_folder.group(1).strip()
                steps.append(PlanStep(id=step_id, title=f"Open {folder_name.title()} folder", tool="win_open_folder", args={"folder": folder_name}, parallel_group=idx))
                continue

            # 1c. Create / Show / Analyze Project
            m_proj_new = re.match(r"^(?:create|make|scaffold)\s+(?:a\s+)?(?:new\s+)?(?:(\w+)\s+)?project(?:\s+(?:named|called)\s+([a-z0-9_-]+))?(?:\s+with\s+(.+))?$", g)
            if m_proj_new and "project_scaffold" in self.tools:
                tpl = m_proj_new.group(1) or "python"
                pname = m_proj_new.group(2) or "jarvis_project"
                steps.append(PlanStep(id=step_id, title=f"Create {tpl} project '{pname}'", tool="project_scaffold", args={"name": pname, "template": tpl}, parallel_group=idx))
                continue

            if re.match(r"^(?:show|analyze|scan)\s+(?:my\s+|this\s+)?project\b", g) and "project_analyze" in self.tools:
                steps.append(PlanStep(id=step_id, title="Analyze current project", tool="project_analyze", args={"path": "."}, parallel_group=idx))
                continue

            # 2. YouTube Search
            m_yt = re.match(r"^(?:search\s+youtube\s+for|youtube\s+search|search\s+for\s+youtube)\s+(.+)$", g)
            if m_yt and "browser_search_youtube" in self.tools:
                q = clause[m_yt.start(1):].strip()
                steps.append(PlanStep(id=step_id, title=f"Search YouTube for '{q}'", tool="browser_search_youtube", args={"query": q}, parallel_group=idx))
                continue

            # 3. WhatsApp send / draft / open chat
            m_wa_send = re.match(r"^(?:send\s+(?:a\s+)?whatsapp\s+message\s+to|message|send)\s+([a-z0-9 _-]+?)(?:\s+saying|\s*:\s*|\s+a\s+whatsapp\s+message\s+saying)\s+(.+)$", clause, re.IGNORECASE)
            if m_wa_send and "whatsapp_send" in self.tools:
                contact = m_wa_send.group(1).strip()
                msg = m_wa_send.group(2).strip()
                steps.append(PlanStep(id=step_id, title=f"Send WhatsApp to {contact}", tool="whatsapp_send", args={"contact": contact, "message": msg}, parallel_group=idx))
                continue

            m_wa_chat = re.match(r"^(?:open\s+whatsapp\s+chat\s+with|draft\s+(?:a\s+)?(?:whatsapp\s+)?message\s+to)\s+(.+)$", clause, re.IGNORECASE)
            if m_wa_chat and "whatsapp_open_chat" in self.tools:
                contact = m_wa_chat.group(1).strip()
                steps.append(PlanStep(id=step_id, title=f"Open WhatsApp chat with {contact}", tool="whatsapp_open_chat", args={"contact": contact}, parallel_group=idx))
                continue

            # 4. Typing & Shortcuts
            m_type = re.match(r"^(?:type|write|dictate)\s+(.+?)(?:\s+into\s+([a-z0-9 _-]+))?$", clause, re.IGNORECASE)
            if m_type and "win_type" in self.tools:
                txt = m_type.group(1).strip().strip('"\'')
                target = (m_type.group(2) or last_app or "").strip()
                steps.append(PlanStep(id=step_id, title=f"Type into {target or 'active window'}", tool="win_type", args={"text": txt, "target_window": target}, parallel_group=idx))
                continue

            # 4b. Window switching / management ("switch to Notepad", "minimize Chrome")
            m_wswitch = re.match(r"^(?:switch\s+to|focus|bring\s+up)\s+(.+)$", g)
            if m_wswitch and "win_manage_window" in self.tools:
                wname = clause[m_wswitch.start(1):].strip()
                steps.append(PlanStep(id=step_id, title=f"Switch to {wname}", tool="win_manage_window", args={"title_query": wname, "action": "focus"}, parallel_group=idx))
                last_app = wname
                continue
            m_wact = re.match(r"^(minimize|maximize|restore)\s+(.+)$", g)
            if m_wact and "win_manage_window" in self.tools:
                act, wname = m_wact.group(1), clause[m_wact.start(2):].strip()
                steps.append(PlanStep(id=step_id, title=f"{act.title()} {wname}", tool="win_manage_window", args={"title_query": wname, "action": act}, parallel_group=idx))
                continue

            # 4c. Running applications
            if any(k in g for k in ("running applications", "running apps", "open apps", "open windows")) and "win_running_apps" in self.tools:
                steps.append(PlanStep(id=step_id, title="List running applications", tool="win_running_apps", args={}, parallel_group=idx))
                continue

            # 4d. Memory save & search
            m_mem_add = re.match(r"^(?:remember\s+that|save\s+memory|note\s+that)\s+(.+)$", clause, re.IGNORECASE)
            if m_mem_add and "memory_save" in self.tools:
                fact = m_mem_add.group(1).strip()
                steps.append(PlanStep(id=step_id, title="Save to local memory", tool="memory_save", args={"content": fact, "scope": "long_term", "title": fact[:40]}, parallel_group=idx))
                continue
            m_mem_search = re.match(r"^(?:what\s+do\s+you\s+remember\s+about|search\s+memory\s+for|recall)\s+(.+)$", clause, re.IGNORECASE)
            if m_mem_search and "memory_search" in self.tools:
                q = m_mem_search.group(1).strip()
                steps.append(PlanStep(id=step_id, title=f"Search memory: {q}", tool="memory_search", args={"query": q}, parallel_group=idx))
                continue

            # 4e. Safe math calculation
            m_calc = re.match(r"^(?:calculate|compute|evaluate)\s+(.+)$", clause, re.IGNORECASE)
            if not m_calc and re.match(r"^(?:what\s+is\s+)?[\d\.\s\+\-\*\/\(\)\^%]+$", g) and re.search(r"[\+\-\*\/\^%]", g):
                m_calc = re.match(r"^(?:what\s+is\s+)?(.+)$", clause, re.IGNORECASE)
            if m_calc and "calc_eval" in self.tools:
                expr = m_calc.group(1).strip()
                steps.append(PlanStep(id=step_id, title=f"Calculate {expr}", tool="calc_eval", args={"expression": expr}, parallel_group=idx))
                continue

            shortcut_phrases = {
                "copy this text": "copy", "copy": "copy",
                "paste the text": "paste", "paste": "paste",
                "select all": "select_all", "undo": "undo", "redo": "redo",
                "press enter": "enter", "press escape": "escape",
                "delete selected text": "delete",
                "open a new tab": "new_tab", "new tab": "new_tab",
                "close the current tab": "close_tab", "close tab": "close_tab",
                "refresh": "refresh", "go back": "back", "go forward": "forward",
                "switch tabs": "switch_tab", "scroll up": "scroll_up", "scroll down": "scroll_down",
                "scroll to the top": "scroll_top", "scroll to the bottom": "scroll_bottom",
            }
            if g in shortcut_phrases and "win_shortcut" in self.tools:
                sc = shortcut_phrases[g]
                steps.append(PlanStep(id=step_id, title=f"Shortcut: {sc}", tool="win_shortcut", args={"shortcut": sc}, parallel_group=idx))
                continue

            # 5. Browser result & summarize
            if any(k in g for k in ("first search result", "first result")) and "browser_action" in self.tools:
                steps.append(PlanStep(id=step_id, title="Open first search result", tool="browser_action", args={"action": "open_result", "arg": "1"}, parallel_group=idx))
                continue
            if any(k in g for k in ("second search result", "second result")) and "browser_action" in self.tools:
                steps.append(PlanStep(id=step_id, title="Open second search result", tool="browser_action", args={"action": "open_result", "arg": "2"}, parallel_group=idx))
                continue
            if any(k in g for k in ("summarize the webpage", "summarize webpage", "summarize the first")) and "browser_action" in self.tools:
                steps.append(PlanStep(id=step_id, title="Summarize webpage", tool="browser_action", args={"action": "summarize_page"}, parallel_group=idx))
                continue

            # 6. Volume & Settings
            if "mute" == g or "unmute" == g or "mute volume" in g or "unmute volume" in g:
                if "win_volume" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Toggle mute", tool="win_volume", args={"action": "mute"}, parallel_group=idx))
                    continue
            if any(k in g for k in ("increase volume", "volume up", "raise my volume", "raise volume", "turn up volume", "louder")) and "win_volume" in self.tools:
                steps.append(PlanStep(id=step_id, title="Increase volume", tool="win_volume", args={"action": "up"}, parallel_group=idx))
                continue
            if any(k in g for k in ("decrease volume", "volume down", "lower my volume", "lower volume", "turn down volume", "quieter")) and "win_volume" in self.tools:
                steps.append(PlanStep(id=step_id, title="Decrease volume", tool="win_volume", args={"action": "down"}, parallel_group=idx))
                continue
            m_vol = re.search(r"set\s+volume\s+to\s+(\d+)", g)
            if m_vol and "win_volume" in self.tools:
                lvl = int(m_vol.group(1))
                steps.append(PlanStep(id=step_id, title=f"Set volume to {lvl}%", tool="win_volume", args={"action": "set", "level": lvl}, parallel_group=idx))
                continue

            # 7. System monitoring & screenshot
            if any(k in g for k in ("cpu", "ram", "gpu", "system health", "system monitor", "battery", "disk", "network")):
                if "sys_snapshot" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Read live system metrics", tool="sys_snapshot", parallel_group=idx))
                    continue
            if any(k in g for k in ("screenshot", "capture screen")):
                if "win_screenshot" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Capture desktop screen", tool="win_screenshot", parallel_group=idx))
                    continue

            # 8. Open / Launch apps & folders
            if g.startswith(("open ", "launch ", "start ")):
                target_name = re.sub(r"^(open|launch|start)\s+", "", clause, flags=re.IGNORECASE).strip()
                t_low = target_name.lower()
                if t_low in ("a folder", "folder", "folders") and "win_open_folder" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Open Downloads folder", tool="win_open_folder", args={"folder": "downloads"}, parallel_group=idx))
                elif t_low == "youtube" and "browser_open_url" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Open YouTube", tool="browser_open_url", args={"url": "https://www.youtube.com"}, parallel_group=idx))
                elif t_low == "google" and "browser_open_url" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Open Google", tool="browser_open_url", args={"url": "https://www.google.com"}, parallel_group=idx))
                elif t_low in ("whatsapp", "whatsapp web") and "whatsapp_open" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Open WhatsApp", tool="whatsapp_open", args={}, parallel_group=idx))
                elif t_low in ("wi-fi settings", "wifi settings") and "win_settings" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Open Wi-Fi settings", tool="win_settings", args={"section": "wifi"}, parallel_group=idx))
                elif t_low == "bluetooth settings" and "win_settings" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Open Bluetooth settings", tool="win_settings", args={"section": "bluetooth"}, parallel_group=idx))
                elif t_low in ("downloads", "desktop") and "file_open_folder" in self.tools:
                    steps.append(PlanStep(id=step_id, title=f"Open {target_name}", tool="file_open_folder", args={"folder": t_low}, parallel_group=idx))
                elif "win_launch_app" in self.tools and target_name:
                    last_app = target_name
                    steps.append(PlanStep(id=step_id, title=f"Launch {target_name}", tool="win_launch_app", args={"name": target_name}, parallel_group=idx))
                continue

            # 8b. Close Application
            if g.startswith(("close ", "quit ", "exit ", "kill ")):
                target_close = re.sub(r"^(close|quit|exit|kill)\s+", "", clause, flags=re.IGNORECASE).strip()
                tc_low = target_close.lower()
                if tc_low in ("an application", "application", "the application", "app", ""):
                    target_close = last_app or "active"
                if "win_close_app" in self.tools and target_close:
                    steps.append(PlanStep(id=step_id, title=f"Close application '{target_close}'", tool="win_close_app", args={"name": target_close}, parallel_group=idx))
                    continue

            # 9. Power actions
            for p_act in ("lock", "sleep", "restart", "shutdown", "shut down"):
                if p_act in g and "win_power" in self.tools:
                    act_norm = "shutdown" if p_act == "shut down" else p_act
                    steps.append(PlanStep(id=step_id, title=f"Windows {act_norm}", tool="win_power", args={"action": act_norm}, parallel_group=idx))
                    break

            # 10. File search
            m_fsearch = re.match(r"^(?:find|search(?:\s+my\s+computer)?\s+for|search\s+for)\s+(?:my\s+)?(.+?)(?:\s+files?)?$", g)
            if m_fsearch and any(w in g for w in ("file", "pdf", "docx", "xlsx", "csv", "txt", "resume", "folder", "image", "png", "jpg")) and "file_search" in self.tools:
                q = m_fsearch.group(1).strip()
                if q.lower() in ("pdf", "docx", "xlsx", "csv", "txt", "png", "jpg"):
                    q = f".{q.lower()}"
                steps.append(PlanStep(id=step_id, title=f"Search files: {q}", tool="file_search", args={"query": q}, parallel_group=idx))
                continue

            # 11. Terminal (only allowed when NOT from voice!)
            if source != "voice" and g.startswith(("run ", "exec ")):
                cmd = re.sub(r"^(run|exec)\s+", "", clause, flags=re.IGNORECASE).strip()
                if "code_run" in self.tools and cmd:
                    steps.append(PlanStep(id=step_id, title=f"Run command: {cmd}", tool="code_run", args={"command": cmd}, parallel_group=idx))

        return steps

    # ── Execution with parallel groups, retry & recovery ──────────────────────

    async def execute_goal(
        self,
        goal: str,
        context_messages: Optional[list[dict[str, str]]] = None,
        emit: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = None,
        source: str = "text",
    ) -> dict[str, Any]:
        task_id = str(uuid.uuid4())[:8]
        intent = self.classify_intent(goal)
        execution = TaskExecution(task_id=task_id, goal=goal, status="planning")
        self.tasks[task_id] = execution

        if emit:
            await emit({"type": "brain_plan", "task_id": task_id, "intent": intent, "status": "planning", "goal": goal})

        steps = await self.plan_goal(goal, context_messages, source=source)
        execution.steps = steps
        execution.status = "running"

        if emit:
            await emit({
                "type": "brain_plan",
                "task_id": task_id,
                "intent": intent,
                "status": "running",
                "steps": [asdict(s) for s in steps],
            })

        if steps:
            groups: dict[int, list[PlanStep]] = {}
            for s in steps:
                groups.setdefault(s.parallel_group, []).append(s)

            for g_id in sorted(groups.keys()):
                if execution.status == "cancelled":
                    for rem in groups[g_id]:
                        rem.status = "skipped"
                    continue
                group_steps = sorted(groups[g_id], key=lambda x: x.priority)
                await asyncio.gather(*(self._run_step(task_id, s, emit) for s in group_steps))

        if execution.status == "cancelled":
            response_text = "Task cancelled."
        else:
            response_text = await self._synthesize_response(goal, steps, context_messages, emit=emit)
            execution.status = "completed"
        execution.finished_at = time.time()
        execution.summary = response_text
        self._save_task_history(execution, intent=intent)

        if emit:
            await emit({
                "type": "brain_plan",
                "task_id": task_id,
                "intent": intent,
                "status": execution.status,
                "steps": [asdict(s) for s in steps],
                "summary": response_text,
            })

        return {
            "task_id": task_id,
            "intent": intent,
            "goal": goal,
            "steps": [asdict(s) for s in steps],
            "response": response_text,
        }

    async def _run_step(
        self,
        task_id: str,
        step: PlanStep,
        emit: Optional[Callable[[dict[str, Any]], Awaitable[None]]],
    ) -> None:
        tool = self.tools.get(step.tool)
        if not tool:
            step.status = "failed"
            step.error = f"Unknown tool: {step.tool}"
            return

        if tool.sensitive:
            token = str(uuid.uuid4())[:8]
            step.status = "awaiting_confirmation"
            self.pending_confirmations[token] = {
                "task_id": task_id,
                "step_id": step.id,
                "tool": step.tool,
                "args": step.args,
                "title": step.title,
            }
            if emit:
                await emit({
                    "type": "confirmation_required",
                    "token": token,
                    "task_id": task_id,
                    "step": asdict(step),
                })
            step.result = {"pending_confirmation": True, "token": token}
            return

        step.status = "running"
        if emit:
            await emit({"type": "brain_step", "task_id": task_id, "step": asdict(step)})

        t0 = time.perf_counter()
        last_err = ""
        for attempt in range(step.retries + 1):
            try:
                res = await tool.handler(step.args)
                step.result = res
                if res.get("ok", True):
                    step.status = "completed"
                    step.duration_ms = int((time.perf_counter() - t0) * 1000)
                    if emit:
                        await emit({"type": "brain_step", "task_id": task_id, "step": asdict(step)})
                    return
                last_err = str(res.get("error", "Tool returned error"))
            except Exception as exc:
                last_err = str(exc)
            await asyncio.sleep(0.3 * (attempt + 1))

        step.status = "failed"
        step.error = last_err
        step.duration_ms = int((time.perf_counter() - t0) * 1000)
        if emit:
            await emit({"type": "brain_step", "task_id": task_id, "step": asdict(step)})

    async def confirm_action(self, token: str, approved: bool) -> dict[str, Any]:
        pending = self.pending_confirmations.pop(token, None)
        if not pending:
            return {"ok": False, "error": "Confirmation token expired or not found."}
        if not approved:
            return {"ok": True, "cancelled": True, "title": pending["title"]}

        tool = self.tools.get(pending["tool"])
        if not tool:
            return {"ok": False, "error": "Tool not registered."}
        args = dict(pending["args"])
        args["confirmed"] = True
        res = await tool.handler(args)
        return {"ok": True, "executed": True, "result": res}

    async def _synthesize_response(
        self,
        goal: str,
        steps: list[PlanStep],
        context_messages: Optional[list[dict[str, str]]],
        emit: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = None,
    ) -> str:
        # Return rich structured financial research reports directly without losing the 11 sections
        for s in steps:
            if s.status == "completed" and isinstance(s.result, dict):
                if s.tool in ("stock_analyze", "stock_technicals") and s.result.get("analysis_markdown"):
                    return str(s.result["analysis_markdown"])
                if s.tool == "stock_compare" and s.result.get("comparison_markdown"):
                    return str(s.result["comparison_markdown"])
                if s.tool == "market_news_search" and s.result.get("articles"):
                    arts = s.result["articles"][:6]
                    lines = [f"### Market News ({s.result.get('retrieved_at', '')})"]
                    for a in arts:
                        lines.append(f"- **{a.get('title')}** — *{a.get('source', 'News')}*\n  {a.get('url', '')}")
                    return "\n".join(lines)

        tool_summary = ""
        if steps:
            compact = [
                {
                    "title": s.title,
                    "tool": s.tool,
                    "status": s.status,
                    "result": s.result,
                    "error": s.error,
                }
                for s in steps
            ]
            tool_summary = f"\nExecuted steps:\n{json.dumps(compact, default=str)[:4000]}"

        msgs = [
            {
                "role": "system",
                "content": (
                    "You are JARVIS, an intelligent Windows Desktop AI Personal Assistant. "
                    "Be concise, accurate, and helpful. Summarize completed actions clearly. "
                    "Never invent tool outputs that did not occur."
                ),
            }
        ]
        if context_messages:
            msgs.extend(context_messages[-6:])
        msgs.append({"role": "user", "content": f"{goal}{tool_summary}"})

        if emit is not None:
            streamed_text = ""
            streamed_runtime = "embedded"
            stream_err = ""
            async for ev in local_ai.chat_stream(msgs):
                if ev.get("type") == "chunk":
                    delta = ev.get("delta", "")
                    streamed_text += delta
                    streamed_runtime = ev.get("runtime", "ollama")
                    await emit({
                        "type": "transcript_chunk",
                        "delta": delta,
                        "model": ev.get("model", local_ai.config.active_model),
                        "runtime": streamed_runtime,
                    })
                elif ev.get("type") == "done":
                    streamed_text = ev.get("content", streamed_text)
                    streamed_runtime = ev.get("runtime", streamed_runtime)
                elif ev.get("type") == "error":
                    stream_err = ev.get("error", "Unknown Ollama stream error")
                    logger.warning("Ollama stream error: %s", stream_err)
            if streamed_text and streamed_runtime != "embedded":
                return streamed_text
            if stream_err:
                res = await local_ai.chat(msgs)
                if res.get("ok") and res.get("content") and res.get("runtime") != "embedded":
                    return res["content"]
                if not steps:
                    return f"Local AI error: {stream_err}"
            else:
                res = {"ok": True, "content": streamed_text, "runtime": streamed_runtime}
        else:
            res = await local_ai.chat(msgs)
            if res.get("ok") and res.get("content") and res.get("runtime") != "embedded":
                return res["content"]

        # Format executed tool results directly when using the built-in embedded engine
        if steps:
            lines = []
            for s in steps:
                if s.status == "completed" and s.result:
                    summary_str = self._format_step_result(s.tool, s.result)
                    lines.append(f"✓ {s.title}: {summary_str}")
                elif s.status == "awaiting_confirmation":
                    lines.append(f"⚠ {s.title}: awaiting your confirmation.")
                else:
                    lines.append(f"✗ {s.title}: {s.error or s.status}")
            return "\n".join(lines)
        return res.get("content", "JARVIS offline engine ready.")

    def _format_step_result(self, tool: str, result: dict[str, Any]) -> str:
        if tool == "sys_snapshot" and result.get("ok"):
            cpu = result.get("cpu", {}).get("percent", 0)
            ram = result.get("ram", {})
            return f"CPU {cpu}%, RAM {ram.get('percent', 0)}% ({ram.get('used_gb', 0)}/{ram.get('total_gb', 0)} GB)"
        if tool == "win_screenshot" and result.get("ok"):
            return f"Saved to {result.get('path')} ({result.get('width')}x{result.get('height')})"
        if tool == "assistant_list_tasks":
            tasks = result.get("tasks", [])
            return f"{len(tasks)} task(s) found."
        if tool == "code_run":
            return (result.get("stdout") or result.get("stderr") or f"exit {result.get('returncode')}")[:300]
        return json.dumps(result, default=str)[:240]

    # ── Background tasks & self-diagnostics ───────────────────────────────────

    def submit_background_task(self, name: str, coro: Awaitable[Any]) -> str:
        job_id = f"bg-{str(uuid.uuid4())[:6]}"
        self.background_jobs[job_id] = asyncio.create_task(coro, name=f"{job_id}:{name}")
        return job_id

    def list_tasks(self) -> dict[str, Any]:
        history: list[dict[str, Any]] = []
        try:
            with sqlite3.connect(str(self._history_db)) as c:
                c.row_factory = sqlite3.Row
                rows = c.execute(
                    "SELECT task_id, goal, intent, status, steps_json, summary, created_at, finished_at "
                    "FROM brain_task_history ORDER BY created_at DESC LIMIT 30"
                ).fetchall()
                for r in rows:
                    item = dict(r)
                    item["steps"] = json.loads(item.pop("steps_json", "[]"))
                    history.append(item)
        except Exception:
            pass
        return {
            "tasks": [
                {
                    "task_id": t.task_id,
                    "goal": t.goal,
                    "status": t.status,
                    "steps_count": len(t.steps),
                    "steps": [asdict(s) for s in t.steps],
                    "created_at": t.created_at,
                    "finished_at": t.finished_at,
                }
                for t in list(self.tasks.values())[-20:]
            ],
            "history": history,
            "background_jobs": [
                {"job_id": jid, "done": job.done(), "cancelled": job.cancelled()}
                for jid, job in self.background_jobs.items()
            ],
            "pending_confirmations": [
                {"token": tok, **info} for tok, info in self.pending_confirmations.items()
            ],
        }

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        task = self.tasks.get(task_id)
        if not task:
            return {"ok": False, "error": f"Task {task_id} not found."}
        if task.status in ("completed", "failed", "cancelled"):
            return {"ok": True, "task_id": task_id, "status": task.status}
        task.status = "cancelled"
        task.finished_at = time.time()
        return {"ok": True, "task_id": task_id, "status": "cancelled"}

    async def self_diagnostics(self) -> dict[str, Any]:
        ai_status = await local_ai.get_status()
        return {
            "brain_ok": True,
            "registered_tools": len(self.tools),
            "active_tasks": sum(1 for t in self.tasks.values() if t.status == "running"),
            "pending_confirmations": len(self.pending_confirmations),
            "local_ai": ai_status,
        }


def evaluate_math_expression(expr: str) -> dict[str, Any]:
    """Safely evaluate mathematical expressions using Python AST (never eval)."""
    cleaned = (expr or "").strip().replace("^", "**")
    if not cleaned:
        return {"ok": False, "error": "Empty expression"}

    bin_ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    un_ops = {ast.UAdd: operator.pos, ast.USub: operator.neg}
    safe_funcs = {
        "sqrt": math.sqrt,
        "abs": abs,
        "round": round,
        "sin": math.sin,
        "cos": math.cos,
        "tan": math.tan,
        "log": math.log10,
        "ln": math.log,
    }
    safe_consts = {"pi": math.pi, "e": math.e}

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in safe_consts:
            return float(safe_consts[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in bin_ops:
            return float(bin_ops[type(node.op)](_eval(node.left), _eval(node.right)))
        if isinstance(node, ast.UnaryOp) and type(node.op) in un_ops:
            return float(un_ops[type(node.op)](_eval(node.operand)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in safe_funcs:
            args = [_eval(a) for a in node.args]
            return float(safe_funcs[node.func.id](*args))
        raise ValueError("Unsupported mathematical expression")

    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _eval(tree)
        if val.is_integer():
            val_out: int | float = int(val)
        else:
            val_out = round(val, 8)
        return {"ok": True, "expression": expr, "result": val_out}
    except Exception as exc:
        return {"ok": False, "error": f"Invalid math expression: {exc}"}


brain = JarvisBrain()
