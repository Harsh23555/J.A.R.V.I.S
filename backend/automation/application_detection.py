"""
application_detection.py — Comprehensive Windows Application Detection.
Discovers installed desktop software, UWP/Microsoft Store apps, Start Menu shortcuts,
registry app paths, running processes, active windows, and specialized development tools.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("jarvis.automation.detection")

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

_APP_CACHE: list[dict[str, Any]] = []
_APP_CACHE_TS: float = 0.0

# Known application definitions and executables/protocols
KNOWN_APPLICATIONS: dict[str, dict[str, Any]] = {
    "antigravity": {
        "display_name": "Antigravity",
        "aliases": ["antigravity", "google antigravity", "agy", "antigravity ide"],
        "executables": ["antigravity.exe", "agy.cmd", "agy.exe"],
        "common_paths": [
            r"~\AppData\Local\Programs\Antigravity\Antigravity.exe",
            r"C:\Program Files\Antigravity\Antigravity.exe",
            r"C:\Users\%USERNAME%\.gemini\antigravity\bin\agy.cmd",
        ],
        "category": "developer",
    },
    "word": {
        "display_name": "Microsoft Word",
        "aliases": ["word", "microsoft word", "winword", "ms word"],
        "executables": ["winword.exe"],
        "common_paths": [
            r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE",
            r"C:\Program Files (x86)\Microsoft Office\root\Office16\WINWORD.EXE",
            r"C:\Program Files\Microsoft Office\Office15\WINWORD.EXE",
        ],
        "category": "office",
    },
    "excel": {
        "display_name": "Microsoft Excel",
        "aliases": ["excel", "microsoft excel", "ms excel", "spreadsheet"],
        "executables": ["excel.exe"],
        "common_paths": [
            r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE",
            r"C:\Program Files (x86)\Microsoft Office\root\Office16\EXCEL.EXE",
        ],
        "category": "office",
    },
    "powerpoint": {
        "display_name": "Microsoft PowerPoint",
        "aliases": ["powerpoint", "ppt", "powerpnt", "ms powerpoint"],
        "executables": ["powerpnt.exe"],
        "common_paths": [
            r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE",
            r"C:\Program Files (x86)\Microsoft Office\root\Office16\POWERPNT.EXE",
        ],
        "category": "office",
    },
    "notepad": {
        "display_name": "Notepad",
        "aliases": ["notepad", "text editor"],
        "executables": ["notepad.exe"],
        "common_paths": [r"C:\Windows\System32\notepad.exe"],
        "category": "utilities",
    },
    "explorer": {
        "display_name": "File Explorer",
        "aliases": ["explorer", "file explorer", "windows explorer", "files"],
        "executables": ["explorer.exe"],
        "common_paths": [r"C:\Windows\explorer.exe"],
        "category": "system",
    },
    "chrome": {
        "display_name": "Google Chrome",
        "aliases": ["chrome", "google chrome", "browser"],
        "executables": ["chrome.exe"],
        "common_paths": [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"~\AppData\Local\Google\Chrome\Application\chrome.exe",
        ],
        "category": "browser",
    },
    "edge": {
        "display_name": "Microsoft Edge",
        "aliases": ["edge", "microsoft edge", "ms edge"],
        "executables": ["msedge.exe"],
        "common_paths": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
        "category": "browser",
    },
    "whatsapp": {
        "display_name": "WhatsApp Desktop",
        "aliases": ["whatsapp", "whatsapp desktop"],
        "executables": ["WhatsApp.exe"],
        "uwp_id": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
        "common_paths": [
            r"~\AppData\Local\WhatsApp\WhatsApp.exe",
        ],
        "category": "communication",
    },
    "discord": {
        "display_name": "Discord",
        "aliases": ["discord"],
        "executables": ["Discord.exe"],
        "common_paths": [
            r"~\AppData\Local\Discord\Update.exe --processStart Discord.exe",
            r"~\AppData\Local\Discord\app-*\Discord.exe",
        ],
        "category": "communication",
    },
    "vscode": {
        "display_name": "Visual Studio Code",
        "aliases": ["code", "vscode", "vs code", "visual studio code"],
        "executables": ["code.exe", "code.cmd"],
        "common_paths": [
            r"~\AppData\Local\Programs\Microsoft VS Code\Code.exe",
            r"C:\Program Files\Microsoft VS Code\Code.exe",
        ],
        "category": "developer",
    },
    "android_studio": {
        "display_name": "Android Studio",
        "aliases": ["android studio", "studio", "android"],
        "executables": ["studio64.exe", "studio.exe"],
        "common_paths": [
            r"C:\Program Files\Android\Android Studio\bin\studio64.exe",
            r"C:\Program Files\Android\Android Studio\studio64.exe",
        ],
        "category": "developer",
    },
    "github_desktop": {
        "display_name": "GitHub Desktop",
        "aliases": ["github desktop", "github"],
        "executables": ["GitHubDesktop.exe"],
        "common_paths": [
            r"~\AppData\Local\GitHubDesktop\GitHubDesktop.exe",
        ],
        "category": "developer",
    },
    "vlc": {
        "display_name": "VLC Media Player",
        "aliases": ["vlc", "vlc media player", "media player"],
        "executables": ["vlc.exe"],
        "common_paths": [
            r"C:\Program Files\VideoLAN\VLC\vlc.exe",
            r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
        ],
        "category": "media",
    },
    "settings": {
        "display_name": "Windows Settings",
        "aliases": ["settings", "windows settings"],
        "uri": "ms-settings:",
        "category": "system",
    },
    "powershell": {
        "display_name": "PowerShell",
        "aliases": ["powershell", "pwsh", "windows powershell"],
        "executables": ["pwsh.exe", "powershell.exe"],
        "common_paths": [
            r"C:\Program Files\PowerShell\7\pwsh.exe",
            r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
        ],
        "category": "system",
    },
    "cmd": {
        "display_name": "Command Prompt",
        "aliases": ["cmd", "command prompt", "terminal", "console"],
        "executables": ["cmd.exe"],
        "common_paths": [r"C:\Windows\System32\cmd.exe"],
        "category": "system",
    },
    "taskmgr": {
        "display_name": "Task Manager",
        "aliases": ["task manager", "taskmgr", "task manager"],
        "executables": ["taskmgr.exe"],
        "common_paths": [r"C:\Windows\System32\taskmgr.exe"],
        "category": "system",
    },
    "calculator": {
        "display_name": "Calculator",
        "aliases": ["calc", "calculator"],
        "executables": ["calc.exe"],
        "uri": "calculator:",
        "common_paths": [r"C:\Windows\System32\calc.exe"],
        "category": "utilities",
    },
    "paint": {
        "display_name": "Paint",
        "aliases": ["paint", "mspaint"],
        "executables": ["mspaint.exe"],
        "common_paths": [r"C:\Windows\System32\mspaint.exe"],
        "category": "utilities",
    },
    "snipping_tool": {
        "display_name": "Snipping Tool",
        "aliases": ["snipping tool", "snip", "snip & sketch"],
        "executables": ["SnippingTool.exe"],
        "uri": "ms-screenclip:",
        "common_paths": [
            r"C:\Windows\System32\SnippingTool.exe",
        ],
        "category": "utilities",
    },
}


def _expand(p: str) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(p))
    return Path(expanded)


def find_known_app_target(key: str) -> Optional[dict[str, Any]]:
    """Check if a known application is installed by checking PATH and common paths."""
    info = KNOWN_APPLICATIONS.get(key.lower())
    if not info:
        return None

    # 1. URI protocol if direct launch
    if "uri" in info:
        return {
            "name": info["display_name"],
            "path": info["uri"],
            "type": "protocol",
            "category": info.get("category", "general"),
        }

    # 2. Check PATH
    for exe in info.get("executables", []):
        loc = shutil.which(exe)
        if loc and os.path.exists(loc):
            return {
                "name": info["display_name"],
                "path": loc,
                "type": "executable",
                "category": info.get("category", "general"),
            }

    # 3. Check common known paths
    for p_str in info.get("common_paths", []):
        expanded = _expand(p_str)
        if "*" in str(expanded):
            # Glob search (e.g. Discord app-*)
            parent = expanded.parent
            if parent.exists():
                matches = list(parent.glob(expanded.name))
                if matches and matches[0].exists():
                    return {
                        "name": info["display_name"],
                        "path": str(matches[0]),
                        "type": "executable",
                        "category": info.get("category", "general"),
                    }
        elif expanded.exists():
            return {
                "name": info["display_name"],
                "path": str(expanded),
                "type": "executable",
                "category": info.get("category", "general"),
            }

    # 4. Check Antigravity special paths (Gemini Antigravity)
    if key == "antigravity":
        home = Path.home()
        candidates = [
            home / ".gemini" / "antigravity" / "bin" / "agy.cmd",
            home / "AppData" / "Local" / "Programs" / "Antigravity" / "Antigravity.exe",
            home / "AppData" / "Local" / "Antigravity" / "Antigravity.exe",
        ]
        for c in candidates:
            if c.exists():
                return {
                    "name": "Antigravity",
                    "path": str(c),
                    "type": "executable",
                    "category": "developer",
                }

    # 5. UWP AppID
    if "uwp_id" in info:
        return {
            "name": info["display_name"],
            "path": f"shell:AppsFolder\\{info['uwp_id']}",
            "type": "uwp",
            "category": info.get("category", "general"),
        }

    return None


def list_installed_apps(query: str = "", refresh: bool = False) -> list[dict[str, Any]]:
    """
    Discover installed Windows applications from:
    1. Built-in known applications table
    2. Start Menu shortcuts (.lnk) in ProgramData and AppData
    3. Windows Registry App Paths (HKLM & HKCU)
    4. UWP / Windows Store Apps (Get-StartApps)
    """
    global _APP_CACHE, _APP_CACHE_TS
    now = time.time()
    if not refresh and _APP_CACHE and (now - _APP_CACHE_TS) < 180:
        apps = _APP_CACHE
    else:
        apps: list[dict[str, Any]] = []
        seen: set[str] = set()

        # Step 1: Add verified known applications first
        for key in KNOWN_APPLICATIONS:
            target = find_known_app_target(key)
            if target:
                name_low = target["name"].lower()
                if name_low not in seen:
                    seen.add(name_low)
                    apps.append(target)

        # Step 2: Start Menu shortcuts
        start_dirs = [
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
            Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
        ]
        for base in start_dirs:
            if not base.exists():
                continue
            try:
                for lnk in base.rglob("*.lnk"):
                    stem = lnk.stem
                    stem_low = stem.lower()
                    if stem_low not in seen and not stem_low.startswith(("uninstall", "readme", "documentation")):
                        seen.add(stem_low)
                        apps.append({
                            "name": stem,
                            "path": str(lnk),
                            "type": "shortcut",
                            "category": "installed",
                        })
            except Exception as exc:
                logger.debug("Error reading Start Menu folder %s: %s", base, exc)

        # Step 3: Registry App Paths
        ps_reg = (
            "Get-ChildItem 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths',"
            "'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths' -ErrorAction SilentlyContinue | "
            "ForEach-Object { $p = (Get-ItemProperty $_.PSPath).'(default)'; "
            "if ($p) { Write-Output ($_.PSChildName -replace '\\.exe$','') + '|' + $p } }"
        )
        try:
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_reg], text=True, timeout=5)
            for line in out.splitlines():
                if "|" in line:
                    name, path = line.split("|", 1)
                    name = name.strip()
                    name_low = name.lower()
                    if name and name_low not in seen:
                        seen.add(name_low)
                        apps.append({
                            "name": name,
                            "path": path.strip().strip('"'),
                            "type": "registry",
                            "category": "installed",
                        })
        except Exception as exc:
            logger.debug("Registry App Paths check error: %s", exc)

        # Step 4: UWP / Microsoft Store Apps
        ps_uwp = "Get-StartApps | ForEach-Object { Write-Output ($_.Name + '|' + $_.AppID) }"
        try:
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_uwp], text=True, timeout=5)
            for line in out.splitlines():
                if "|" in line:
                    name, app_id = line.split("|", 1)
                    name = name.strip()
                    name_low = name.lower()
                    if name and name_low not in seen:
                        seen.add(name_low)
                        apps.append({
                            "name": name,
                            "path": f"shell:AppsFolder\\{app_id.strip()}",
                            "type": "uwp",
                            "category": "store",
                        })
        except Exception as exc:
            logger.debug("UWP app detection error: %s", exc)

        apps.sort(key=lambda a: a["name"].lower())
        _APP_CACHE = apps
        _APP_CACHE_TS = now

    q = (query or "").lower().strip()
    if not q:
        return apps[:250]

    # Exact matches first, then prefix, then substring
    exact = [a for a in apps if a["name"].lower() == q]
    starts = [a for a in apps if a["name"].lower().startswith(q) and a not in exact]
    contains = [a for a in apps if q in a["name"].lower() and a not in exact and a not in starts]
    return (exact + starts + contains)[:100]


def get_running_applications() -> list[dict[str, Any]]:
    """
    Identify currently running desktop applications with PID, name, memory,
    CPU usage, and active window titles.
    """
    running: list[dict[str, Any]] = []
    seen_pids: set[int] = set()

    if psutil:
        for p in psutil.process_iter(["pid", "name", "exe", "memory_info", "cpu_percent"]):
            try:
                pid = p.info["pid"]
                if pid <= 4 or pid in seen_pids:
                    continue
                seen_pids.add(pid)
                name = p.info.get("name") or ""
                exe = p.info.get("exe") or ""
                mem_mb = round((p.info.get("memory_info").rss if p.info.get("memory_info") else 0) / (1024 * 1024), 1)

                # Filter for user-facing applications (exclude background system daemons)
                if exe and any(sub in exe.lower() for sub in ["program files", "users", "appdata"]):
                    running.append({
                        "pid": pid,
                        "name": name,
                        "exe": exe,
                        "memory_mb": mem_mb,
                        "cpu_percent": p.info.get("cpu_percent") or 0.0,
                    })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

    return sorted(running, key=lambda x: x["memory_mb"], reverse=True)[:60]


def is_application_running(name_or_exe: str) -> dict[str, Any]:
    """Check if an application is currently executing, returning matched processes."""
    q = name_or_exe.lower().strip()
    matches: list[dict[str, Any]] = []

    if psutil:
        for p in psutil.process_iter(["pid", "name", "exe"]):
            try:
                pname = (p.info.get("name") or "").lower()
                pexe = (p.info.get("exe") or "").lower()
                if q in pname or (pexe and q in pexe):
                    matches.append({
                        "pid": p.info["pid"],
                        "name": p.info.get("name"),
                        "exe": p.info.get("exe"),
                    })
            except Exception:
                continue

    return {
        "running": len(matches) > 0,
        "query": name_or_exe,
        "count": len(matches),
        "processes": matches[:5],
    }
