"""
brain.py — Central JARVIS AI Brain & Autonomous Task Orchestrator.
Provides goal understanding, multi-step task planning, tool selection,
parallel & sequential execution, error detection/recovery/retry,
background task management, self-diagnostics, and agent coordination.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re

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
                txt = m_type.group(1).strip()
                target = (m_type.group(2) or last_app or "").strip()
                steps.append(PlanStep(id=step_id, title=f"Type into {target or 'active window'}", tool="win_type", args={"text": txt, "target_window": target}, parallel_group=idx))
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
            if "mute" == g or "unmute" == g:
                if "win_volume" in self.tools:
                    steps.append(PlanStep(id=step_id, title="Toggle mute", tool="win_volume", args={"action": "mute"}, parallel_group=idx))
                    continue
            if any(k in g for k in ("increase volume", "volume up")) and "win_volume" in self.tools:
                steps.append(PlanStep(id=step_id, title="Increase volume", tool="win_volume", args={"action": "up"}, parallel_group=idx))
                continue
            if any(k in g for k in ("decrease volume", "volume down")) and "win_volume" in self.tools:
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
                if t_low == "youtube" and "browser_open_url" in self.tools:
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

            # 9. Power actions
            for p_act in ("lock", "sleep", "restart", "shutdown", "shut down"):
                if p_act in g and "win_power" in self.tools:
                    act_norm = "shutdown" if p_act == "shut down" else p_act
                    steps.append(PlanStep(id=step_id, title=f"Windows {act_norm}", tool="win_power", args={"action": act_norm}, parallel_group=idx))
                    break

            # 10. File search
            m_fsearch = re.match(r"^(?:find|search\s+for)\s+(?:my\s+)?(.+?)(?:\s+files?)?$", g)
            if m_fsearch and any(w in g for w in ("file", "pdf", "resume", "folder")) and "file_search" in self.tools:
                q = m_fsearch.group(1).strip()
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
        execution = TaskExecution(task_id=task_id, goal=goal, status="planning")
        self.tasks[task_id] = execution

        if emit:
            await emit({"type": "brain_plan", "task_id": task_id, "status": "planning", "goal": goal})

        steps = await self.plan_goal(goal, context_messages, source=source)
        execution.steps = steps
        execution.status = "running"

        if emit:
            await emit({
                "type": "brain_plan",
                "task_id": task_id,
                "status": "running",
                "steps": [asdict(s) for s in steps],
            })

        if steps:
            # Group steps by parallel_group and sort by priority
            groups: dict[int, list[PlanStep]] = {}
            for s in steps:
                groups.setdefault(s.parallel_group, []).append(s)

            for g_id in sorted(groups.keys()):
                group_steps = sorted(groups[g_id], key=lambda x: x.priority)
                await asyncio.gather(*(self._run_step(task_id, s, emit) for s in group_steps))

        # Synthesize final response (with streaming over WebSocket when emit is provided)
        response_text = await self._synthesize_response(goal, steps, context_messages, emit=emit)
        execution.status = "completed"
        execution.finished_at = time.time()
        execution.summary = response_text

        if emit:
            await emit({
                "type": "brain_plan",
                "task_id": task_id,
                "status": "completed",
                "steps": [asdict(s) for s in steps],
                "summary": response_text,
            })

        return {
            "task_id": task_id,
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


brain = JarvisBrain()
