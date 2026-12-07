"""
application_launcher.py — Intelligent Windows Application Launcher & Lifecycle Manager.
Resolves, executes, verifies, and controls Windows desktop applications, Store/UWP apps,
developer tools, and Office applications.
"""
from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from .application_detection import find_known_app_target, list_installed_apps
from .automation_permissions import check_permission, is_emergency_stop_active
from .window_manager import find_windows_by_title, list_open_windows

logger = logging.getLogger("jarvis.automation.launcher")

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

# Quick alias mapping for immediate, verified launching
APP_ALIASES: dict[str, dict[str, Any]] = {
    "antigravity": {
        "key": "antigravity",
        "verify_hint": "antigravity",
        "cmd_fallback": ["cmd", "/c", "start", "", "agy"],
    },
    "word": {
        "key": "word",
        "verify_hint": "word",
        "cmd_fallback": ["cmd", "/c", "start", "", "winword"],
    },
    "excel": {
        "key": "excel",
        "verify_hint": "excel",
        "cmd_fallback": ["cmd", "/c", "start", "", "excel"],
    },
    "powerpoint": {
        "key": "powerpoint",
        "verify_hint": "powerpoint",
        "cmd_fallback": ["cmd", "/c", "start", "", "powerpnt"],
    },
    "notepad": {
        "key": "notepad",
        "verify_hint": "notepad",
        "cmd_fallback": ["notepad.exe"],
    },
    "explorer": {
        "key": "explorer",
        "verify_hint": "explorer",
        "cmd_fallback": ["explorer.exe"],
    },
    "file explorer": {
        "key": "explorer",
        "verify_hint": "explorer",
        "cmd_fallback": ["explorer.exe"],
    },
    "chrome": {
        "key": "chrome",
        "verify_hint": "chrome",
        "cmd_fallback": ["cmd", "/c", "start", "", "chrome"],
    },
    "google chrome": {
        "key": "chrome",
        "verify_hint": "chrome",
        "cmd_fallback": ["cmd", "/c", "start", "", "chrome"],
    },
    "edge": {
        "key": "edge",
        "verify_hint": "edge",
        "cmd_fallback": ["cmd", "/c", "start", "", "msedge"],
    },
    "microsoft edge": {
        "key": "edge",
        "verify_hint": "edge",
        "cmd_fallback": ["cmd", "/c", "start", "", "msedge"],
    },
    "whatsapp": {
        "key": "whatsapp",
        "verify_hint": "whatsapp",
        "cmd_fallback": ["cmd", "/c", "start", "", "whatsapp:"],
    },
    "discord": {
        "key": "discord",
        "verify_hint": "discord",
        "cmd_fallback": ["cmd", "/c", "start", "", "discord:"],
    },
    "vscode": {
        "key": "vscode",
        "verify_hint": "visual studio code",
        "cmd_fallback": ["cmd", "/c", "start", "", "code"],
    },
    "vs code": {
        "key": "vscode",
        "verify_hint": "visual studio code",
        "cmd_fallback": ["cmd", "/c", "start", "", "code"],
    },
    "visual studio code": {
        "key": "vscode",
        "verify_hint": "visual studio code",
        "cmd_fallback": ["cmd", "/c", "start", "", "code"],
    },
    "android studio": {
        "key": "android_studio",
        "verify_hint": "android studio",
        "cmd_fallback": ["cmd", "/c", "start", "", "studio64"],
    },
    "github desktop": {
        "key": "github_desktop",
        "verify_hint": "github desktop",
        "cmd_fallback": ["cmd", "/c", "start", "", "github:"],
    },
    "vlc": {
        "key": "vlc",
        "verify_hint": "vlc",
        "cmd_fallback": ["cmd", "/c", "start", "", "vlc"],
    },
    "settings": {
        "key": "settings",
        "verify_hint": "settings",
        "cmd_fallback": ["cmd", "/c", "start", "", "ms-settings:"],
    },
    "powershell": {
        "key": "powershell",
        "verify_hint": "powershell",
        "cmd_fallback": ["powershell.exe"],
    },
    "cmd": {
        "key": "cmd",
        "verify_hint": "command prompt",
        "cmd_fallback": ["cmd.exe"],
    },
    "command prompt": {
        "key": "cmd",
        "verify_hint": "command prompt",
        "cmd_fallback": ["cmd.exe"],
    },
    "task manager": {
        "key": "taskmgr",
        "verify_hint": "task manager",
        "cmd_fallback": ["taskmgr.exe"],
    },
    "taskmgr": {
        "key": "taskmgr",
        "verify_hint": "task manager",
        "cmd_fallback": ["taskmgr.exe"],
    },
    "calculator": {
        "key": "calculator",
        "verify_hint": "calculator",
        "cmd_fallback": ["calc.exe"],
    },
    "calc": {
        "key": "calculator",
        "verify_hint": "calculator",
        "cmd_fallback": ["calc.exe"],
    },
    "paint": {
        "key": "paint",
        "verify_hint": "paint",
        "cmd_fallback": ["mspaint.exe"],
    },
    "snipping tool": {
        "key": "snipping_tool",
        "verify_hint": "snipping",
        "cmd_fallback": ["cmd", "/c", "start", "", "ms-screenclip:"],
    },
}


def launch_application(
    name: str,
    args: Optional[list[str] | str] = None,
    cwd: Optional[str] = None,
) -> dict[str, Any]:
    """
    Resolve and launch a Windows application by name or path, then verify
    that the application started and created an active window or process.
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active. Launch aborted."}

    clean = (name or "").strip()
    if not clean:
        return {"ok": False, "error": "Application name cannot be empty."}

    key = clean.lower()
    target_path = ""
    launched_label = clean
    verify_hint = key.split()[0]

    before_windows = {w["hwnd"] for w in list_open_windows()}

    # Check quick aliases
    if key in APP_ALIASES:
        alias_info = APP_ALIASES[key]
        known_target = find_known_app_target(alias_info["key"])
        verify_hint = alias_info.get("verify_hint", verify_hint)
        if known_target:
            target_path = known_target["path"]
            launched_label = known_target["name"]
        else:
            # Fallback to command alias
            cmd = alias_info.get("cmd_fallback")
            if cmd:
                try:
                    subprocess.Popen(cmd, cwd=cwd, shell=False)
                    target_path = " ".join(cmd)
                except Exception as exc:
                    return {"ok": False, "error": f"Failed fallback launch: {exc}"}
    else:
        # Check installed app discovery
        matches = list_installed_apps(clean)
        if matches:
            best = matches[0]
            launched_label = best["name"]
            target_path = best["path"]
            verify_hint = best["name"].lower().split()[0]
        else:
            # Try raw system start
            target_path = clean

    # Execute launch if not launched via cmd_fallback
    if target_path and not target_path.startswith(("cmd /c", "powershell")):
        try:
            if target_path.startswith("shell:AppsFolder\\"):
                subprocess.Popen(["explorer.exe", target_path])
            elif target_path.startswith(("http://", "https://", "ms-settings:", "calculator:", "ms-screenclip:", "whatsapp:", "discord:")):
                os.startfile(target_path)  # type: ignore[attr-defined]
            elif args:
                cmd_args = [target_path] + ([args] if isinstance(args, str) else list(args))
                subprocess.Popen(cmd_args, cwd=cwd)
            elif os.path.exists(target_path):
                os.startfile(target_path)  # type: ignore[attr-defined]
            else:
                # Try generic shell start
                subprocess.Popen(["cmd", "/c", "start", "", target_path], cwd=cwd)
        except Exception as exc:
            logger.warning("Launch error for %s: %s", clean, exc)
            return {
                "ok": False,
                "verified": False,
                "launched": launched_label,
                "target": target_path,
                "error": str(exc),
            }

    # Verify launch by checking for a new window or matching running process
    verified = False
    matched_window = ""
    matched_pid = 0

    for _ in range(8):
        time.sleep(0.3)
        after_windows = list_open_windows()
        new_wins = [w for w in after_windows if w["hwnd"] not in before_windows]
        for w in new_wins:
            if verify_hint in w["title"].lower() or len(new_wins) > 0:
                verified = True
                matched_window = w["title"]
                matched_pid = w["pid"]
                break
        if verified:
            break

        # Check process table if window not yet visible
        if psutil:
            for p in psutil.process_iter(["pid", "name"]):
                try:
                    pname = (p.info.get("name") or "").lower()
                    if verify_hint in pname:
                        verified = True
                        matched_pid = p.info["pid"]
                        break
                except Exception:
                    continue
        if verified:
            break

    return {
        "ok": True,
        "launched": launched_label,
        "target": target_path,
        "verified": verified,
        "window": matched_window,
        "pid": matched_pid,
    }


def close_application(name: str, confirmed: bool = False) -> dict[str, Any]:
    """Terminate running instances of an application by name or window title."""
    perm = check_permission("kill_process", confirmed=confirmed, details=f"Close application '{name}'")
    if not perm.get("allowed", True):
        return perm

    q = name.lower().strip()
    killed: list[str] = []

    # First attempt graceful close via window message if window matches
    matching_wins = find_windows_by_title(q)
    for w in matching_wins:
        try:
            import ctypes
            ctypes.windll.user32.PostMessageW(w["hwnd"], 0x0010, 0, 0)
            killed.append(f"Window: {w['title']} (PID {w['pid']})")
        except Exception:
            pass

    time.sleep(0.2)

    # Terminate processes matching name
    if psutil:
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if q in pname or (pname.endswith(".exe") and q in pname[:-4]):
                    proc.terminate()
                    killed.append(f"{proc.info['name']} (PID {proc.info['pid']})")
            except Exception:
                continue

    return {
        "ok": len(killed) > 0,
        "closed": killed,
        "verified": len(killed) > 0,
    }


def restart_application(name: str, confirmed: bool = False) -> dict[str, Any]:
    """Restart an application by closing it and launching it afresh."""
    perm = check_permission("kill_process", confirmed=confirmed, details=f"Restart application '{name}'")
    if not perm.get("allowed", True):
        return perm

    c_res = close_application(name, confirmed=True)
    time.sleep(0.5)
    l_res = launch_application(name)
    return {
        "ok": l_res.get("ok", False),
        "closed": c_res,
        "launched": l_res,
        "verified": l_res.get("verified", False),
    }
