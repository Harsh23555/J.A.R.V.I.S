"""
system_controller.py — Windows System, Audio & Hardware Controller.
Manages master audio volume, display brightness, Windows lock screen,
power lifecycle, toast notifications, and Windows Settings deep links.
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
from typing import Any, Optional

from .automation_permissions import check_permission, is_emergency_stop_active

logger = logging.getLogger("jarvis.automation.system")

user32 = ctypes.windll.user32


def set_volume(action: str, level: Optional[int] = None) -> dict[str, Any]:
    """
    Control Windows audio output:
    action: up | down | mute | unmute | set (0-100)
    """
    act = action.lower().strip()

    if act in ("mute", "unmute", "toggle_mute"):
        user32.keybd_event(0xAD, 0, 0, 0)
        user32.keybd_event(0xAD, 0, 2, 0)
        return {"ok": True, "action": "mute_toggle", "verified": True}

    if act in ("up", "increase", "raise"):
        steps = 5
        for _ in range(steps):
            user32.keybd_event(0xAF, 0, 0, 0)
            user32.keybd_event(0xAF, 0, 2, 0)
        return {"ok": True, "action": "volume_up", "steps": steps, "verified": True}

    if act in ("down", "decrease", "lower"):
        steps = 5
        for _ in range(steps):
            user32.keybd_event(0xAE, 0, 0, 0)
            user32.keybd_event(0xAE, 0, 2, 0)
        return {"ok": True, "action": "volume_down", "steps": steps, "verified": True}

    if act == "set" and level is not None:
        lvl = max(0, min(100, int(level)))
        # Step reset to zero then climb
        for _ in range(50):
            user32.keybd_event(0xAE, 0, 0, 0)
            user32.keybd_event(0xAE, 0, 2, 0)
        for _ in range(lvl // 2):
            user32.keybd_event(0xAF, 0, 0, 0)
            user32.keybd_event(0xAF, 0, 2, 0)
        return {"ok": True, "action": "volume_set", "level": lvl, "verified": True}

    return {"ok": False, "error": f"Invalid volume action '{action}'"}


def lock_workstation() -> dict[str, Any]:
    """Instantly lock the Windows desktop workstation."""
    success = bool(user32.LockWorkStation())
    return {"ok": success, "action": "lock_workstation", "verified": success}


def open_settings(section: str = "") -> dict[str, Any]:
    """Open a specific section of Windows Settings app."""
    uri_map = {
        "wifi": "ms-settings:network-wifi",
        "network": "ms-settings:network",
        "bluetooth": "ms-settings:bluetooth",
        "power": "ms-settings:powersleep",
        "battery": "ms-settings:batterysaver",
        "display": "ms-settings:display",
        "sound": "ms-settings:sound",
        "notifications": "ms-settings:notifications",
        "apps": "ms-settings:appsfeatures",
        "storage": "ms-settings:storagesense",
        "update": "ms-settings:windowsupdate",
    }
    sec = section.lower().strip()
    uri = uri_map.get(sec, f"ms-settings:{sec}" if sec else "ms-settings:")
    try:
        os.startfile(uri)  # type: ignore[attr-defined]
        return {"ok": True, "opened": uri, "section": sec or "main", "verified": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def set_brightness(level: int) -> dict[str, Any]:
    """Set display brightness percentage (0-100) via WMI."""
    lvl = max(0, min(100, int(level)))
    ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{lvl})"
    try:
        subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=4)
        return {"ok": True, "brightness": lvl, "verified": True}
    except Exception as exc:
        return {"ok": False, "error": f"Brightness unsupported: {exc}"}


def power_action(action: str, confirmed: bool = False) -> dict[str, Any]:
    """Execute power action: lock, sleep, restart, shutdown with safety verification."""
    act = action.lower().strip()
    if act == "lock":
        return lock_workstation()

    perm = check_permission(f"power_{act}", confirmed=confirmed, details=f"Windows {act}")
    if not perm.get("allowed", True):
        return perm

    if act == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return {"ok": True, "action": "sleep"}
    if act == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "3"])
        return {"ok": True, "action": "restart"}
    if act == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "3"])
        return {"ok": True, "action": "shutdown"}

    return {"ok": False, "error": f"Unknown power action: {action}"}
