"""
system_actions.py — Execute safe shell commands and return output.
"""
import asyncio
import subprocess
from typing import Dict


BLOCKLIST = ["rm -rf", "mkfs", "dd if", "format", ":(){", "fork", "shutdown", "reboot"]


def _is_safe(command: str) -> bool:
    lower = command.lower()
    return not any(bad in lower for bad in BLOCKLIST)


async def run_command(command: str, timeout: int = 15) -> Dict:
    if not _is_safe(command):
        return {"error": "Command blocked for safety reasons."}
    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return {
            "success":    True,
            "output":     stdout.decode(errors="replace").strip(),
            "returncode": proc.returncode,
        }
    except asyncio.TimeoutError:
        return {"error": "Command timed out"}
    except Exception as exc:
        return {"error": str(exc)}
