"""
mouse_controller.py — Windows Mouse Automation Controller.
Supports precise cursor movement, clicking, double clicking, dragging, and scrolling
with PyAutoGUI and pure Win32 API fallback.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import time
from typing import Any, Optional

from .automation_permissions import is_emergency_stop_active

logger = logging.getLogger("jarvis.automation.mouse")

user32 = ctypes.windll.user32

try:
    import pyautogui
    pyautogui.FAILSAFE = True
except ImportError:
    pyautogui = None  # type: ignore

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800


def get_position() -> dict[str, int]:
    """Get the current screen coordinates of the mouse cursor."""
    if pyautogui:
        pos = pyautogui.position()
        return {"x": pos.x, "y": pos.y}
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return {"x": pt.x, "y": pt.y}


def move_to(x: int, y: int, duration: float = 0.0) -> dict[str, Any]:
    """Move mouse to absolute screen coordinates (x, y)."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active. Mouse move aborted."}

    if pyautogui:
        pyautogui.moveTo(x, y, duration=duration)
    else:
        user32.SetCursorPos(int(x), int(y))

    return {"ok": True, "action": "move", "x": x, "y": y}


def click(
    x: Optional[int] = None,
    y: Optional[int] = None,
    button: str = "left",
    clicks: int = 1,
) -> dict[str, Any]:
    """Click mouse button at current or specified coordinates."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active. Mouse click aborted."}

    btn = button.lower().strip()
    if x is not None and y is not None:
        move_to(x, y)

    pos = get_position()

    if pyautogui:
        if clicks == 2:
            pyautogui.doubleClick(button=btn)
        elif clicks == 3:
            pyautogui.tripleClick(button=btn)
        else:
            pyautogui.click(button=btn)
    else:
        # Win32 fallback
        down_flag = MOUSEEVENTF_LEFTDOWN if btn == "left" else MOUSEEVENTF_RIGHTDOWN if btn == "right" else MOUSEEVENTF_MIDDLEDOWN
        up_flag = MOUSEEVENTF_LEFTUP if btn == "left" else MOUSEEVENTF_RIGHTUP if btn == "right" else MOUSEEVENTF_MIDDLEUP

        for _ in range(clicks):
            user32.mouse_event(down_flag, 0, 0, 0, 0)
            time.sleep(0.02)
            user32.mouse_event(up_flag, 0, 0, 0, 0)
            time.sleep(0.04)

    return {"ok": True, "action": "click", "button": btn, "clicks": clicks, "x": pos["x"], "y": pos["y"]}


def double_click(x: Optional[int] = None, y: Optional[int] = None) -> dict[str, Any]:
    """Double-click left mouse button."""
    return click(x=x, y=y, button="left", clicks=2)


def right_click(x: Optional[int] = None, y: Optional[int] = None) -> dict[str, Any]:
    """Right-click mouse button."""
    return click(x=x, y=y, button="right", clicks=1)


def scroll(clicks: int = 3, direction: str = "down") -> dict[str, Any]:
    """Scroll mouse wheel up or down."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    amt = clicks if direction.lower() == "up" else -clicks
    if pyautogui:
        pyautogui.scroll(amt * 100)
    else:
        wheel_delta = amt * 120
        user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, wheel_delta, 0)

    return {"ok": True, "action": "scroll", "direction": direction, "amount": clicks}


def drag_to(x: int, y: int, duration: float = 0.5) -> dict[str, Any]:
    """Drag mouse cursor from current position to (x, y)."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    if pyautogui:
        pyautogui.dragTo(x, y, duration=duration, button="left")
    else:
        user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.05)
        user32.SetCursorPos(int(x), int(y))
        time.sleep(0.05)
        user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)

    return {"ok": True, "action": "drag", "target_x": x, "target_y": y}
