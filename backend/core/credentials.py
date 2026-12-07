"""
credentials.py — OS-native credential & secret storage for JARVIS.
Uses Windows DPAPI (CryptProtectData / CryptUnprotectData via ctypes) so secrets
are bound to the current Windows user account without external cloud dependencies.
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wintypes
import json
import os
import platform
from pathlib import Path
from typing import Optional

DEFAULT_STORE_PATH = Path.home() / ".jarvis" / "credentials.dpapi.json"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _dpapi_protect(data: bytes, entropy: bytes = b"JARVIS_LOCAL_VAULT_v1") -> bytes:
    """Encrypt bytes using Windows DPAPI CryptProtectData."""
    if platform.system() != "Windows":
        raise RuntimeError("DPAPI is only supported on Windows.")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DATA_BLOB(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))

    ent_buf = ctypes.create_string_buffer(entropy, len(entropy))
    ent_blob = _DATA_BLOB(len(entropy), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_byte)))

    out_blob = _DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "JARVIS_SECRET",
        ctypes.byref(ent_blob),
        None,
        None,
        0x1,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(encrypted: bytes, entropy: bytes = b"JARVIS_LOCAL_VAULT_v1") -> bytes:
    """Decrypt bytes using Windows DPAPI CryptUnprotectData."""
    if platform.system() != "Windows":
        raise RuntimeError("DPAPI is only supported on Windows.")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    in_buf = ctypes.create_string_buffer(encrypted, len(encrypted))
    in_blob = _DATA_BLOB(len(encrypted), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_byte)))

    ent_buf = ctypes.create_string_buffer(entropy, len(entropy))
    ent_blob = _DATA_BLOB(len(entropy), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_byte)))

    out_blob = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        ctypes.byref(ent_blob),
        None,
        None,
        0x1,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


class CredentialStore:
    """Encrypted local credential & key store backed by Windows DPAPI."""

    def __init__(self, store_path: Optional[Path] = None) -> None:
        self.store_path = Path(store_path) if store_path else DEFAULT_STORE_PATH

    def _load_map(self) -> dict[str, str]:
        if not self.store_path.exists():
            return {}
        try:
            raw = self.store_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_map(self, data: dict[str, str]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def set_secret(self, key: str, value: str) -> None:
        if not key or not isinstance(key, str):
            raise ValueError("Credential key must be a non-empty string.")
        protected = _dpapi_protect(value.encode("utf-8"))
        data = self._load_map()
        data[key] = base64.b64encode(protected).decode("ascii")
        self._save_map(data)

    def get_secret(self, key: str) -> Optional[str]:
        data = self._load_map()
        b64 = data.get(key)
        if not b64:
            return None
        protected = base64.b64decode(b64)
        return _dpapi_unprotect(protected).decode("utf-8")

    def delete_secret(self, key: str) -> bool:
        data = self._load_map()
        if key not in data:
            return False
        del data[key]
        self._save_map(data)
        return True

    def list_keys(self) -> list[str]:
        return sorted(self._load_map().keys())

    def get_or_create_master_key(self, key_name: str = "jarvis_db_master_key") -> str:
        """Return an existing 32-byte hex master key or generate and store a new one."""
        existing = self.get_secret(key_name)
        if existing:
            return existing
        new_key = os.urandom(32).hex()
        self.set_secret(key_name, new_key)
        return new_key


credential_store = CredentialStore()
