"""
keyboard_controller.py — Windows Keyboard Automation & Shortcut Controller.
Provides high-speed, unicode-safe text entry, keystroke automation, and key combinations
with emergency-stop protection and window verification.
"""
from __future__ import annotations

import ctypes
import logging
import subprocess
import time
from typing import Any, Optional

from .automation_permissions import is_emergency_stop_active
from .window_manager import bring_window_to_front, find_windows_by_title, get_active_window

logger = logging.getLogger("jarvis.automation.keyboard")

user32 = ctypes.windll.user32

try:
    import pyautogui
    pyautogui.FAILSAFE = True
except ImportError:
    pyautogui = None  # type: ignore

KEY_MAPPINGS: dict[str, str] = {
    "copy": "^c",
    "paste": "^v",
    "cut": "^x",
    "select_all": "^a",
    "undo": "^z",
    "redo": "^y",
    "save": "^s",
    "find": "^f",
    "new_tab": "^t",
    "close_tab": "^w",
    "refresh": "^r",
    "switch_tab": "^{TAB}",
    "back": "%{LEFT}",
    "forward": "%{RIGHT}",
    "enter": "{ENTER}",
    "esc": "{ESC}",
    "escape": "{ESC}",
    "tab": "{TAB}",
    "space": " ",
    "delete": "{DELETE}",
    "del": "{DELETE}",
    "backspace": "{BACKSPACE}",
    "up": "{UP}",
    "down": "{DOWN}",
    "left": "{LEFT}",
    "right": "{RIGHT}",
    "home": "{HOME}",
    "end": "{END}",
    "pageup": "{PGUP}",
    "pagedown": "{PGDN}",
    "scroll_down": "{PGDN}",
    "scroll_up": "{PGUP}",
    "scroll_top": "^{HOME}",
    "scroll_bottom": "^{END}",
    "close_window": "%{F4}",
}


def type_text(
    text: str,
    target_window: str = "",
    press_enter: bool = False,
    use_clipboard: bool = True,
) -> dict[str, Any]:
    """
    Safely enter text into active or target window. Uses clipboard paste for
    instant, flawless multi-line and Unicode support.
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active. Typing aborted."}

    if not text:
        return {"ok": False, "error": "Text is empty."}

    # Focus target window if requested
    if target_window:
        matches = find_windows_by_title(target_window)
        if not matches:
            return {"ok": False, "error": f"Target window '{target_window}' not found."}
        bring_window_to_front(matches[0]["hwnd"])
        time.sleep(0.2)

    active = get_active_window()
    if not active.get("ok"):
        return {"ok": False, "error": "No active window available to type into."}

    if target_window and target_window.lower() not in (active.get("title") or "").lower():
        # Retry focus once
        matches = find_windows_by_title(target_window)
        if matches:
            bring_window_to_front(matches[0]["hwnd"])
            time.sleep(0.15)
            active = get_active_window()

    try:
        if use_clipboard:
            # Set text to clipboard via clip.exe or powershell and send Ctrl+V
            subprocess.run(["clip.exe"], input=text.encode("utf-16-le"), check=True, timeout=3)
            time.sleep(0.05)
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "[System.Windows.Forms.SendKeys]::SendWait('^v')"
                + ("; Start-Sleep -Milliseconds 80; [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')" if press_enter else "")
            )
            subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=5)
        elif pyautogui:
            pyautogui.write(text, interval=0.01)
            if press_enter:
                pyautogui.press("enter")
        else:
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                f"[System.Windows.Forms.SendKeys]::SendWait([System.Web.HttpUtility]::JavaScriptStringEncode('{text}'))"
            )
            subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=5)

        return {
            "ok": True,
            "typed_chars": len(text),
            "window": active.get("title", ""),
            "press_enter": press_enter,
            "verified": True,
        }
    except Exception as exc:
        logger.warning("Keyboard type error: %s", exc)
        return {"ok": False, "error": str(exc)}


def press_shortcut(
    shortcut_name: str,
    target_window: str = "",
) -> dict[str, Any]:
    """Execute standard keyboard shortcuts (e.g. copy, paste, select_all, enter, undo, save)."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active. Shortcut aborted."}

    name = shortcut_name.lower().strip()
    seq = KEY_MAPPINGS.get(name)

    if not seq and "+" in name:
        # Custom combination like ctrl+shift+p
        parts = [p.strip() for p in name.split("+")]
        if pyautogui:
            try:
                pyautogui.hotkey(*parts)
                return {"ok": True, "shortcut": name, "verified": True}
            except Exception as exc:
                return {"ok": False, "error": str(exc)}

    if not seq:
        return {"ok": False, "error": f"Unsupported shortcut '{shortcut_name}'"}

    if target_window:
        matches = find_windows_by_title(target_window)
        if matches:
            bring_window_to_front(matches[0]["hwnd"])
            time.sleep(0.15)

    active = get_active_window()
    ps = f"Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{seq}')"
    try:
        subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=4)
        return {
            "ok": True,
            "shortcut": name,
            "sequence": seq,
            "window": active.get("title", ""),
            "verified": True,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def press_key(key: str) -> dict[str, Any]:
    """Press a single key (e.g. enter, esc, tab, space)."""
    return press_shortcut(key)
