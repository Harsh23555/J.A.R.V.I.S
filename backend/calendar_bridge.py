"""
calendar_bridge.py — Read macOS Calendar via AppleScript.
Gracefully returns empty list on non-macOS systems.
"""
import subprocess
import sys
import json
from typing import List, Dict


def get_today_events() -> List[Dict]:
    if sys.platform != "darwin":
        return []
    script = '''
    set output to ""
    tell application "Calendar"
        set today to current date
        set startOfDay to today - (time of today)
        set endOfDay to startOfDay + 86399
        repeat with cal in calendars
            set evts to (every event of cal whose start date >= startOfDay and start date <= endOfDay)
            repeat with e in evts
                set output to output & summary of e & "|" & (start date of e as string) & "\\n"
            end repeat
        end repeat
    end tell
    return output
    '''
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10,
        )
        events = []
        for line in result.stdout.strip().split("\n"):
            if "|" in line:
                parts = line.split("|", 1)
                events.append({"title": parts[0], "time": parts[1] if len(parts) > 1 else ""})
        return events
    except Exception:
        return []
