"""
whatsapp_bridge.py — Safe, Confirmed & Verified WhatsApp Automation for JARVIS (Windows).
Supports WhatsApp Desktop (UWP/Win32) and WhatsApp Web (Playwright).
Enforces explicit user confirmation before sending and verifies delivery in the DOM.
"""
from __future__ import annotations

import asyncio
import os
import urllib.parse
from pathlib import Path
from typing import Any, Optional

from windows_control import launch_application, manage_window
from web_browser import open_url_in_browser

SESSION_PATH = Path(os.getenv("WHATSAPP_SESSION_PATH", "./whatsapp_session"))
_browser = None
_page = None


def _try_playwright_import():
    try:
        from playwright.async_api import async_playwright
        return async_playwright
    except ImportError:
        return None


def open_whatsapp_app() -> dict[str, Any]:
    """Open WhatsApp Desktop if installed on Windows, otherwise open WhatsApp Web."""
    res = launch_application("WhatsApp")
    if res.get("ok"):
        return res
    web_res = open_url_in_browser("https://web.whatsapp.com")
    return {
        "ok": web_res.get("ok", False),
        "launched": "WhatsApp Web",
        "verified": web_res.get("verified", False),
        "note": "WhatsApp Desktop not found; opened WhatsApp Web in browser.",
    }


async def _ensure_session() -> Optional[Any]:
    global _browser, _page
    async_playwright = _try_playwright_import()
    if async_playwright is None:
        return None
    if _page is not None:
        try:
            if not _page.is_closed():
                return _page
        except Exception:
            _page = None

    SESSION_PATH.mkdir(parents=True, exist_ok=True)
    pw = await async_playwright().__aenter__()
    _browser = await pw.chromium.launch_persistent_context(
        str(SESSION_PATH),
        headless=False,
        args=["--no-sandbox"],
    )
    _page = _browser.pages[0] if _browser.pages else await _browser.new_page()
    await _page.goto("https://web.whatsapp.com", timeout=60_000)
    await _page.wait_for_selector('div[aria-label="Chat list"]', timeout=60_000)
    return _page


async def open_whatsapp_chat(contact_name: str) -> dict[str, Any]:
    """Open a specific WhatsApp chat via Playwright Web or WhatsApp Desktop search."""
    page = await _ensure_session()
    if page is not None:
        try:
            search_box = await page.wait_for_selector('div[contenteditable="true"][data-tab="3"]', timeout=10_000)
            await search_box.click()
            await search_box.fill(contact_name)
            await asyncio.sleep(1.2)
            first_result = await page.wait_for_selector('div[aria-label="Search results."] span[title]', timeout=8_000)
            resolved_name = await first_result.get_attribute("title") or contact_name
            await first_result.click()
            return {"ok": True, "contact": resolved_name, "verified": True, "mode": "whatsapp_web"}
        except Exception as exc:
            return {"ok": False, "error": f"Could not open chat for '{contact_name}': {exc}"}

    # Fallback: open WhatsApp Desktop or wa.me link without claiming message was sent
    app_res = open_whatsapp_app()
    return {
        "ok": app_res.get("ok", False),
        "contact": contact_name,
        "verified": app_res.get("verified", False),
        "mode": "desktop_or_web_fallback",
        "note": "Playwright WhatsApp Web session is not active; opened WhatsApp so you can select the chat.",
    }


async def send_whatsapp(contact_name: str, message: str, confirmed: bool = False) -> dict[str, Any]:
    """
    Prepare and send a WhatsApp message ONLY after explicit user confirmation.
    Verifies the sent message in WhatsApp Web DOM; never fakes success.
    """
    if not contact_name.strip() or not message.strip():
        return {"ok": False, "error": "Both contact name and message are required."}

    if not confirmed:
        return {
            "ok": False,
            "requires_confirmation": True,
            "contact": contact_name,
            "message": message,
            "action": f"Send WhatsApp message to '{contact_name}': \"{message}\"",
        }

    page = await _ensure_session()
    if page is None:
        encoded = urllib.parse.quote(message)
        url = f"https://wa.me/?text={encoded}"
        open_url_in_browser(url)
        return {
            "ok": False,
            "verified": False,
            "draft_opened": True,
            "url": url,
            "error": (
                "Automated WhatsApp Web sending requires Playwright (`playwright install chromium`). "
                "Opened a pre-filled WhatsApp draft link instead — message was NOT auto-sent."
            ),
        }

    try:
        search_box = await page.wait_for_selector('div[contenteditable="true"][data-tab="3"]', timeout=10_000)
        await search_box.click()
        await search_box.fill(contact_name)
        await asyncio.sleep(1.5)
        first_result = await page.wait_for_selector('div[aria-label="Search results."] span[title]', timeout=8_000)
        resolved = await first_result.get_attribute("title") or contact_name
        await first_result.click()
        await asyncio.sleep(0.5)

        msg_box = await page.wait_for_selector('div[contenteditable="true"][data-tab="10"]', timeout=8_000)
        await msg_box.fill(message)
        await asyncio.sleep(0.3)
        await msg_box.press("Enter")
        await asyncio.sleep(1.0)

        # Verify message appears in outgoing chat bubbles
        outgoing = await page.query_selector_all("div.message-out span.selectable-text")
        last_sent = await outgoing[-1].inner_text() if outgoing else ""
        verified = message.strip() in last_sent

        return {
            "ok": True,
            "verified": verified,
            "contact": resolved,
            "message": message,
        }
    except Exception as exc:
        return {"ok": False, "verified": False, "error": str(exc)}


async def read_latest_whatsapp(contact_name: str) -> dict[str, Any]:
    """Read the latest incoming message from an authorized contact."""
    page = await _ensure_session()
    if page is None:
        return {"ok": False, "error": "Playwright WhatsApp Web session is unavailable."}
    try:
        search_box = await page.wait_for_selector('div[contenteditable="true"][data-tab="3"]', timeout=10_000)
        await search_box.click()
        await search_box.fill(contact_name)
        await asyncio.sleep(1.5)
        first_result = await page.wait_for_selector('div[aria-label="Search results."] span[title]', timeout=8_000)
        await first_result.click()
        await asyncio.sleep(0.8)
        msgs = await page.query_selector_all("div.message-in span.selectable-text")
        latest = await msgs[-1].inner_text() if msgs else ""
        return {"ok": True, "contact": contact_name, "latest_message": latest}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
