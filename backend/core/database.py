"""
database.py — Hardened SQLite / SQLCipher database wrapper for JARVIS.
Applies WAL mode, foreign keys, secure_delete, and optional SQLCipher key pragma
sourced from OS credential storage.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

try:
    import sqlcipher3.dbapi2 as sqlcipher_db  # type: ignore
    SQLCIPHER_AVAILABLE = True
except ImportError:  # pragma: no cover
    sqlcipher_db = None  # type: ignore
    SQLCIPHER_AVAILABLE = False


class SecureSQLiteDB:
    """Manages hardened SQLite (or SQLCipher when available) connections."""

    def __init__(self, db_path: Path, encryption_key: Optional[str] = None) -> None:
        self.db_path = Path(db_path)
        self.encryption_key = encryption_key
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def is_encrypted_driver(self) -> bool:
        return SQLCIPHER_AVAILABLE and bool(self.encryption_key)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        if SQLCIPHER_AVAILABLE and self.encryption_key:
            conn = sqlcipher_db.connect(str(self.db_path))
            safe_key = self.encryption_key.replace("'", "''")
            conn.execute(f"PRAGMA key = '{safe_key}'")
        else:
            conn = sqlite3.connect(str(self.db_path))

        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA secure_delete=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
