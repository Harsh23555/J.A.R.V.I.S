"""
automation_permissions.py — Safety, Permission and Emergency Control Manager.
Enforces safeguards, user confirmations for sensitive/destructive operations,
and provides emergency stop and cancel controls.
"""
from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any, Optional

logger = logging.getLogger("jarvis.automation.permissions")

_EMERGENCY_STOP = False
_CANCELLED_TASKS: set[str] = set()
_PENDING_CONFIRMATIONS: dict[str, dict[str, Any]] = {}

# Patterns for destructive or dangerous commands that must require confirmation or be blocked
DESTRUCTIVE_COMMAND_PATTERNS = [
    r"\bformat\b",
    r"\bdiskpart\b",
    r"\bdel\s+/[sfq]\b",
    r"\brmdir\s+/[sq]\b",
    r"\bRemove-Item\b.*-Recurse\b",
    r"\bClear-Disk\b",
    r"\bInitialize-Disk\b",
    r"\bStop-Computer\b",
    r"\bRestart-Computer\b",
    r"\bshutdown\s+/[sr]\b",
    r"\breg\s+delete\b",
    r"\bnet\s+user\b.*(?:\/add|\/delete)",
    r"\btaskkill\s+/f\s+/im\s+explorer\.exe",
    r":\(\)\{\s*:\|:&\s*\};:",  # fork bomb
]

SENSITIVE_FORM_KEYWORDS = [
    "card number",
    "cvv",
    "cvc",
    "credit card",
    "debit card",
    "password",
    "passcode",
    "secret key",
    "private key",
    "ssn",
    "bank account",
    "routing number",
    "pin",
    "billing",
    "checkout",
    "pay now",
    "place order",
    "confirm payment",
    "purchase",
]


def trigger_emergency_stop() -> dict[str, Any]:
    """Globally halts all automation routines immediately."""
    global _EMERGENCY_STOP
    _EMERGENCY_STOP = True
    logger.warning("EMERGENCY STOP TRIGGERED across all automation modules.")
    return {"ok": True, "emergency_stop": True, "message": "All automation halted immediately."}


def reset_emergency_stop() -> dict[str, Any]:
    """Resets the global emergency stop flag, permitting automation to resume."""
    global _EMERGENCY_STOP
    _EMERGENCY_STOP = False
    logger.info("Emergency stop reset. Automation resumed.")
    return {"ok": True, "emergency_stop": False, "message": "Emergency stop cleared."}


def is_emergency_stop_active() -> bool:
    """Check if emergency stop is currently active."""
    return _EMERGENCY_STOP


def cancel_automation(task_id: str = "") -> dict[str, Any]:
    """Cancel a specific task or mark current running automation as cancelled."""
    if task_id:
        _CANCELLED_TASKS.add(task_id)
    else:
        _CANCELLED_TASKS.add("current")
    logger.info("Automation task cancelled: %s", task_id or "current")
    return {"ok": True, "cancelled": True, "task_id": task_id or "current"}


def is_cancelled(task_id: str = "") -> bool:
    """Check if a task or general automation has been flagged for cancellation."""
    if _EMERGENCY_STOP:
        return True
    return ("current" in _CANCELLED_TASKS) or (bool(task_id) and task_id in _CANCELLED_TASKS)


def clear_cancellation(task_id: str = "") -> None:
    """Clear cancellation flag."""
    if task_id:
        _CANCELLED_TASKS.discard(task_id)
    else:
        _CANCELLED_TASKS.discard("current")


def check_command_safety(command: str) -> dict[str, Any]:
    """Validate a shell or script command against destructive patterns."""
    cmd_lower = command.lower()
    for pat in DESTRUCTIVE_COMMAND_PATTERNS:
        if re.search(pat, cmd_lower, re.IGNORECASE):
            return {
                "safe": False,
                "requires_confirmation": True,
                "reason": f"Matches dangerous pattern: {pat}",
            }
    return {"safe": True, "requires_confirmation": False}


def check_form_safety(form_data: dict[str, Any] | str) -> dict[str, Any]:
    """Check if form content or fields touch sensitive payment, password, or financial data."""
    text_repr = str(form_data).lower()
    normalized = text_repr.replace("_", " ").replace("-", " ")
    for kw in SENSITIVE_FORM_KEYWORDS:
        if kw in text_repr or kw in normalized:
            return {
                "safe": False,
                "requires_confirmation": True,
                "sensitive_keyword": kw,
                "reason": f"Form involves sensitive data ({kw}). Requires explicit confirmation.",
            }
    return {"safe": True, "requires_confirmation": False}


def request_confirmation(
    action: str,
    payload: dict[str, Any],
    details: str,
    ttl_seconds: int = 120,
) -> dict[str, Any]:
    """Create a pending confirmation token for a sensitive operation."""
    token = f"conf-{uuid.uuid4().hex[:12]}"
    entry = {
        "token": token,
        "action": action,
        "payload": payload,
        "details": details,
        "created_at": time.time(),
        "expires_at": time.time() + ttl_seconds,
        "approved": False,
        "resolved": False,
    }
    _PENDING_CONFIRMATIONS[token] = entry
    return {
        "ok": False,
        "requires_confirmation": True,
        "confirmation_token": token,
        "action": action,
        "details": details,
    }


def resolve_confirmation(token: str, approved: bool) -> dict[str, Any]:
    """Approve or reject a pending confirmation token."""
    entry = _PENDING_CONFIRMATIONS.get(token)
    if not entry:
        return {"ok": False, "error": "Invalid or expired confirmation token."}
    if time.time() > entry["expires_at"]:
        _PENDING_CONFIRMATIONS.pop(token, None)
        return {"ok": False, "error": "Confirmation token has expired."}

    entry["approved"] = approved
    entry["resolved"] = True
    return {
        "ok": True,
        "approved": approved,
        "action": entry["action"],
        "payload": entry["payload"],
    }


def check_permission(
    action_type: str,
    confirmed: bool = False,
    details: str = "",
    payload: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Check whether an action is allowed, blocked, or requires confirmation."""
    if _EMERGENCY_STOP:
        return {
            "allowed": False,
            "error": "Emergency stop is active. Reset emergency stop to continue.",
        }

    sensitive_actions = {
        "file_delete": "Confirm deletion of file/folder.",
        "send_whatsapp": "Confirm sending WhatsApp message.",
        "send_email": "Confirm sending email.",
        "submit_form": "Confirm submitting web form.",
        "destructive_command": "Confirm executing potentially destructive command.",
        "power_shutdown": "Confirm Windows shutdown.",
        "power_restart": "Confirm Windows restart.",
        "kill_process": "Confirm terminating process.",
    }

    if action_type in sensitive_actions:
        if not confirmed:
            desc = details or sensitive_actions[action_type]
            return request_confirmation(action_type, payload or {}, desc)

    return {"allowed": True}
