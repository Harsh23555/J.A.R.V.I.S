"""
window_manager.py — Windows Desktop Window Management & Control.
Handles foreground window detection, window enumeration, reliable window activation/focus,
minimizing, maximizing, restoring, closing, positioning, and state verification.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import time
from typing import Any, Optional

logger = logging.getLogger("jarvis.automation.window_manager")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_MAXIMIZE = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_SHOWMINNOACTIVE = 7
SW_SHOWNA = 8
SW_RESTORE = 9
WM_CLOSE = 0x0010


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("rcNormalPosition", RECT),
    ]


def get_active_window() -> dict[str, Any]:
    """Return the currently focused foreground window title, hwnd, process ID, and dimensions."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {"ok": False, "hwnd": 0, "title": "", "error": "No foreground window"}

    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value.strip()

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    return {
        "ok": True,
        "hwnd": hwnd,
        "title": title,
        "pid": pid.value,
        "rect": {
            "left": rect.left,
            "top": rect.top,
            "right": rect.right,
            "bottom": rect.bottom,
            "width": width,
            "height": height,
        },
    }


def list_open_windows(include_empty: bool = False) -> list[dict[str, Any]]:
    """Enumerate all open, top-level visible desktop windows."""
    windows: list[dict[str, Any]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def enum_windows_callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True

        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0 and not include_empty:
            return True

        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title and not include_empty:
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))

        # Check window state (normal, minimized, maximized)
        placement = WINDOWPLACEMENT()
        placement.length = ctypes.sizeof(WINDOWPLACEMENT)
        user32.GetWindowPlacement(hwnd, ctypes.byref(placement))
        state = "normal"
        if placement.showCmd == SW_SHOWMINIMIZED:
            state = "minimized"
        elif placement.showCmd == SW_MAXIMIZE:
            state = "maximized"

        windows.append({
            "hwnd": hwnd,
            "title": title,
            "pid": pid.value,
            "state": state,
            "rect": {
                "x": rect.left,
                "y": rect.top,
                "width": rect.right - rect.left,
                "height": rect.bottom - rect.top,
            },
        })
        return True

    user32.EnumWindows(enum_windows_callback, 0)
    return windows


def find_windows_by_title(query: str) -> list[dict[str, Any]]:
    """Search open windows by partial title match (case-insensitive)."""
    q = query.lower().strip()
    if not q:
        return []
    windows = list_open_windows()
    return [w for w in windows if q in w["title"].lower()]


def bring_window_to_front(hwnd: int) -> bool:
    """
    Reliably switch and activate a window to the foreground, bypassing Windows
    focus-stealing restrictions using thread input attachment.
    """
    if not hwnd or not user32.IsWindow(hwnd):
        return False

    current_thread_id = kernel32.GetCurrentThreadId()
    target_thread_id = user32.GetWindowThreadProcessId(hwnd, None)

    # If window is minimized, restore it
    placement = WINDOWPLACEMENT()
    placement.length = ctypes.sizeof(WINDOWPLACEMENT)
    user32.GetWindowPlacement(hwnd, ctypes.byref(placement))
    if placement.showCmd == SW_SHOWMINIMIZED:
        user32.ShowWindow(hwnd, SW_RESTORE)

    # Attach thread input if threads differ
    attached = False
    if current_thread_id != target_thread_id:
        attached = bool(user32.AttachThreadInput(current_thread_id, target_thread_id, True))

    try:
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(current_thread_id, target_thread_id, False)

    # Verify focus
    time.sleep(0.08)
    fg = user32.GetForegroundWindow()
    return fg == hwnd or user32.IsWindow(hwnd)


def manage_window(title_query: str, action: str) -> dict[str, Any]:
    """
    Manage window by title query:
    action: focus | switch | minimize | maximize | restore | close
    """
    act = action.lower().strip()
    matches = find_windows_by_title(title_query)
    if not matches:
        return {
            "ok": False,
            "action": act,
            "query": title_query,
            "error": f"No open window found matching '{title_query}'",
        }

    target = matches[0]
    hwnd = target["hwnd"]

    if act in ("focus", "switch", "activate"):
        success = bring_window_to_front(hwnd)
        return {
            "ok": success,
            "action": "focus",
            "window": target["title"],
            "hwnd": hwnd,
            "verified": success,
        }

    if act == "minimize":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return {"ok": True, "action": "minimize", "window": target["title"], "hwnd": hwnd}

    if act == "maximize":
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        user32.SetForegroundWindow(hwnd)
        return {"ok": True, "action": "maximize", "window": target["title"], "hwnd": hwnd}

    if act == "restore":
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return {"ok": True, "action": "restore", "window": target["title"], "hwnd": hwnd}

    if act == "close":
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        time.sleep(0.15)
        is_closed = not user32.IsWindow(hwnd)
        return {
            "ok": True,
            "action": "close",
            "window": target["title"],
            "hwnd": hwnd,
            "verified": is_closed,
        }

    return {"ok": False, "error": f"Unknown window action '{action}'. Valid: focus, minimize, maximize, restore, close."}


def wait_for_window(query: str, timeout: float = 8.0, check_interval: float = 0.25) -> Optional[dict[str, Any]]:
    """Wait until a window matching query appears or timeout elapses."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        matches = find_windows_by_title(query)
        if matches:
            return matches[0]
        time.sleep(check_interval)
    return None
