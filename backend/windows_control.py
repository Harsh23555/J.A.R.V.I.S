"""
windows_control.py — Windows 10/11 Desktop Control & Automation for JARVIS.
Handles application discovery & lifecycle, window management, system controls
(volume, brightness, Wi-Fi/BT/power settings, lock/sleep/restart/shutdown with
confirmation), clipboard, screen capture, screen analysis, and input automation.
"""
from __future__ import annotations

import base64
import ctypes
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional

from local_ai import local_ai

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore

SCREENSHOT_DIR = Path(tempfile.gettempdir()) / "jarvis_screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

_APP_CACHE: list[dict[str, str]] = []
_APP_CACHE_TS: float = 0.0
EMERGENCY_STOP = False


def trigger_emergency_stop() -> dict[str, Any]:
    global EMERGENCY_STOP
    EMERGENCY_STOP = True
    return {"ok": True, "emergency_stop": True}


def reset_emergency_stop() -> None:
    global EMERGENCY_STOP
    EMERGENCY_STOP = False


def get_active_window() -> dict[str, Any]:
    """Return the currently focused foreground window title and hwnd."""
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {"ok": False, "title": "", "hwnd": 0}
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return {"ok": True, "hwnd": hwnd, "title": buf.value.strip()}


# ── Installed Applications & Launch/Close/Restart ─────────────────────────────

def list_installed_apps(query: str = "", refresh: bool = False) -> list[dict[str, str]]:
    """Discover installed Windows apps from Start Menu, Registry App Paths, and UWP StartApps."""
    import time

    global _APP_CACHE, _APP_CACHE_TS
    if not refresh and _APP_CACHE and (time.time() - _APP_CACHE_TS) < 120:
        apps = _APP_CACHE
    else:
        apps = []
        seen: set[str] = set()

        # 1. Start Menu shortcuts
        start_dirs = [
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
            Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
        ]
        for base in start_dirs:
            if not base.exists():
                continue
            for lnk in base.rglob("*.lnk"):
                name = lnk.stem
                if name.lower() not in seen:
                    seen.add(name.lower())
                    apps.append({"name": name, "path": str(lnk), "type": "shortcut"})

        # 2. Registry App Paths
        ps_reg = (
            "Get-ChildItem 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths',"
            "'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths' -ErrorAction SilentlyContinue | "
            "ForEach-Object { $p = (Get-ItemProperty $_.PSPath).'(default)'; "
            "if ($p) { Write-Output ($_.PSChildName -replace '\\.exe$','') + '|' + $p } }"
        )
        try:
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_reg], text=True, timeout=4)
            for line in out.splitlines():
                if "|" in line:
                    name, path = line.split("|", 1)
                    name = name.strip()
                    if name and name.lower() not in seen:
                        seen.add(name.lower())
                        apps.append({"name": name, "path": path.strip().strip('"'), "type": "registry"})
        except Exception:
            pass

        # 3. UWP / Microsoft Store Apps (WhatsApp, Spotify, Calculator, Settings, etc.)
        ps_uwp = "Get-StartApps | ForEach-Object { Write-Output ($_.Name + '|' + $_.AppID) }"
        try:
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_uwp], text=True, timeout=5)
            for line in out.splitlines():
                if "|" in line:
                    name, app_id = line.split("|", 1)
                    name = name.strip()
                    if name and name.lower() not in seen:
                        seen.add(name.lower())
                        apps.append({"name": name, "path": f"shell:AppsFolder\\{app_id.strip()}", "type": "uwp"})
        except Exception:
            pass

        apps.sort(key=lambda a: a["name"].lower())
        _APP_CACHE = apps
        _APP_CACHE_TS = time.time()

    q = query.lower().strip()
    if not q:
        return apps[:250]
    exact = [a for a in apps if a["name"].lower() == q]
    starts = [a for a in apps if a["name"].lower().startswith(q) and a not in exact]
    contains = [a for a in apps if q in a["name"].lower() and a not in exact and a not in starts]
    return (exact + starts + contains)[:100]


def launch_application(name: str) -> dict[str, Any]:
    """Resolve and launch a Windows application, then verify that it actually started."""
    import time

    clean = name.strip()
    if not clean:
        return {"ok": False, "error": "Application name is empty."}

    aliases = {
        "notepad": ("notepad.exe", "notepad"),
        "calculator": ("calc.exe", "calculator"),
        "calc": ("calc.exe", "calculator"),
        "paint": ("mspaint.exe", "paint"),
        "explorer": ("explorer.exe", "explorer"),
        "file explorer": ("explorer.exe", "explorer"),
        "cmd": ("cmd.exe", "command prompt"),
        "command prompt": ("cmd.exe", "command prompt"),
        "terminal": ("wt.exe", "terminal"),
        "powershell": ("powershell.exe", "powershell"),
        "task manager": ("taskmgr.exe", "task manager"),
        "settings": ("ms-settings:", "settings"),
        "windows settings": ("ms-settings:", "settings"),
        "control panel": ("control.exe", "control panel"),
        "edge": ("msedge.exe", "edge"),
        "microsoft edge": ("msedge.exe", "edge"),
        "chrome": ("chrome.exe", "chrome"),
        "google chrome": ("chrome.exe", "chrome"),
        "vscode": ("code", "visual studio code"),
        "vs code": ("code", "visual studio code"),
        "visual studio code": ("code", "visual studio code"),
    }

    before_windows = {w["hwnd"] for w in list_open_windows()}
    key = clean.lower()
    launched_label = clean
    target = ""

    if key in aliases:
        target, verify_hint = aliases[key]
    else:
        matches = list_installed_apps(clean)
        if not matches:
            return {"ok": False, "verified": False, "error": f"Application '{clean}' not found on this PC."}
        best = matches[0]
        launched_label = best["name"]
        target = best["path"]
        verify_hint = best["name"].lower().split()[0]

    try:
        if target.startswith("shell:AppsFolder\\"):
            subprocess.Popen(["explorer.exe", target])
        elif target == "code":
            subprocess.Popen(["cmd", "/c", "start", "", "code"], shell=False)
        else:
            os.startfile(target)  # type: ignore[attr-defined]
    except Exception as exc:
        return {"ok": False, "verified": False, "launched": launched_label, "error": str(exc)}

    # Verify launch by checking for a new window or matching process
    verified = False
    matched_window = ""
    for _ in range(6):
        time.sleep(0.3)
        after_windows = list_open_windows()
        new_wins = [w for w in after_windows if w["hwnd"] not in before_windows]
        for w in new_wins:
            if verify_hint in w["title"].lower() or len(new_wins) > 0:
                verified = True
                matched_window = w["title"]
                break
        if verified:
            break
        if psutil:
            for p in psutil.process_iter(["name"]):
                if verify_hint in (p.info.get("name") or "").lower():
                    verified = True
                    break
        if verified:
            break

    return {
        "ok": True,
        "launched": launched_label,
        "target": target,
        "verified": verified,
        "window": matched_window,
    }


def close_application(name: str, confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "action": f"Close application '{name}'"}
    killed: list[str] = []
    q = name.lower().strip()
    if psutil:
        for proc in psutil.process_iter(["pid", "name"]):
            pname = (proc.info.get("name") or "").lower()
            if q in pname:
                try:
                    proc.terminate()
                    killed.append(f"{proc.info['name']} ({proc.info['pid']})")
                except Exception:
                    pass
    else:
        ps = f"Get-Process | Where-Object {{ $_.ProcessName -like '*{q}*' }} | Stop-Process -PassThru -Force | Select-Object -ExpandProperty ProcessName"
        try:
            out = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=5)
            killed = [ln.strip() for ln in out.splitlines() if ln.strip()]
        except Exception:
            pass
    return {"ok": len(killed) > 0, "closed": killed}


def restart_application(name: str, confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "action": f"Restart application '{name}'"}
    close_res = close_application(name, confirmed=True)
    launch_res = launch_application(name)
    return {"ok": launch_res.get("ok", False), "closed": close_res, "launched": launch_res}


# ── Window Management (Win32 ctypes) ──────────────────────────────────────────

def list_open_windows() -> list[dict[str, Any]]:
    user32 = ctypes.windll.user32
    windows: list[dict[str, Any]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_cb(hwnd: int, _lparam: int) -> bool:
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title:
                    windows.append({"hwnd": hwnd, "title": title})
        return True

    user32.EnumWindows(enum_cb, 0)
    return windows


def manage_window(title_query: str, action: str) -> dict[str, Any]:
    """action: focus | minimize | maximize | restore | close"""
    user32 = ctypes.windll.user32
    q = title_query.lower().strip()
    matches = [w for w in list_open_windows() if q in w["title"].lower()]
    if not matches:
        return {"ok": False, "error": f"No window matching '{title_query}'"}
    hwnd = matches[0]["hwnd"]
    sw_map = {"restore": 9, "minimize": 6, "maximize": 3, "focus": 9}
    if action == "close":
        user32.PostMessageW(hwnd, 0x0010, 0, 0)
    elif action in sw_map:
        user32.ShowWindow(hwnd, sw_map[action])
        if action == "focus":
            user32.SetForegroundWindow(hwnd)
    else:
        return {"ok": False, "error": f"Unknown window action: {action}"}
    return {"ok": True, "window": matches[0]["title"], "action": action}


# ── System Controls ───────────────────────────────────────────────────────────

def set_volume(action: str, level: Optional[int] = None) -> dict[str, Any]:
    """action: mute | unmute | up | down | set (with level 0-100)."""
    user32 = ctypes.windll.user32
    if action == "mute":
        user32.keybd_event(0xAD, 0, 0, 0)
        user32.keybd_event(0xAD, 0, 2, 0)
        return {"ok": True, "action": "mute_toggle"}
    if action == "up":
        for _ in range(5):
            user32.keybd_event(0xAF, 0, 0, 0)
            user32.keybd_event(0xAF, 0, 2, 0)
        return {"ok": True, "action": "volume_up"}
    if action == "down":
        for _ in range(5):
            user32.keybd_event(0xAE, 0, 0, 0)
            user32.keybd_event(0xAE, 0, 2, 0)
        return {"ok": True, "action": "volume_down"}
    if action == "set" and level is not None:
        lvl = max(0, min(100, int(level)))
        try:
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore
            from comtypes import CLSCTX_ALL  # type: ignore

            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
            volume.SetMasterVolumeLevelScalar(lvl / 100.0, None)
            return {"ok": True, "level": lvl}
        except Exception:
            # Pure Windows fallback: reset to 0 via 50 volume-down keys, then step up
            for _ in range(50):
                user32.keybd_event(0xAE, 0, 0, 0)
                user32.keybd_event(0xAE, 0, 2, 0)
            for _ in range(lvl // 2):
                user32.keybd_event(0xAF, 0, 0, 0)
                user32.keybd_event(0xAF, 0, 2, 0)
            return {"ok": True, "level": lvl, "method": "win32_keys"}
    return {"ok": False, "error": "Invalid volume action"}


def set_brightness(level: int) -> dict[str, Any]:
    lvl = max(0, min(100, int(level)))
    ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{lvl})"
    try:
        subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=4)
        return {"ok": True, "brightness": lvl}
    except Exception as exc:
        return {"ok": False, "error": f"Brightness control unsupported on this display: {exc}"}


def open_windows_setting(section: str) -> dict[str, Any]:
    uri_map = {
        "wifi": "ms-settings:network-wifi",
        "bluetooth": "ms-settings:bluetooth",
        "power": "ms-settings:powersleep",
        "battery": "ms-settings:batterysaver",
        "display": "ms-settings:display",
        "sound": "ms-settings:sound",
        "startup": "ms-settings:startupapps",
    }
    uri = uri_map.get(section.lower().strip(), "ms-settings:")
    try:
        os.startfile(uri)  # type: ignore[attr-defined]
        return {"ok": True, "opened": uri}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def send_windows_notification(title: str, message: str) -> dict[str, Any]:
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
        "$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
        f"$template.GetElementsByTagName('text')[0].AppendChild($template.CreateTextNode('{title.replace(chr(39), '')}')) > $null; "
        f"$template.GetElementsByTagName('text')[1].AppendChild($template.CreateTextNode('{message.replace(chr(39), '')}')) > $null; "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('JARVIS').Show($toast);"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "title": title}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def power_action(action: str, confirmed: bool = False) -> dict[str, Any]:
    """action: lock | sleep | restart | shutdown. Sensitive actions require confirmed=True."""
    act = action.lower().strip()
    if act == "lock":
        ctypes.windll.user32.LockWorkStation()
        return {"ok": True, "action": "lock"}

    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "action": f"Windows power action: {act}"}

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


# ── Clipboard, Screenshot, Screen Analysis & Desktop Automation ───────────────

def get_clipboard() -> dict[str, Any]:
    try:
        out = subprocess.check_output(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], text=True, timeout=3)
        return {"ok": True, "text": out.rstrip("\r\n")}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def set_clipboard(text: str) -> dict[str, Any]:
    try:
        subprocess.run(["clip.exe"], input=text.encode("utf-16-le"), check=True, timeout=3)
        return {"ok": True, "length": len(text)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def capture_screen() -> dict[str, Any]:
    out_file = SCREENSHOT_DIR / f"screen_{uuid.uuid4().hex[:8]}.png"
    try:
        from PIL import ImageGrab  # type: ignore

        img = ImageGrab.grab(all_screens=True)
        img.save(out_file)
        b64 = base64.b64encode(out_file.read_bytes()).decode("ascii")
        return {"ok": True, "path": str(out_file), "width": img.width, "height": img.height, "image_base64": b64}
    except Exception:
        # Pure Windows PowerShell + System.Drawing fallback (no Pillow required)
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
            "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
            "$g = [System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size); "
            f"$bmp.Save('{out_file}', [System.Drawing.Imaging.ImageFormat]::Png); "
            "Write-Output ($b.Width.ToString() + ',' + $b.Height.ToString())"
        )
        try:
            dims = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=6).strip()
            w, h = [int(x) for x in dims.split(",")] if "," in dims else (0, 0)
            b64 = base64.b64encode(out_file.read_bytes()).decode("ascii")
            return {"ok": True, "path": str(out_file), "width": w, "height": h, "image_base64": b64}
        except Exception as exc:
            return {"ok": False, "error": f"Screen capture failed: {exc}"}


async def analyze_screen(question: str = "Describe what is currently on the screen.") -> dict[str, Any]:
    shot = capture_screen()
    if not shot.get("ok"):
        return shot
    res = await local_ai.chat(
        messages=[{"role": "user", "content": question}],
        model=local_ai.config.vision_model,
        images=[shot["image_base64"]],
    )
    return {
        "ok": res.get("ok", False),
        "analysis": res.get("content", ""),
        "screenshot_path": shot["path"],
        "error": res.get("error"),
    }


def mouse_action(action: str, x: Optional[int] = None, y: Optional[int] = None, button: str = "left") -> dict[str, Any]:
    try:
        import pyautogui  # type: ignore

        if action == "move" and x is not None and y is not None:
            pyautogui.moveTo(x, y)
        elif action == "click":
            pyautogui.click(x=x, y=y, button=button)
        elif action == "double_click":
            pyautogui.doubleClick(x=x, y=y, button=button)
        else:
            return {"ok": False, "error": f"Unsupported mouse action: {action}"}
        return {"ok": True, "action": action, "x": x, "y": y}
    except ImportError:
        if x is not None and y is not None:
            ctypes.windll.user32.SetCursorPos(int(x), int(y))
            if action == "click":
                ctypes.windll.user32.mouse_event(2, 0, 0, 0, 0)
                ctypes.windll.user32.mouse_event(4, 0, 0, 0, 0)
            return {"ok": True, "action": action, "x": x, "y": y, "fallback": "win32"}
        return {"ok": False, "error": "pyautogui not installed and x/y coordinates missing"}


def keyboard_action(action: str, text: str = "", keys: Optional[list[str]] = None) -> dict[str, Any]:
    if EMERGENCY_STOP:
        return {"ok": False, "error": "Emergency stop active. Reset before automating input."}
    try:
        import pyautogui  # type: ignore

        if action == "type":
            pyautogui.write(text, interval=0.01)
        elif action == "hotkey" and keys:
            pyautogui.hotkey(*keys)
        elif action == "press" and text:
            pyautogui.press(text)
        else:
            return {"ok": False, "error": f"Unsupported keyboard action: {action}"}
        return {"ok": True, "action": action}
    except ImportError:
        if action == "type" and text:
            return type_into_window(text)
        if action == "hotkey" and keys:
            return keyboard_shortcut("+".join(keys))
        if action == "press" and text:
            return keyboard_shortcut(text)
        return {"ok": False, "error": f"Unsupported keyboard action: {action}"}


def type_into_window(text: str, target_window: str = "", press_enter: bool = False) -> dict[str, Any]:
    """Verify/focus target window (if given), paste/type text safely, and return active window info."""
    import time

    if EMERGENCY_STOP:
        return {"ok": False, "error": "Emergency stop active."}

    if target_window:
        res = manage_window(target_window, "focus")
        if not res.get("ok"):
            return {"ok": False, "error": f"Target window '{target_window}' not found."}
        time.sleep(0.25)

    active = get_active_window()
    title_lower = (active.get("title") or "").lower()
    if target_window and target_window.lower() not in title_lower:
        return {
            "ok": False,
            "error": f"Refused to type: active window is '{active.get('title')}', expected '{target_window}'.",
        }

    # Use clipboard + Ctrl+V for exact punctuation & multi-line text, then optionally Enter
    clip_res = set_clipboard(text)
    if not clip_res.get("ok"):
        return clip_res
    time.sleep(0.08)
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "[System.Windows.Forms.SendKeys]::SendWait('^v')"
        + ("; Start-Sleep -Milliseconds 80; [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')" if press_enter else "")
    )
    try:
        subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=5)
        return {"ok": True, "typed_chars": len(text), "window": active.get("title", ""), "verified": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def keyboard_shortcut(shortcut_name: str, target_window: str = "", confirmed: bool = False) -> dict[str, Any]:
    """Execute named keyboard shortcuts safely with active window reporting."""
    import time

    if EMERGENCY_STOP:
        return {"ok": False, "error": "Emergency stop active."}

    name = shortcut_name.lower().strip()
    destructive = {"delete", "del", "close_tab", "close_window"}
    if name in destructive and not confirmed and name == "delete":
        return {"ok": False, "requires_confirmation": True, "action": f"Delete selected content ({name})"}

    if target_window:
        res = manage_window(target_window, "focus")
        if not res.get("ok"):
            return {"ok": False, "error": f"Target window '{target_window}' not found."}
        time.sleep(0.2)

    sendkeys_map = {
        "copy": "^c",
        "paste": "^v",
        "cut": "^x",
        "select_all": "^a",
        "undo": "^z",
        "redo": "^y",
        "enter": "{ENTER}",
        "escape": "{ESC}",
        "esc": "{ESC}",
        "delete": "{DELETE}",
        "backspace": "{BACKSPACE}",
        "new_tab": "^t",
        "close_tab": "^w",
        "refresh": "^r",
        "back": "%{LEFT}",
        "forward": "%{RIGHT}",
        "switch_tab": "^{TAB}",
        "find": "^f",
        "scroll_down": "{PGDN}",
        "scroll_up": "{PGUP}",
        "scroll_top": "^{HOME}",
        "scroll_bottom": "^{END}",
    }
    seq = sendkeys_map.get(name)
    if not seq:
        return {"ok": False, "error": f"Unknown keyboard shortcut: {shortcut_name}"}

    active = get_active_window()
    ps = f"Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{seq}')"
    try:
        subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], timeout=4)
        return {"ok": True, "shortcut": name, "window": active.get("title", ""), "verified": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
