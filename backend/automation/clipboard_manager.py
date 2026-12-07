"""
clipboard_manager.py — Windows Clipboard & Selected Content Manager.
Handles reading and writing clipboard text, capturing selected text/files via Ctrl+C,
pasting content, and inspecting currently selected files or highlighted code.
"""
from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from .automation_permissions import is_emergency_stop_active

logger = logging.getLogger("jarvis.automation.clipboard")

_CLIPBOARD_CACHE: str = ""


def get_clipboard_text() -> dict[str, Any]:
    """Retrieve plain text from the Windows clipboard, with memory fallback."""
    global _CLIPBOARD_CACHE
    try:
        import pyperclip  # type: ignore
        txt = pyperclip.paste()
        if txt:
            _CLIPBOARD_CACHE = txt
            return {"ok": True, "text": txt, "length": len(txt)}
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
            text=True,
            timeout=3,
            stderr=subprocess.DEVNULL,
        )
        clean = out.rstrip("\r\n")
        if clean:
            _CLIPBOARD_CACHE = clean
            return {"ok": True, "text": clean, "length": len(clean)}
    except Exception:
        pass

    if _CLIPBOARD_CACHE:
        return {"ok": True, "text": _CLIPBOARD_CACHE, "length": len(_CLIPBOARD_CACHE), "source": "cache"}

    return {"ok": True, "text": "", "length": 0}


def set_clipboard_text(text: str) -> dict[str, Any]:
    """Write text to the Windows clipboard and in-memory cache."""
    global _CLIPBOARD_CACHE
    if not isinstance(text, str):
        text = str(text)

    _CLIPBOARD_CACHE = text

    try:
        import pyperclip  # type: ignore
        pyperclip.copy(text)
        return {"ok": True, "length": len(text)}
    except Exception:
        pass
        pass

    try:
        subprocess.run(["clip.exe"], input=text.encode("utf-16-le"), check=True, timeout=3)
        return {"ok": True, "length": len(text)}
    except Exception as exc:
        return {"ok": False, "error": f"Failed to set clipboard: {exc}"}


def copy_selected_text() -> dict[str, Any]:
    """
    Trigger Ctrl+C to copy whatever is currently selected in the focused window
    and return the copied text or file list.
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    from .keyboard_controller import press_shortcut
    press_shortcut("copy")
    time.sleep(0.18)
    return get_clipboard_text()


def paste_text(text: str = "") -> dict[str, Any]:
    """
    Paste text into the focused window. If text is provided, updates clipboard
    first before triggering Ctrl+V.
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    if text:
        set_res = set_clipboard_text(text)
        if not set_res.get("ok"):
            return set_res

    from .keyboard_controller import press_shortcut
    return press_shortcut("paste")


def read_currently_selected_file() -> dict[str, Any]:
    """
    Detect the currently selected file in Windows File Explorer or active editor,
    copy its path via clipboard (Ctrl+C), and read its content (up to 4000 characters).
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    from .keyboard_controller import press_shortcut

    # Trigger copy
    press_shortcut("copy")
    time.sleep(0.2)

    # Check for FileDropList via PowerShell
    ps_file_check = "Get-Clipboard -Format FileDropList | ForEach-Object { $_.FullName }"
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_file_check],
            text=True,
            timeout=4,
        ).strip()
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if lines:
            target_path = Path(lines[0])
            if target_path.exists() and target_path.is_file():
                try:
                    content = target_path.read_text(encoding="utf-8", errors="replace")[:4000]
                except Exception:
                    content = f"<Binary or unreadable file: {target_path.stat().st_size} bytes>"
                return {
                    "ok": True,
                    "file_path": str(target_path),
                    "file_name": target_path.name,
                    "size_bytes": target_path.stat().st_size,
                    "content": content,
                }
    except Exception as exc:
        logger.debug("FileDropList check error: %s", exc)

    # Fallback to plain text in clipboard
    clip = get_clipboard_text()
    if clip.get("ok") and clip.get("text"):
        txt = clip["text"].strip().strip('"')
        p = Path(txt)
        if p.exists() and p.is_file():
            try:
                content = p.read_text(encoding="utf-8", errors="replace")[:4000]
            except Exception:
                content = f"<Binary file: {p.stat().st_size} bytes>"
            return {
                "ok": True,
                "file_path": str(p),
                "file_name": p.name,
                "content": content,
            }
        return {
            "ok": True,
            "selected_text": clip["text"],
            "is_file": False,
        }

    return {"ok": False, "error": "No file or text selected in current window."}
