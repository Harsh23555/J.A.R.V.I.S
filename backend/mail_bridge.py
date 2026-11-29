"""
mail_bridge.py — Read unread macOS Mail messages via AppleScript.
"""
import subprocess
import sys
from typing import List, Dict


def get_unread_mail(limit: int = 5) -> List[Dict]:
    if sys.platform != "darwin":
        return []
    script = f'''
    set output to ""
    tell application "Mail"
        set msgs to (messages of inbox whose read status is false)
        set n to count of msgs
        if n > {limit} then set n to {limit}
        repeat with i from 1 to n
            set m to item i of msgs
            set output to output & subject of m & "|" & sender of m & "\\n"
        end repeat
    end tell
    return output
    '''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10,
        )
        mails = []
        for line in result.stdout.strip().split("\n"):
            if "|" in line:
                parts = line.split("|", 1)
                mails.append({"subject": parts[0], "from": parts[1] if len(parts) > 1 else ""})
        return mails
    except Exception:
        return []
