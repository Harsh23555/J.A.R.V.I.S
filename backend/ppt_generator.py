"""
ppt_generator.py — Spawns the Node.js pptxgenjs script to create .pptx files.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR       = Path(__file__).parent.parent / "scripts"
OUTPUT_DIR        = Path.home() / "Desktop" / "JARVIS_Presentations"
CREATE_PPT_SCRIPT = SCRIPTS_DIR / "create_ppt.js"


def create_ppt(topic: str, slides: int = 8, theme: str = "dark") -> dict:
    """
    Use local AI (Ollama/llama.cpp) to outline the slides, then call the Node renderer.
    Falls back to a structured offline template if local AI is not running.
    Returns { filepath, download_url } on success or { error } on failure.
    """
    import asyncio
    from local_ai import local_ai

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    outline_prompt = (
        f"Create a {slides}-slide PowerPoint outline about: {topic}.\n"
        "Respond ONLY with a JSON array. Each element: "
        '{"title":"...", "bullets":["...","...","..."], "speaker_notes":"..."}. '
        "No markdown, no extra text."
    )
    slide_data = None
    try:
        coro = local_ai.chat([
            {"role": "system", "content": "Output ONLY a valid JSON array of slide objects."},
            {"role": "user", "content": outline_prompt},
        ], temperature=0.3)
        try:
            loop = asyncio.get_running_loop()
            # If called inside an active event loop, run in a thread
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                res = pool.submit(asyncio.run, coro).result(timeout=60)
        except RuntimeError:
            res = asyncio.run(coro)

        if res.get("ok") and res.get("content"):
            outline_json = res["content"].strip()
            for prefix in ("```json", "```"):
                if outline_json.startswith(prefix):
                    outline_json = outline_json[len(prefix):]
            if outline_json.endswith("```"):
                outline_json = outline_json[:-3]
            slide_data = json.loads(outline_json.strip())
    except Exception:
        slide_data = None

    if not isinstance(slide_data, list) or not slide_data:
        slide_data = [
            {
                "title": f"{topic} — Overview ({i + 1}/{slides})",
                "bullets": [
                    f"Key point {i + 1}.1 for {topic}",
                    f"Key point {i + 1}.2 for {topic}",
                    f"Actionable takeaway {i + 1}.3",
                ],
                "speaker_notes": f"Discuss section {i + 1} of {topic}.",
            }
            for i in range(max(1, slides))
        ]

    safe_topic = "".join(c if c.isalnum() or c in " _-" else "" for c in topic)[:40].strip()
    filename   = f"{safe_topic.replace(' ', '_')}_{theme}.pptx"
    filepath   = OUTPUT_DIR / filename

    payload = {
        "topic":    topic,
        "theme":    theme,
        "slides":   slide_data,
        "output":   str(filepath),
    }
    payload_file = OUTPUT_DIR / "ppt_payload.json"
    payload_file.write_text(json.dumps(payload))

    try:
        result = subprocess.run(
            ["node", str(CREATE_PPT_SCRIPT), str(payload_file)],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            return {"error": result.stderr}
        # Auto-open on macOS
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(filepath)])
        return {
            "success":  True,
            "filepath": str(filepath),
            "filename": filename,
        }
    except FileNotFoundError:
        return {"error": "Node.js not found. Install Node.js to use PPT creation."}
    except subprocess.TimeoutExpired:
        return {"error": "PPT generation timed out."}
