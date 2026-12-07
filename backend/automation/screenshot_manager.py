"""
screenshot_manager.py — Screen Capture, Window Snapshots & Vision Analysis.
Captures desktop screens, specific active windows, generates base64 previews,
and integrates with local Vision AI to analyze on-screen content.
"""
from __future__ import annotations

import base64
import logging
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from local_ai import local_ai

logger = logging.getLogger("jarvis.automation.screenshot")

SCREENSHOT_DIR = Path(tempfile.gettempdir()) / "jarvis_screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

_RECENT_SHOTS: list[dict[str, Any]] = []


def capture_screen(
    region: Optional[dict[str, int]] = None,
    save_history: bool = True,
) -> dict[str, Any]:
    """
    Capture full desktop screen or a specific bounding rectangle {x, y, width, height}.
    Returns file path, dimensions, and base64 encoded PNG for instant UI/API consumption.
    """
    filename = f"screen_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
    out_file = SCREENSHOT_DIR / filename
    width, height = 0, 0

    try:
        from PIL import ImageGrab  # type: ignore

        if region:
            bbox = (
                region["x"],
                region["y"],
                region["x"] + region["width"],
                region["y"] + region["height"],
            )
            img = ImageGrab.grab(bbox=bbox)
        else:
            img = ImageGrab.grab(all_screens=True)

        img.save(out_file, format="PNG")
        width, height = img.width, img.height
    except Exception as exc:
        logger.debug("Pillow ImageGrab fallback to PowerShell Drawing: %s", exc)
        # PowerShell System.Drawing fallback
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
            dims = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], text=True, timeout=8).strip()
            if "," in dims:
                width, height = [int(x) for x in dims.split(",")]
        except Exception as e:
            return {"ok": False, "error": f"Screen capture failed: {e}"}

    try:
        b64 = base64.b64encode(out_file.read_bytes()).decode("ascii")
    except Exception as exc:
        return {"ok": False, "error": f"Could not encode screenshot: {exc}"}

    entry = {
        "ok": True,
        "path": str(out_file),
        "filename": filename,
        "width": width,
        "height": height,
        "timestamp": time.time(),
        "image_base64": b64,
    }

    if save_history:
        global _RECENT_SHOTS
        _RECENT_SHOTS.insert(0, entry)
        if len(_RECENT_SHOTS) > 20:
            _RECENT_SHOTS = _RECENT_SHOTS[:20]

    return entry


def capture_active_window() -> dict[str, Any]:
    """Capture only the rectangle containing the currently focused window."""
    from .window_manager import get_active_window

    active = get_active_window()
    if not active.get("ok") or not active.get("rect"):
        return capture_screen()

    rect = active["rect"]
    region = {
        "x": max(0, rect["left"]),
        "y": max(0, rect["top"]),
        "width": max(50, rect["width"]),
        "height": max(50, rect["height"]),
    }
    shot = capture_screen(region=region)
    shot["window_title"] = active.get("title", "")
    return shot


async def analyze_screen(
    question: str = "Explain what is displayed on my screen in detail.",
) -> dict[str, Any]:
    """
    Capture desktop screen and use the local vision model to describe and analyze
    active UI, windows, open code/documents, errors, or forms.
    """
    shot = capture_screen()
    if not shot.get("ok"):
        return shot

    system_instruction = (
        "You are JARVIS Vision Assistant. Inspect the provided Windows desktop screenshot. "
        "Describe what application is open, visible contents, windows, controls, text, or any "
        "observable errors concisely and accurately."
    )

    res = await local_ai.chat(
        messages=[
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": question},
        ],
        model=local_ai.config.vision_model,
        images=[shot["image_base64"]],
    )

    return {
        "ok": res.get("ok", False),
        "analysis": res.get("content", ""),
        "screenshot_path": shot["path"],
        "error": res.get("error"),
    }


def get_latest_screenshot() -> Optional[dict[str, Any]]:
    """Return the most recent captured screenshot or None."""
    return _RECENT_SHOTS[0] if _RECENT_SHOTS else None
