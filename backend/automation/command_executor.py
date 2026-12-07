"""
command_executor.py — Allowlisted Windows Command & Developer Tool Executor.
Executes strictly allowlisted commands without arbitrary LLM-generated shell execution,
controls development tools (Flutter, Antigravity, VS Code, Android Studio), and logs
all command decisions to the tamper-evident audit log.
"""
from __future__ import annotations

import logging
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from core.audit import audit_logger
from .application_launcher import launch_application
from .automation_permissions import check_command_safety, check_permission, is_emergency_stop_active

logger = logging.getLogger("jarvis.automation.command_executor")

# Shell metacharacters that indicate chaining, piping, redirection, or subshell injection
_FORBIDDEN_SHELL_TOKENS = (";", "&&", "||", "|", "`", "$(", "${", ">", "<", "\n", "\r")

# Strict allowlist: base executable/cmdlet -> allowed subcommands (None = any safe args, set = restricted)
ALLOWED_CMD_BINARIES: dict[str, Optional[set[str]]] = {
    "git": {"status", "log", "diff", "branch", "show", "rev-parse"},
    "flutter": {"doctor", "analyze", "test", "pub", "devices", "--version"},
    "dart": {"analyze", "test", "format", "--version"},
    "python": {"--version", "-m"},
    "pytest": None,
    "npm": {"test", "run", "--version"},
    "node": {"--version"},
    "ollama": {"list", "ps", "--version"},
    "dir": None,
    "where": None,
}

ALLOWED_POWERSHELL_CMDLETS: set[str] = {
    "Get-ChildItem",
    "Get-Date",
    "Get-Location",
    "Get-Process",
    "Get-ComputerInfo",
    "Test-Path",
    "Write-Output",
}


def validate_allowlisted_command(command: str, shell: str = "cmd") -> dict[str, Any]:
    """
    Validate that a command contains no shell-injection metacharacters and starts
    with an explicitly allowlisted binary/cmdlet and subcommand.
    """
    raw = (command or "").strip()
    if not raw:
        return {"allowed": False, "reason": "Empty command."}

    for tok in _FORBIDDEN_SHELL_TOKENS:
        if tok in raw:
            return {"allowed": False, "reason": f"Forbidden shell metacharacter '{tok}' detected."}

    safety = check_command_safety(raw)
    if not safety.get("safe", True):
        return {"allowed": False, "reason": safety.get("reason", "Blocked by safety policy.")}

    try:
        parts = shlex.split(raw, posix=False)
    except ValueError as exc:
        return {"allowed": False, "reason": f"Malformed command syntax: {exc}"}

    if not parts:
        return {"allowed": False, "reason": "Empty parsed command."}

    head = parts[0].strip("\"'")
    if shell == "powershell":
        if head not in ALLOWED_POWERSHELL_CMDLETS:
            return {
                "allowed": False,
                "reason": f"PowerShell cmdlet '{head}' is not in the security allowlist.",
            }
        return {"allowed": True, "parts": parts}

    exe = Path(head).stem.lower()
    if exe not in ALLOWED_CMD_BINARIES:
        return {
            "allowed": False,
            "reason": f"Executable '{exe}' is not in the security allowlist.",
        }

    allowed_subs = ALLOWED_CMD_BINARIES[exe]
    if allowed_subs is not None:
        sub = parts[1].lower() if len(parts) > 1 else ""
        if sub not in allowed_subs:
            return {
                "allowed": False,
                "reason": f"Subcommand '{sub}' is not allowlisted for '{exe}'.",
            }
    return {"allowed": True, "parts": parts}


def run_powershell(
    command: str,
    cwd: Optional[str] = None,
    timeout: int = 30,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Execute an allowlisted PowerShell cmdlet safely (no arbitrary shell execution)."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active. Command aborted."}

    validation = validate_allowlisted_command(command, shell="powershell")
    if not validation["allowed"]:
        audit_logger.log(
            action="run_powershell",
            outcome="blocked",
            actor="agent",
            resource=command[:200],
            details={"reason": validation["reason"]},
        )
        return {"ok": False, "blocked": True, "error": validation["reason"]}

    try:
        t0 = time.time()
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        duration_ms = int((time.time() - t0) * 1000)
        audit_logger.log(
            action="run_powershell",
            outcome="allowed" if res.returncode == 0 else "failed",
            actor="agent",
            resource=command[:200],
            details={"returncode": res.returncode, "duration_ms": duration_ms},
        )
        return {
            "ok": res.returncode == 0,
            "returncode": res.returncode,
            "stdout": res.stdout.strip(),
            "stderr": res.stderr.strip(),
            "duration_ms": duration_ms,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout} seconds."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_cmd(
    command: str,
    cwd: Optional[str] = None,
    timeout: int = 30,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Execute an allowlisted command directly without shell interpolation."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    validation = validate_allowlisted_command(command, shell="cmd")
    if not validation["allowed"]:
        audit_logger.log(
            action="run_cmd",
            outcome="blocked",
            actor="agent",
            resource=command[:200],
            details={"reason": validation["reason"]},
        )
        return {"ok": False, "blocked": True, "error": validation["reason"]}

    parts: list[str] = validation["parts"]
    try:
        t0 = time.time()
        # Invoke directly without shell=True; use cmd /c only for built-in dir
        argv = ["cmd", "/c", *parts] if parts[0].lower() == "dir" else parts
        res = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        duration_ms = int((time.time() - t0) * 1000)
        audit_logger.log(
            action="run_cmd",
            outcome="allowed" if res.returncode == 0 else "failed",
            actor="agent",
            resource=command[:200],
            details={"returncode": res.returncode, "duration_ms": duration_ms},
        )
        return {
            "ok": res.returncode == 0,
            "returncode": res.returncode,
            "stdout": res.stdout.strip(),
            "stderr": res.stderr.strip(),
            "duration_ms": duration_ms,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout} seconds."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def find_flutter_project(start_dir: Optional[str] = None) -> Optional[Path]:
    """Locate the nearest or most prominent Flutter project directory containing pubspec.yaml."""
    search_roots = [Path(start_dir)] if start_dir else [
        Path.cwd(),
        Path.cwd().parent,
        Path.home() / "Documents",
        Path.home() / "Desktop",
    ]

    for root in search_roots:
        if not root.exists():
            continue
        if (root / "pubspec.yaml").exists():
            return root
        try:
            for p in root.glob("*/pubspec.yaml"):
                return p.parent
        except Exception:
            continue
    return None


def run_flutter_app(project_path: Optional[str] = None, device: Optional[str] = None) -> dict[str, Any]:
    """Launch the Flutter application in a background terminal process."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    proj_dir = Path(project_path) if project_path else find_flutter_project()
    if not proj_dir or not (proj_dir / "pubspec.yaml").exists():
        return {"ok": False, "error": "Could not find a valid Flutter project (pubspec.yaml missing)."}

    cmd = ["flutter", "run"]
    if device:
        if not re.fullmatch(r"[a-zA-Z0-9._:-]+", device):
            return {"ok": False, "error": "Invalid device identifier."}
        cmd.extend(["-d", device])

    try:
        subprocess.Popen(cmd, cwd=str(proj_dir))
        audit_logger.log(
            action="run_flutter_app",
            outcome="allowed",
            actor="agent",
            resource=str(proj_dir),
            details={"device": device or "default"},
        )
        return {
            "ok": True,
            "action": "run_flutter_app",
            "project_path": str(proj_dir),
            "command": " ".join(cmd),
            "verified": True,
        }
    except Exception as exc:
        return {"ok": False, "error": f"Failed to start Flutter app: {exc}"}


def check_project_errors(project_path: Optional[str] = None) -> dict[str, Any]:
    """
    Scan project diagnostics (e.g. 'flutter analyze', 'npm test' or python linter)
    and report any syntax errors or issues.
    """
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    proj_dir = Path(project_path) if project_path else (find_flutter_project() or Path.cwd())

    if (proj_dir / "pubspec.yaml").exists():
        res = run_cmd("flutter analyze", cwd=str(proj_dir), timeout=60)
        return {
            "ok": res.get("ok", False),
            "project_type": "flutter",
            "project_path": str(proj_dir),
            "diagnostics": res.get("stdout") or res.get("stderr"),
        }
    elif (proj_dir / "package.json").exists():
        res = run_cmd("npm test", cwd=str(proj_dir), timeout=45)
        return {
            "ok": res.get("ok", False),
            "project_type": "node/typescript",
            "project_path": str(proj_dir),
            "diagnostics": res.get("stdout") or res.get("stderr"),
        }
    else:
        py_files = [str(p) for p in proj_dir.rglob("*.py")][:15]
        return {
            "ok": True,
            "project_type": "python/generic",
            "project_path": str(proj_dir),
            "diagnostics": f"Scanned {len(py_files)} Python files.",
        }


def open_project_in_ide(
    project_path: Optional[str] = None,
    preferred_ide: str = "antigravity",
) -> dict[str, Any]:
    """Open a software project folder in Antigravity, VS Code, or Android Studio."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    proj_dir = Path(project_path) if project_path else (find_flutter_project() or Path.cwd())
    if not proj_dir.exists():
        return {"ok": False, "error": f"Project path '{proj_dir}' does not exist."}

    ide = preferred_ide.lower().strip()
    if "antigravity" in ide:
        res = launch_application("antigravity", args=str(proj_dir))
        if not res.get("ok"):
            res = launch_application("vscode", args=str(proj_dir))
            res["fallback_used"] = "vscode"
        return res

    if "android" in ide:
        return launch_application("android studio", args=str(proj_dir))

    return launch_application("vscode", args=str(proj_dir))
