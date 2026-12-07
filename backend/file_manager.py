"""
file_manager.py — Local File & Folder Management for JARVIS.
Supports search, create, rename, move, copy, recoverable delete (with confirmation),
organization/categorization, duplicate detection, archive create/extract,
metadata analysis, preview, and local SQLite FTS5 document indexing.
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import shutil
import sqlite3
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

import tempfile
INDEX_DB = Path(__file__).parent / "jarvis_file_index.db"
TRASH_DIR = Path.home() / ".jarvis" / "trash"
try:
    TRASH_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    TRASH_DIR = Path(tempfile.gettempdir()) / "jarvis_trash"
    TRASH_DIR.mkdir(parents=True, exist_ok=True)

CATEGORIES: dict[str, set[str]] = {
    "documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt"},
    "spreadsheets": {".xls", ".xlsx", ".csv", ".tsv"},
    "presentations": {".ppt", ".pptx"},
    "code": {".py", ".js", ".ts", ".java", ".c", ".cpp", ".cs", ".go", ".rs", ".php", ".html", ".css", ".json", ".xml", ".sql", ".sh", ".ps1"},
    "images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"},
    "audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
    "archives": {".zip", ".tar", ".gz", ".7z", ".rar"},
}


def _init_index_db() -> None:
    with sqlite3.connect(str(INDEX_DB)) as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS doc_index (
                path        TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                category    TEXT NOT NULL,
                size_bytes  INTEGER NOT NULL,
                modified_at REAL NOT NULL,
                snippet     TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS doc_index_fts USING fts5(
                path, name, snippet,
                content='doc_index',
                content_rowid='rowid'
            );
            CREATE TABLE IF NOT EXISTS doc_embeddings (
                path       TEXT PRIMARY KEY,
                model      TEXT NOT NULL,
                vector     TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS doc_chunks (
                chunk_id    TEXT PRIMARY KEY,
                path        TEXT NOT NULL,
                name        TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                text        TEXT NOT NULL,
                vector      TEXT NOT NULL DEFAULT ''
            );
            """
        )


_init_index_db()


def categorize_extension(ext: str) -> str:
    e = ext.lower()
    for cat, exts in CATEGORIES.items():
        if e in exts:
            return cat
    return "other"


def search_files(root: str, query: str = "", category: str = "", limit: int = 100) -> list[dict[str, Any]]:
    base = Path(root).expanduser()
    if not base.exists():
        return []
    q = query.lower().strip()
    results: list[dict[str, Any]] = []
    for dirpath, _, filenames in os.walk(base):
        if any(skip in dirpath for skip in ("node_modules", ".git", "__pycache__", "\\venv")):
            continue
        for fname in filenames:
            if q and q not in fname.lower():
                continue
            p = Path(dirpath) / fname
            cat = categorize_extension(p.suffix)
            if category and cat != category:
                continue
            try:
                st = p.stat()
                results.append({
                    "name": fname,
                    "path": str(p),
                    "category": cat,
                    "size_bytes": st.st_size,
                    "modified_at": st.st_mtime,
                })
            except OSError:
                continue
            if len(results) >= limit:
                return results
    return results


def create_item(path: str, is_dir: bool = False, content: str = "", overwrite: bool = False, confirmed: bool = False) -> dict[str, Any]:
    p = Path(path).expanduser()
    if p.exists() and not is_dir and not overwrite:
        return {"ok": False, "error": "File already exists"}
    if p.exists() and overwrite and not confirmed:
        return {"ok": False, "requires_confirmation": True, "action": f"Overwrite existing file: {p}"}
    if is_dir:
        p.mkdir(parents=True, exist_ok=True)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(p), "is_dir": is_dir}


def rename_item(src: str, new_name: str) -> dict[str, Any]:
    p = Path(src).expanduser()
    if not p.exists():
        return {"ok": False, "error": "Source path not found"}
    target = p.with_name(new_name)
    p.rename(target)
    return {"ok": True, "path": str(target)}


def move_item(src: str, dst_dir: str, confirmed: bool = False) -> dict[str, Any]:
    s = Path(src).expanduser()
    d = Path(dst_dir).expanduser()
    if not s.exists():
        return {"ok": False, "error": "Source not found"}
    d.mkdir(parents=True, exist_ok=True)
    target = d / s.name
    if target.exists() and not confirmed:
        return {"ok": False, "requires_confirmation": True, "action": f"Overwrite {target}"}
    shutil.move(str(s), str(target))
    return {"ok": True, "path": str(target)}


def copy_item(src: str, dst_dir: str) -> dict[str, Any]:
    s = Path(src).expanduser()
    d = Path(dst_dir).expanduser()
    if not s.exists():
        return {"ok": False, "error": "Source not found"}
    d.mkdir(parents=True, exist_ok=True)
    target = d / s.name
    if s.is_dir():
        shutil.copytree(s, target, dirs_exist_ok=True)
    else:
        shutil.copy2(s, target)
    return {"ok": True, "path": str(target)}


def delete_item(path: str, permanent: bool = False, confirmed: bool = False) -> dict[str, Any]:
    """Recoverable delete (Recycle Bin / JARVIS trash) with mandatory confirmation."""
    p = Path(path).expanduser()
    if not p.exists():
        return {"ok": False, "error": "Path not found"}
    if not confirmed:
        return {
            "ok": False,
            "requires_confirmation": True,
            "action": f"{'Permanently delete' if permanent else 'Move to Recycle Bin / Trash'}: {p}",
        }
    if not permanent:
        try:
            from send2trash import send2trash  # type: ignore

            send2trash(str(p))
            return {"ok": True, "deleted": str(p), "recoverable": True, "method": "recycle_bin"}
        except Exception:
            trash_target = TRASH_DIR / f"{int(time.time())}_{p.name}"
            shutil.move(str(p), str(trash_target))
            return {"ok": True, "deleted": str(p), "recoverable": True, "trash_path": str(trash_target)}
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
    return {"ok": True, "deleted": str(p), "recoverable": False}


def organize_folder(folder: str, confirmed: bool = False) -> dict[str, Any]:
    base = Path(folder).expanduser()
    if not base.is_dir():
        return {"ok": False, "error": "Folder not found"}
    files = [f for f in base.iterdir() if f.is_file()]
    if len(files) > 10 and not confirmed:
        return {
            "ok": False,
            "requires_confirmation": True,
            "action": f"Organize {len(files)} files in '{base}' into category subfolders",
        }
    moved = 0
    for f in files:
        cat = categorize_extension(f.suffix)
        dest_dir = base / cat.capitalize()
        dest_dir.mkdir(exist_ok=True)
        shutil.move(str(f), str(dest_dir / f.name))
        moved += 1
    return {"ok": True, "moved": moved, "folder": str(base)}


def find_duplicates(folder: str, limit_files: int = 2000) -> dict[str, Any]:
    base = Path(folder).expanduser()
    if not base.is_dir():
        return {"ok": False, "error": "Folder not found"}
    by_size: dict[int, list[Path]] = defaultdict(list)
    count = 0
    for dirpath, _, filenames in os.walk(base):
        for fname in filenames:
            p = Path(dirpath) / fname
            try:
                by_size[p.stat().st_size].append(p)
                count += 1
            except OSError:
                continue
            if count >= limit_files:
                break
        if count >= limit_files:
            break

    duplicates: list[list[str]] = []
    for size, paths in by_size.items():
        if len(paths) < 2 or size == 0:
            continue
        by_hash: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            try:
                h = hashlib.sha256(p.read_bytes()).hexdigest()
                by_hash[h].append(str(p))
            except OSError:
                continue
        for group in by_hash.values():
            if len(group) > 1:
                duplicates.append(group)
    return {"ok": True, "duplicate_groups": duplicates, "groups_count": len(duplicates)}


def create_archive(sources: list[str], output_zip: str) -> dict[str, Any]:
    out = Path(output_zip).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for src in sources:
            p = Path(src).expanduser()
            if p.is_file():
                zf.write(p, arcname=p.name)
            elif p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        zf.write(f, arcname=str(f.relative_to(p.parent)))
    return {"ok": True, "archive": str(out), "size_bytes": out.stat().st_size}


def extract_archive(archive_path: str, dest_dir: str) -> dict[str, Any]:
    arc = Path(archive_path).expanduser()
    dst = Path(dest_dir).expanduser()
    if not arc.exists():
        return {"ok": False, "error": "Archive not found"}
    dst.mkdir(parents=True, exist_ok=True)
    shutil.unpack_archive(str(arc), str(dst))
    return {"ok": True, "extracted_to": str(dst)}


def analyze_and_preview(path: str, max_chars: int = 4000) -> dict[str, Any]:
    p = Path(path).expanduser()
    if not p.exists():
        return {"ok": False, "error": "File not found"}
    st = p.stat()
    mime, _ = mimetypes.guess_type(str(p))
    ext = p.suffix.lower()
    preview = ""

    try:
        if ext in CATEGORIES["code"] or ext in {".txt", ".md", ".csv", ".tsv", ".log"}:
            preview = p.read_text(encoding="utf-8", errors="replace")[:max_chars]
        elif ext == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(str(p))
                preview = "\n".join((page.extract_text() or "") for page in reader.pages[:5])[:max_chars]
            except ImportError:
                preview = "[Install pypdf to extract PDF text preview]"
        elif ext == ".docx":
            try:
                import docx  # type: ignore

                d = docx.Document(str(p))
                preview = "\n".join(para.text for para in d.paragraphs[:40])[:max_chars]
            except ImportError:
                import xml.etree.ElementTree as ET

                with zipfile.ZipFile(p) as zf:
                    xml_bytes = zf.read("word/document.xml")
                root_el = ET.fromstring(xml_bytes)
                texts = [el.text for el in root_el.iter() if el.tag.endswith("}t") and el.text]
                preview = " ".join(texts)[:max_chars]
        elif ext in {".xlsx", ".xls"}:
            try:
                import openpyxl  # type: ignore

                wb = openpyxl.load_workbook(str(p), read_only=True)
                ws = wb.active
                rows = []
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    rows.append(", ".join(str(c) for c in row if c is not None))
                    if idx >= 25:
                        break
                preview = "\n".join(rows)[:max_chars]
            except Exception:
                import xml.etree.ElementTree as ET

                with zipfile.ZipFile(p) as zf:
                    if "xl/sharedStrings.xml" in zf.namelist():
                        root_el = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                        texts = [el.text for el in root_el.iter() if el.tag.endswith("}t") and el.text]
                        preview = ", ".join(texts[:100])[:max_chars]
                    else:
                        preview = "[XLSX archive preview]"
        else:
            preview = f"Binary/media file ({mime or ext})"
    except Exception as exc:
        preview = f"[Preview error: {exc}]"

    return {
        "ok": True,
        "metadata": {
            "name": p.name,
            "path": str(p),
            "extension": ext,
            "category": categorize_extension(ext),
            "mime": mime or "application/octet-stream",
            "size_bytes": st.st_size,
            "modified_at": st.st_mtime,
        },
        "preview": preview,
    }


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    clean = (text or "").strip()
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    step = max(100, chunk_size - overlap)
    while start < len(clean):
        chunks.append(clean[start:start + chunk_size])
        start += step
    return chunks


def list_indexed_documents(limit: int = 100) -> list[dict[str, Any]]:
    with sqlite3.connect(str(INDEX_DB)) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(
            "SELECT path, name, category, size_bytes, modified_at FROM doc_index ORDER BY modified_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def clear_indexed_documents() -> dict[str, Any]:
    with sqlite3.connect(str(INDEX_DB)) as c:
        c.execute("DELETE FROM doc_index")
        c.execute("DELETE FROM doc_index_fts")
        c.execute("DELETE FROM doc_embeddings")
        c.execute("DELETE FROM doc_chunks")
    return {"ok": True, "cleared": True}


def index_folder_documents(folder: str, limit: int = 300) -> dict[str, Any]:
    files = search_files(folder, limit=limit)
    indexed = 0
    chunks_count = 0
    with sqlite3.connect(str(INDEX_DB)) as c:
        for f in files:
            info = analyze_and_preview(f["path"], max_chars=8000)
            if not info.get("ok"):
                continue
            full_text = info.get("preview", "")
            snippet = full_text[:1200]
            c.execute(
                "INSERT OR REPLACE INTO doc_index (path, name, category, size_bytes, modified_at, snippet) VALUES (?, ?, ?, ?, ?, ?)",
                (f["path"], f["name"], f["category"], f["size_bytes"], f["modified_at"], snippet),
            )
            c.execute("DELETE FROM doc_chunks WHERE path = ?", (f["path"],))
            for idx, ch in enumerate(chunk_text(full_text)):
                cid = hashlib.sha1(f"{f['path']}::{idx}".encode("utf-8", errors="ignore")).hexdigest()[:20]
                c.execute(
                    "INSERT OR REPLACE INTO doc_chunks (chunk_id, path, name, chunk_index, text, vector) VALUES (?, ?, ?, ?, ?, '')",
                    (cid, f["path"], f["name"], idx, ch),
                )
                chunks_count += 1
            indexed += 1
        try:
            c.execute("INSERT INTO doc_index_fts(doc_index_fts) VALUES('rebuild')")
        except sqlite3.DatabaseError:
            c.execute("DROP TABLE IF EXISTS doc_index_fts")
            c.execute(
                """
                CREATE VIRTUAL TABLE doc_index_fts USING fts5(
                    path, name, snippet,
                    content='doc_index',
                    content_rowid='rowid'
                )
                """
            )
            c.execute("INSERT INTO doc_index_fts(doc_index_fts) VALUES('rebuild')")
    return {"ok": True, "indexed": indexed, "chunks": chunks_count}


def search_indexed_documents(query: str, limit: int = 25) -> list[dict[str, Any]]:
    safe_q = '"' + query.replace('"', '""') + '"'
    with sqlite3.connect(str(INDEX_DB)) as c:
        c.row_factory = sqlite3.Row
        try:
            rows = c.execute(
                """
                SELECT d.* FROM doc_index d
                JOIN doc_index_fts f ON d.rowid = f.rowid
                WHERE doc_index_fts MATCH ? LIMIT ?
                """,
                (safe_q, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error:
            like = f"%{query}%"
            rows = c.execute(
                "SELECT * FROM doc_index WHERE name LIKE ? OR snippet LIKE ? LIMIT ?",
                (like, like, limit),
            ).fetchall()
            return [dict(r) for r in rows]


def _cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


async def rag_search_documents(query: str, limit: int = 6) -> dict[str, Any]:
    """Hybrid Document RAG: Ollama local embeddings + cosine similarity with FTS5 fallback."""
    from local_ai import local_ai

    q_vec = await local_ai.embed(query)
    if q_vec:
        with sqlite3.connect(str(INDEX_DB)) as c:
            c.row_factory = sqlite3.Row
            docs = [dict(r) for r in c.execute("SELECT path, name, category, snippet FROM doc_index LIMIT 200").fetchall()]
            emb_rows = {
                r["path"]: json.loads(r["vector"])
                for r in c.execute("SELECT path, vector FROM doc_embeddings").fetchall()
            }

            scored: list[dict[str, Any]] = []
            for d in docs:
                vec = emb_rows.get(d["path"])
                if vec is None and d.get("snippet"):
                    vec = await local_ai.embed(f"{d['name']}\n{d['snippet'][:800]}")
                    if vec:
                        c.execute(
                            "INSERT OR REPLACE INTO doc_embeddings (path, model, vector) VALUES (?, ?, ?)",
                            (d["path"], local_ai.config.embedding_model, json.dumps(vec)),
                        )
                if vec:
                    sim = round(_cosine_sim(q_vec, vec), 4)
                    scored.append({**d, "score": sim})
            c.commit()

        if scored:
            scored.sort(key=lambda x: x["score"], reverse=True)
            return {"ok": True, "mode": "vector_embeddings", "results": scored[:limit]}

    # Fallback to SQLite FTS5
    fts = search_indexed_documents(query, limit=limit)
    return {"ok": True, "mode": "fts5_keyword", "results": fts}
