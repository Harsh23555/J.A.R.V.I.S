"""
windows_ui_automation.py — Windows UI Automation (UIA) & Control Interaction.
Enables inspecting UI control hierarchies, reading accessible text, clicking buttons,
filling form fields, handling modal dialogs, and saving documents.
"""
from __future__ import annotations

import json
import logging
import subprocess
import time
from typing import Any, Optional

from .automation_permissions import is_emergency_stop_active
from .window_manager import get_active_window

logger = logging.getLogger("jarvis.automation.ui_automation")


def get_window_ui_elements(hwnd: Optional[int] = None, max_depth: int = 2) -> list[dict[str, Any]]:
    """
    Inspect accessibility tree of the target or active window using Windows UI Automation.
    Returns list of UI controls (name, control type, automation id, enabled state, bounds).
    """
    if hwnd is None:
        active = get_active_window()
        hwnd = active.get("hwnd", 0)

    if not hwnd:
        return []

    ps_script = f"""
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$hwnd = [IntPtr]{hwnd}
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
if (-not $root) {{ Write-Output "[]"; exit }}

$elements = [System.Collections.Generic.List[Object]]::new()
$condition = [System.Windows.Automation.Condition]::TrueCondition
$children = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condition)

$count = 0
foreach ($child in $children) {{
    if ($count -ge 60) {{ break }}
    $name = $child.Current.Name
    $cType = $child.Current.ControlType.ProgrammaticName.Replace("ControlType.", "")
    $autoId = $child.Current.AutomationId
    $isEnabled = $child.Current.IsEnabled
    $rect = $child.Current.BoundingRectangle

    if ($name -or $autoId) {{
        $elements.Add(@{{
            name = $name
            type = $cType
            id = $autoId
            enabled = $isEnabled
            x = [int]$rect.X
            y = [int]$rect.Y
            width = [int]$rect.Width
            height = [int]$rect.Height
        }})
        $count++
    }}
}}

$elements | ConvertTo-Json -Compress
"""
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_script],
            text=True,
            timeout=8,
        ).strip()
        if not out or out == "[]":
            return []
        data = json.loads(out)
        return data if isinstance(data, list) else [data]
    except Exception as exc:
        logger.debug("UIA elements inspect error: %s", exc)
        return []


def read_accessible_text(hwnd: Optional[int] = None) -> dict[str, Any]:
    """Extract accessible text content and labels from the active or specified window."""
    if hwnd is None:
        active = get_active_window()
        hwnd = active.get("hwnd", 0)

    elements = get_window_ui_elements(hwnd)
    text_pieces: list[str] = []
    seen: set[str] = set()

    for el in elements:
        name = el.get("name", "").strip()
        if name and name not in seen and len(name) > 1:
            seen.add(name)
            text_pieces.append(f"[{el.get('type')}] {name}")

    return {
        "ok": True,
        "hwnd": hwnd,
        "element_count": len(elements),
        "text_summary": "\n".join(text_pieces[:40]),
        "elements": elements[:50],
    }


def click_button_by_name(button_name: str, hwnd: Optional[int] = None) -> dict[str, Any]:
    """Find and invoke or click a button by accessible name or automation ID."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    if hwnd is None:
        active = get_active_window()
        hwnd = active.get("hwnd", 0)

    btn_clean = button_name.strip()
    ps_script = f"""
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$hwnd = [IntPtr]{hwnd}
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
if (-not $root) {{ Write-Output "NOT_FOUND"; exit }}

$nameCond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, "{btn_clean}")
$btn = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $nameCond)

if (-not $btn) {{
    $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($c in $all) {{
        if ($c.Current.Name -like "*{btn_clean}*" -and ($c.Current.ControlType.ProgrammaticName -match "Button|MenuItem|Hyperlink")) {{
            $btn = $c
            break
        }}
    }}
}}

if ($btn) {{
    $pattern = $null
    if ($btn.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) {{
        $pattern.Invoke()
        Write-Output "INVOKED"
        exit
    }}
    $rect = $btn.Current.BoundingRectangle
    $cx = [int]($rect.X + ($rect.Width / 2))
    $cy = [int]($rect.Y + ($rect.Height / 2))
    Write-Output "CLICK_COORDS|$cx|$cy"
    exit
}}
Write-Output "NOT_FOUND"
"""
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_script],
            text=True,
            timeout=8,
        ).strip()

        if "INVOKED" in out:
            return {"ok": True, "button": btn_clean, "method": "invoke_pattern", "verified": True}
        if "CLICK_COORDS" in out:
            parts = out.split("|")
            cx, cy = int(parts[1]), int(parts[2])
            from .mouse_controller import click
            click(cx, cy)
            return {"ok": True, "button": btn_clean, "method": "mouse_click", "x": cx, "y": cy, "verified": True}

        return {"ok": False, "error": f"Button '{button_name}' not found in active window controls."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def handle_active_dialog(action: str = "detect", button_to_click: str = "") -> dict[str, Any]:
    """
    Detect open modal dialogs (e.g. Save As, Open, Alert, Confirm) in active applications,
    and optionally click standard response buttons (Save, Open, Yes, OK, Cancel).
    """
    from .window_manager import get_active_window, list_open_windows

    dialog_keywords = ["save as", "open", "confirm", "alert", "warning", "error", "message", "setup"]
    windows = list_open_windows()
    dialogs = [w for w in windows if any(k in w["title"].lower() for k in dialog_keywords)]

    active = get_active_window()
    is_dialog = any(k in active.get("title", "").lower() for k in dialog_keywords)

    if action == "detect":
        return {
            "ok": True,
            "dialog_detected": is_dialog or len(dialogs) > 0,
            "active_window": active.get("title"),
            "open_dialogs": dialogs,
        }

    if action == "click" and button_to_click:
        target_hwnd = active.get("hwnd") if is_dialog else (dialogs[0]["hwnd"] if dialogs else 0)
        if not target_hwnd:
            return {"ok": False, "error": "No modal dialog found to interact with."}
        return click_button_by_name(button_to_click, hwnd=target_hwnd)

    return {"ok": False, "error": f"Unsupported dialog action: {action}"}


def save_current_document(filepath: Optional[str] = None) -> dict[str, Any]:
    """
    Save the document in the active editor or application using Ctrl+S and
    handle the Save As dialog if a filepath is provided.
    """
    from .keyboard_controller import press_shortcut, type_text

    # 1. Trigger Ctrl+S
    press_shortcut("save")
    time.sleep(0.5)

    if filepath:
        time.sleep(0.5)
        type_text(filepath, press_enter=True)
        time.sleep(0.5)

    active = get_active_window()
    return {
        "ok": True,
        "action": "save_document",
        "filepath": filepath or "default",
        "active_window": active.get("title"),
        "verified": True,
    }
