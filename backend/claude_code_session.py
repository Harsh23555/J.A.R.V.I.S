"""
claude_code_session.py — Persistent subprocess for Claude Code project builds.
Streams build progress back via an asyncio Queue.
"""
import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import AsyncIterator, Optional

PROJECTS_DIR = Path.home() / "Desktop" / "JARVIS_Projects"

# Templates for project scaffolding
TEMPLATES = {
    "react": {
        "setup": "npx -y create-react-app@latest . --template typescript",
        "run":   "npm start",
    },
    "flask": {
        "setup": None,   # we generate the file
        "run":   "python app.py",
    },
    "landing": {
        "setup": None,
        "run":   None,
    },
    "next": {
        "setup": "npx -y create-next-app@latest . --ts --eslint --no-tailwind --src-dir --app --import-alias '@/*'",
        "run":   "npm run dev",
    },
    "vite": {
        "setup": "npx -y create-vite@latest . -- --template react-ts",
        "run":   "npm run dev",
    },
}

FLASK_TEMPLATE = '''\
from flask import Flask, jsonify

app = Flask(__name__)

@app.route("/")
def index():
    return jsonify({"status": "ok", "message": "Hello from JARVIS!"})

if __name__ == "__main__":
    app.run(debug=True, port=5050)
'''

LANDING_TEMPLATE = '''\
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{ font-family: system-ui; background: #0a0a1a; color: #e2e8f0; display: flex;
            flex-direction: column; align-items: center; justify-content: center; min-height: 100vh; }}
    h1   {{ font-size: 3rem; background: linear-gradient(135deg, #7c3aed, #06b6d4);
            -webkit-background-clip: text; -webkit-text-fill-color: transparent; }}
    p    {{ margin-top: 1rem; color: #94a3b8; font-size: 1.2rem; }}
  </style>
</head>
<body>
  <h1>{title}</h1>
  <p>Built by JARVIS ✨</p>
</body>
</html>
'''


async def build_project(project_type: str, description: str) -> AsyncIterator[str]:
    """
    Scaffold a project of the given type and yield log lines.
    project_type: react | flask | landing | next | vite
    """
    ptype = project_type.lower().split()[0]
    safe_desc = "".join(c if c.isalnum() or c in " _-" else "" for c in description)[:30].strip()
    project_name = f"{ptype}_{safe_desc.replace(' ', '_')}"
    project_dir  = PROJECTS_DIR / project_name
    project_dir.mkdir(parents=True, exist_ok=True)

    yield f"📁 Created project folder: {project_dir}"

    template = TEMPLATES.get(ptype, TEMPLATES["flask"])

    # ── Scaffolding ────────────────────────────────────────────────────────
    if ptype == "flask":
        (project_dir / "app.py").write_text(FLASK_TEMPLATE)
        (project_dir / "requirements.txt").write_text("flask\n")
        yield "🐍 Flask app.py created."

    elif ptype == "landing":
        title = description or "My Landing Page"
        (project_dir / "index.html").write_text(
            LANDING_TEMPLATE.format(title=title)
        )
        yield "🌐 index.html created."

    else:
        # Node-based scaffold (react / next / vite)
        setup_cmd = template["setup"]
        if setup_cmd:
            yield f"⚙️  Running: {setup_cmd}"
            proc = await asyncio.create_subprocess_shell(
                setup_cmd,
                cwd=str(project_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            async for line in proc.stdout:
                decoded = line.decode(errors="replace").rstrip()
                if decoded:
                    yield f"  {decoded}"
            await proc.wait()
            if proc.returncode != 0:
                yield f"❌ Scaffold failed (exit {proc.returncode})."
                return
            yield "✅ Scaffold complete."

    # ── Auto-run ───────────────────────────────────────────────────────────
    run_cmd = template.get("run")
    if run_cmd:
        yield f"🚀 Starting project: {run_cmd}"
        # Launch in a new terminal window on macOS; on Windows, new cmd
        if sys.platform == "darwin":
            subprocess.Popen(
                ["osascript", "-e",
                 f'tell app "Terminal" to do script "cd \\"{project_dir}\\" && {run_cmd}"']
            )
        else:
            subprocess.Popen(
                f'start cmd /k "cd /d "{project_dir}" && {run_cmd}"',
                shell=True,
            )
        yield f"🟢 Project running at {project_dir}"

    yield f"🎉 Done! Project location: {project_dir}"
