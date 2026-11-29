"""
notes_bridge.py — Create/read macOS Notes via AppleScript.
"""
import subprocess
import sys
from typing import Dict


def create_note(title: str, body: str) -> Dict:
    if sys.platform != "darwin":
        return {"error": "Notes only available on macOS"}
    script = f'''
    tell application "Notes"
        make new note at folder "Notes" with properties {{name:"{title}", body:"{body}"}}
    end tell
    return "ok"
    '''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10,
        )
        return {"success": True, "title": title}
    except Exception as exc:
        return {"error": str(exc)}
