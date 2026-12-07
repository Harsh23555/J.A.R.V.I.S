"""
file_manager.py — Windows File & Folder Automation.
Handles searching files, opening folders in Explorer, creating folders, renaming files,
reading file contents, and safe deletion with confirmation and Recycle Bin protection.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any, Optional

from .automation_permissions import check_permission, is_emergency_stop_active

logger = logging.getLogger("jarvis.automation.file_manager")

KNOWN_FOLDERS = {
    "downloads": Path.home() / "Downloads",
    "desktop": Path.home() / "Desktop",
    "documents": Path.home() / "Documents",
    "pictures": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "videos": Path.home() / "Videos",
    "home": Path.home(),
}


def open_folder(folder_name_or_path: str = "downloads") -> dict[str, Any]:
    """Open a folder in Windows File Explorer (e.g. downloads, desktop, documents, or explicit path)."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    q = folder_name_or_path.lower().strip()
    target: Path
    if q in KNOWN_FOLDERS:
        target = KNOWN_FOLDERS[q]
    else:
        target = Path(folder_name_or_path).expanduser().resolve()

    if not target.exists():
        # Search for folder name under home
        found = list(Path.home().glob(f"**/{folder_name_or_path}"))
        if found and found[0].is_dir():
            target = found[0]
        else:
            return {"ok": False, "error": f"Folder '{folder_name_or_path}' not found."}

    try:
        os.startfile(str(target))  # type: ignore[attr-defined]
        return {"ok": True, "opened": str(target), "path": str(target), "verified": True}
    except Exception as exc:
        return {"ok": False, "error": f"Failed to open folder: {exc}"}


def create_folder(folder_path: str, parent_dir: Optional[str] = None) -> dict[str, Any]:
    """Create a new directory at specified path or under parent directory."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    p = Path(folder_path).expanduser()
    if not p.is_absolute():
        base = Path(parent_dir).expanduser() if parent_dir else (Path.home() / "Desktop")
        p = base / folder_path

    try:
        p.mkdir(parents=True, exist_ok=True)
        return {"ok": True, "created": str(p), "verified": p.exists() and p.is_dir()}
    except Exception as exc:
        return {"ok": False, "error": f"Could not create folder: {exc}"}


def rename_file(src_path: str, new_name: str) -> dict[str, Any]:
    """Rename a file or folder safely."""
    if is_emergency_stop_active():
        return {"ok": False, "error": "Emergency stop active."}

    src = Path(src_path).expanduser().resolve()
    if not src.exists():
        return {"ok": False, "error": f"Source path '{src_path}' does not exist."}

    dst = src.parent / new_name
    if dst.exists():
        return {"ok": False, "error": f"Destination path '{dst}' already exists."}

    try:
        src.rename(dst)
        return {
            "ok": True,
            "old_path": str(src),
            "new_path": str(dst),
            "new_name": new_name,
            "verified": dst.exists(),
        }
    except Exception as exc:
        return {"ok": False, "error": f"Rename failed: {exc}"}


def delete_file_or_folder(target_path: str, confirmed: bool = False) -> dict[str, Any]:
    """Delete a file or folder safely to the Recycle Bin. Requires confirmation!"""
    p = Path(target_path).expanduser().resolve()
    if not p.exists():
        return {"ok": False, "error": f"Target '{target_path}' not found."}

    perm = check_permission(
        "file_delete",
        confirmed=confirmed,
        details=f"Permanently/recycle delete: {p}",
        payload={"path": str(p)},
    )
    if not perm.get("allowed", True):
        return perm

    try:
        from send2trash import send2trash  # type: ignore
        send2trash(str(p))
        return {"ok": True, "deleted": str(p), "recycled": True, "verified": not p.exists()}
    except ImportError:
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return {"ok": True, "deleted": str(p), "recycled": False, "verified": not p.exists()}
    except Exception as exc:
        return {"ok": False, "error": f"Failed to delete {p}: {exc}"}


def search_files_on_computer(
    query: str,
    root: Optional[str] = None,
    max_results: int = 25,
) -> list[dict[str, Any]]:
    """Search files across user folders (Desktop, Documents, Downloads, or custom root)."""
    q = query.lower().strip()
    search_dirs = [Path(root).expanduser()] if root else [
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
    ]

    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for base in search_dirs:
        if not base.exists():
            continue
        try:
            for item in base.rglob("*"):
                if len(results) >= max_results:
                    break
                if any(part.startswith((".", "$")) for part in item.parts):
                    continue
                if q in item.name.lower():
                    s_path = str(item)
                    if s_path not in seen:
                        seen.add(s_path)
                        try:
                            size = item.stat().st_size if item.is_file() else 0
                        except Exception:
                            size = 0
                        results.append({
                            "name": item.name,
                            "path": s_path,
                            "is_dir": item.is_dir(),
                            "size_bytes": size,
                        })
        except Exception as exc:
            logger.debug("Error searching %s: %s", base, exc)

    return results
