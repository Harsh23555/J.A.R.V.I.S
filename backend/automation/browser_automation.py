"""
browser_automation.py — Windows Web Browser Automation.
Launches and navigates Google Chrome, Microsoft Edge, searches Google, opens websites,
handles tab switching, and assists in form completion with safety verification.
"""
from __future__ import annotations

import logging
import os
import urllib.parse
from typing import Any, Optional

from .application_launcher import launch_application
from .automation_permissions import check_form_safety, check_permission, is_emergency_stop_active
from .keyboard_controller import press_shortcut, type_text
from .window_manager import find_windows_by_title

logger = logging.getLogger("jarvis.automation.browser")


def open_browser(browser_name: str = "chrome", url: str = "") -> dict[str, Any]:
    """Launch or focus Chrome, Edge, or the system default browser with an optional URL."""
    b_name = browser_name.lower().strip()
    target_app = "chrome" if "chrome" in b_name else "edge" if "edge" in b_name else "chrome"

    if url:
        return launch_application(target_app, args=url)
    return launch_application(target_app)


def search_google(query: str, browser: str = "chrome") -> dict[str, Any]:
    """Open browser and search Google for the given search query."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    encoded = urllib.parse.quote_plus(query.strip())
    search_url = f"https://www.google.com/search?q={encoded}"

    # Try launching specific browser with URL
    res = open_browser(browser, url=search_url)
    if not res.get("ok"):
        # Fallback to default browser via OS URL handler
        os.startfile(search_url)  # type: ignore[attr-defined]
        return {"ok": True, "action": "search_google", "query": query, "url": search_url, "verified": True}

    return {
        "ok": True,
        "action": "search_google",
        "query": query,
        "url": search_url,
        "browser": browser,
        "verified": res.get("verified", False),
    }


def open_website(url: str, browser: str = "chrome") -> dict[str, Any]:
    """Navigate to a website URL in the specified or default browser."""
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = f"https://{clean_url}"

    res = open_browser(browser, url=clean_url)
    if not res.get("ok"):
        os.startfile(clean_url)  # type: ignore[attr-defined]
        return {"ok": True, "opened": clean_url, "verified": True}

    return {"ok": True, "opened": clean_url, "verified": res.get("verified", False)}


def fill_browser_form(fields: dict[str, str], submit: bool = False, confirmed: bool = False) -> dict[str, Any]:
    """
    Safely fill a series of form inputs in the currently active browser window.
    Evaluates fields for sensitive keywords (passwords, credit cards, billing).
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    safety = check_form_safety(fields)
    if not safety.get("safe", True) and not confirmed:
        perm = check_permission("submit_form", confirmed=confirmed, details=safety.get("reason", "Sensitive form input"))
        if not perm.get("allowed", True):
            return perm

    # Step through fields using Tab and typing
    results: list[dict[str, Any]] = []
    for field_name, value in fields.items():
        type_res = type_text(value, press_enter=False)
        results.append({"field": field_name, "typed": type_res.get("ok")})
        press_shortcut("tab")

    if submit:
        if not confirmed:
            return {
                "ok": True,
                "fields_filled": len(results),
                "submit_pending_confirmation": True,
                "action": "Form inputs entered. Awaiting confirmation to submit.",
            }
        press_shortcut("enter")

    return {"ok": True, "fields_filled": len(results), "submitted": submit}
