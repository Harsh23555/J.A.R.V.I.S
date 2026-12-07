"""
coding_assistant.py — Complete Offline AI Coding Assistant for JARVIS.
Supports 18 languages, code gen/completion/explanation/debugging/refactoring/
optimization/review/testing/docs/README, dependency & repo analysis, code search,
Git integration, terminal execution, and compiler/runner invocation.
"""
from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

from local_ai import local_ai

SUPPORTED_LANGUAGES = [
    "Python", "Java", "C", "C++", "C#", "JavaScript", "TypeScript",
    "HTML", "CSS", "PHP", "Go", "Rust", "Kotlin", "Swift",
    "Dart", "Flutter", "SQL", "Bash", "PowerShell",
]

CODING_TASKS = {
    "generate": "Write clean, production-ready code for the requested specification.",
    "complete": "Complete the provided partial code seamlessly, preserving style and types.",
    "explain": "Explain what the code does, its complexity, and key edge cases.",
    "debug": "Identify the root cause of the bug or error and provide a minimal, exact fix.",
    "error_analysis": "Analyze the stack trace or compiler error and explain how to resolve it.",
    "refactor": "Refactor the code for clarity, modularity, and maintainability without changing behavior.",
    "optimize": "Optimize time/space complexity and resource usage while preserving correctness.",
    "review": "Perform a senior code review: list bugs, security issues, and concrete improvements.",
    "unit_test": "Generate comprehensive unit tests for the code.",
    "integration_test": "Generate integration tests covering module interactions and error paths.",
    "docs": "Add clear docstrings and inline documentation for all public symbols.",
    "readme": "Generate a professional README.md with setup, architecture, and usage examples.",
}


async def run_coding_task(
    task: str,
    language: str,
    code_or_prompt: str,
    error_output: str = "",
) -> dict[str, Any]:
    instruction = CODING_TASKS.get(task, CODING_TASKS["generate"])
    user_msg = f"Language: {language}\nTask: {task}\n\n{code_or_prompt}"
    if error_output:
        user_msg += f"\n\nError / Stack Trace:\n{error_output}"

    res = await local_ai.chat(
        messages=[
            {
                "role": "system",
                "content": (
                    f"You are JARVIS AI Coding Assistant ({language}). {instruction} "
                    "Use markdown code blocks where appropriate."
                ),
            },
            {"role": "user", "content": user_msg},
        ],
        model=local_ai.config.coding_model,
        temperature=0.2,
    )
    output = res.get("content", "")
    if res.get("runtime") == "embedded":
        output = _embedded_coding_fallback(task, language, code_or_prompt, error_output)
    return {
        "ok": res.get("ok", False),
        "task": task,
        "language": language,
        "output": output,
        "model": res.get("model"),
        "error": res.get("error"),
    }


def _embedded_coding_fallback(task: str, language: str, code_or_prompt: str, error_output: str) -> str:
    """Offline static analyzer & code template generator when no external LLM server is running."""
    lines = [ln for ln in code_or_prompt.splitlines() if ln.strip()]
    if task == "explain":
        funcs = [ln.strip() for ln in lines if re.match(r"^(def |class |function |public |func |fn )", ln.strip())]
        return (
            f"### {language} Code Analysis (Built-in Offline Engine)\n"
            f"- Non-empty lines: {len(lines)}\n"
            f"- Detected definitions: {', '.join(funcs[:8]) or 'top-level script'}\n"
            f"- Tip: Start Ollama (`qwen2.5-coder:7b`) in Local AI Models for deep semantic explanations."
        )
    if task == "review":
        issues = []
        if "eval(" in code_or_prompt or "exec(" in code_or_prompt:
            issues.append("Avoid `eval`/`exec` due to code injection risk.")
        if "TODO" in code_or_prompt or "FIXME" in code_or_prompt:
            issues.append("Unresolved TODO/FIXME comments present.")
        if len(lines) > 120:
            issues.append("Large block (>120 lines); consider splitting into smaller functions.")
        return "### Code Review\n" + ("\n".join(f"- {i}" for i in issues) if issues else "- No obvious static issues detected.")
    if task == "readme":
        return f"# Project ({language})\n\n## Overview\n{code_or_prompt[:300]}\n\n## Setup & Run\nRun using your local `{language}` toolchain."
    if task in ("debug", "error_analysis") and error_output:
        return f"### Error Analysis ({language})\n- Error: `{error_output.splitlines()[-1][:200]}`\n- Check symbol definitions, imports, types, and line numbers referenced above."
    if task == "unit_test":
        if language.lower() == "python":
            return "```python\nimport unittest\n\nclass TestModule(unittest.TestCase):\n    def test_basic(self):\n        self.assertTrue(True)\n\nif __name__ == '__main__':\n    unittest.main()\n```"
    return f"### {language} ({task})\nPrompt received ({len(code_or_prompt)} chars). Use Local AI Models -> Pull `qwen2.5-coder:7b` for full generative synthesis."


def search_code(root: str, pattern: str, limit: int = 80) -> dict[str, Any]:
    base = Path(root).expanduser()
    if not base.exists():
        return {"ok": False, "error": "Root directory not found"}
    regex = re.compile(pattern, re.IGNORECASE)
    matches: list[dict[str, Any]] = []
    code_exts = {
        ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".h", ".cs",
        ".go", ".rs", ".php", ".kt", ".swift", ".dart", ".sql", ".sh", ".ps1",
        ".html", ".css", ".json", ".toml", ".yaml", ".yml",
    }
    for dirpath, _, filenames in os.walk(base):
        if any(skip in dirpath for skip in ("node_modules", ".git", "__pycache__", "\\venv", "dist", "build")):
            continue
        for fname in filenames:
            p = Path(dirpath) / fname
            if p.suffix.lower() not in code_exts:
                continue
            try:
                for idx, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if regex.search(line):
                        matches.append({"file": str(p), "line": idx, "text": line.strip()[:200]})
                        if len(matches) >= limit:
                            return {"ok": True, "matches": matches, "truncated": True}
            except OSError:
                continue
    return {"ok": True, "matches": matches, "truncated": False}


def analyze_repository(root: str) -> dict[str, Any]:
    base = Path(root).expanduser()
    if not base.is_dir():
        return {"ok": False, "error": "Directory not found"}

    lang_counts: dict[str, int] = {}
    total_files = 0
    dependencies: dict[str, Any] = {}

    for dirpath, _, filenames in os.walk(base):
        if any(skip in dirpath for skip in ("node_modules", ".git", "__pycache__", "\\venv", "dist")):
            continue
        for fname in filenames:
            total_files += 1
            ext = Path(fname).suffix.lower() or "no_ext"
            lang_counts[ext] = lang_counts.get(ext, 0) + 1

    req = base / "requirements.txt"
    if req.exists():
        dependencies["python"] = [
            ln.strip() for ln in req.read_text(encoding="utf-8", errors="ignore").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
    pkg = base / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            dependencies["node"] = {
                "dependencies": data.get("dependencies", {}),
                "devDependencies": data.get("devDependencies", {}),
            }
        except Exception:
            pass
    cargo = base / "Cargo.toml"
    if cargo.exists():
        dependencies["rust"] = "Cargo.toml present"
    gomod = base / "go.mod"
    if gomod.exists():
        dependencies["go"] = "go.mod present"

    top_exts = sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)[:15]
    frameworks: list[str] = []
    if (base / "pubspec.yaml").exists():
        frameworks.append("Flutter")
        dependencies["flutter"] = "pubspec.yaml present"
    if (base / "pom.xml").exists() or (base / "build.gradle").exists():
        frameworks.append("Java / Spring Boot")
    if "python" in dependencies:
        py_joined = " ".join(dependencies["python"]).lower()
        for fw in ("fastapi", "django", "flask", "pytorch", "torch", "pandas"):
            if fw in py_joined:
                frameworks.append(fw.title())
    if "node" in dependencies:
        node_deps = {**dependencies["node"].get("dependencies", {}), **dependencies["node"].get("devDependencies", {})}
        for fw in ("react", "next", "vite", "express", "vue", "typescript"):
            if fw in node_deps:
                frameworks.append(fw.title())

    git_status = ""
    if (base / ".git").exists():
        try:
            git_status = subprocess.check_output(
                ["git", "status", "--short", "--branch"],
                cwd=str(base),
                text=True,
                stderr=subprocess.STDOUT,
                timeout=5,
            ).strip()
        except Exception:
            git_status = ""

    security_warnings: list[dict[str, Any]] = []
    error_logs: list[str] = []
    scan_exts = {".py", ".js", ".ts", ".java", ".dart", ".php", ".go", ".rs", ".log"}
    checked_files = 0
    for dirpath, _, filenames in os.walk(base):
        if any(skip in dirpath for skip in ("node_modules", ".git", "__pycache__", "\\venv", "dist", "build")):
            continue
        for fname in filenames:
            p = Path(dirpath) / fname
            suf = p.suffix.lower()
            if suf not in scan_exts or checked_files >= 120:
                continue
            checked_files += 1
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if suf == ".log":
                err_lines = [ln.strip()[:180] for ln in txt.splitlines() if any(k in ln.lower() for k in ("error", "exception", "traceback", "failed"))][:5]
                if err_lines:
                    error_logs.append(f"{p.name}: " + " | ".join(err_lines))
                continue
            for idx, ln in enumerate(txt.splitlines()[:400], 1):
                if re.search(r"\b(eval|exec)\s*\(", ln):
                    security_warnings.append({"file": str(p.relative_to(base)), "line": idx, "issue": "Dynamic eval/exec call"})
                elif re.search(r"(api_key|secret_key|password)\s*=\s*['\"][^'\"]{8,}['\"]", ln, re.I) and "your_" not in ln.lower():
                    security_warnings.append({"file": str(p.relative_to(base)), "line": idx, "issue": "Possible hardcoded secret"})
                if len(security_warnings) >= 15:
                    break

    return {
        "ok": True,
        "name": base.name,
        "root": str(base),
        "total_files": total_files,
        "extensions": dict(top_exts),
        "frameworks": sorted(set(frameworks)),
        "dependencies": dependencies,
        "git_status": git_status,
        "security_warnings": security_warnings,
        "error_logs": error_logs[:10],
    }


def read_project_file(path: str, max_chars: int = 30000) -> dict[str, Any]:
    p = Path(path).expanduser()
    if not p.is_file():
        return {"ok": False, "error": f"File not found: {p}"}
    try:
        content = p.read_text(encoding="utf-8", errors="replace")
        return {"ok": True, "path": str(p), "content": content[:max_chars], "truncated": len(content) > max_chars}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def preview_and_apply_edit(path: str, new_content: str, confirmed: bool = False) -> dict[str, Any]:
    """Compute unified diff for a file edit; only write to disk when confirmed=True."""
    p = Path(path).expanduser()
    old_content = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
    diff_lines = list(
        difflib.unified_diff(
            old_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"a/{p.name}",
            tofile=f"b/{p.name}",
        )
    )
    diff_text = "".join(diff_lines)[:8000]
    if not confirmed:
        return {"ok": True, "applied": False, "requires_confirmation": True, "path": str(p), "diff": diff_text}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(new_content, encoding="utf-8")
    return {"ok": True, "applied": True, "path": str(p), "diff": diff_text}


async def generate_project_structure(project_name: str, language: str, description: str, output_dir: str = "") -> dict[str, Any]:
    base = Path(output_dir).expanduser() if output_dir else Path.home() / "Desktop" / "JARVIS_Projects"
    target = base / project_name
    target.mkdir(parents=True, exist_ok=True)

    res = await local_ai.chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "Output ONLY valid JSON: {'files': [{'path': 'relative/path.ext', 'content': '...'}]}. "
                    f"Scaffold a clean {language} project."
                ),
            },
            {"role": "user", "content": f"Project: {project_name}\nDescription: {description}"},
        ],
        model=local_ai.config.coding_model,
        json_mode=True,
        temperature=0.2,
    )
    created: list[str] = []
    if res.get("ok") and res.get("content"):
        try:
            data = json.loads(res["content"])
            for f in data.get("files", [])[:20]:
                rel = Path(f["path"])
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                fp = target / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(f.get("content", ""), encoding="utf-8")
                created.append(str(fp))
        except Exception:
            pass
    if not created:
        readme = target / "README.md"
        readme.write_text(f"# {project_name}\n\nLanguage: {language}\n\n{description}\n", encoding="utf-8")
        created.append(str(readme))
    return {"ok": True, "project_dir": str(target), "files": created}


def git_action(repo_path: str, action: str, message: str = "") -> dict[str, Any]:
    base = Path(repo_path).expanduser()
    if not base.exists():
        return {"ok": False, "error": "Repository path not found"}
    cmd_map = {
        "status": ["git", "status", "--short", "--branch"],
        "diff": ["git", "diff", "--stat"],
        "log": ["git", "log", "-n", "15", "--oneline"],
        "branches": ["git", "branch", "-a"],
    }
    if action in cmd_map:
        try:
            out = subprocess.check_output(cmd_map[action], cwd=str(base), text=True, stderr=subprocess.STDOUT, timeout=8)
            return {"ok": True, "action": action, "output": out}
        except subprocess.CalledProcessError as exc:
            return {"ok": False, "error": exc.output}
    if action == "commit" and message:
        try:
            subprocess.check_call(["git", "add", "-A"], cwd=str(base), timeout=8)
            out = subprocess.check_output(["git", "commit", "-m", message], cwd=str(base), text=True, stderr=subprocess.STDOUT, timeout=8)
            return {"ok": True, "action": "commit", "output": out}
        except subprocess.CalledProcessError as exc:
            return {"ok": False, "error": exc.output}
    return {"ok": False, "error": f"Unsupported git action: {action}"}


_DANGEROUS_CMD_PATTERNS = (
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\bdel\s+/[sqf]+\s+[a-z]:\\",
    r"\brmdir\s+/[sq]+\s+[a-z]:\\",
    r"\brm\s+-rf\s+/",
    r"\bshutdown\s+/[sr]",
    r"\breg\s+delete\b",
    r"\bbcdedit\b",
)


async def run_terminal_or_compiler(command: str, cwd: Optional[str] = None) -> dict[str, Any]:
    cmd_low = (command or "").lower().strip()
    if not cmd_low:
        return {"ok": False, "error": "Empty command."}
    for pat in _DANGEROUS_CMD_PATTERNS:
        if re.search(pat, cmd_low):
            return {"ok": False, "error": "Blocked: potentially destructive system command is not permitted."}
    work_dir = str(Path(cwd).expanduser()) if cwd else str(Path.home())
    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            cwd=work_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30.0)
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": stdout.decode("utf-8", errors="replace")[:8000],
            "stderr": stderr.decode("utf-8", errors="replace")[:4000],
        }
    except asyncio.TimeoutError:
        return {"ok": False, "error": "Command timed out after 30s"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def detect_compilers_and_runtimes() -> dict[str, bool]:
    tools = [
        "python", "node", "npm", "java", "javac", "gcc", "g++", "clang",
        "dotnet", "go", "rustc", "cargo", "php", "dart", "git", "ollama",
    ]
    return {t: shutil.which(t) is not None for t in tools}
