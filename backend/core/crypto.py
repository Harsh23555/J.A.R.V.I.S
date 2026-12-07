"""
crypto.py — Authenticated encryption (AES-256-GCM) and key derivation (PBKDF2-HMAC-SHA256)
for JARVIS encrypted backups, local payload protection, and E2EE sync.
Uses `cryptography` when loadable, with a native Windows CNG (`bcrypt.dll`) AES-256-GCM
fallback so encryption works even under strict Windows Application Control policies.
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wintypes
import hashlib
import json
import os
import platform
import time
from pathlib import Path
from typing import Any

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore
    CRYPTOGRAPHY_AVAILABLE = True
except Exception:  # ImportError or Windows App Control DLL block
    AESGCM = None  # type: ignore
    CRYPTOGRAPHY_AVAILABLE = False

PBKDF2_ITERATIONS = 310_000
BACKUP_FORMAT_VERSION = 1

# ── Windows CNG (bcrypt.dll) AES-256-GCM Fallback ─────────────────────────────

class _BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.ULONG),
        ("dwInfoVersion", wintypes.ULONG),
        ("pbNonce", ctypes.c_void_p),
        ("cbNonce", wintypes.ULONG),
        ("pbAuthData", ctypes.c_void_p),
        ("cbAuthData", wintypes.ULONG),
        ("pbTag", ctypes.c_void_p),
        ("cbTag", wintypes.ULONG),
        ("pbMacContext", ctypes.c_void_p),
        ("cbMacContext", wintypes.ULONG),
        ("cbAAD", wintypes.ULONG),
        ("cbData", ctypes.c_uint64),
        ("dwFlags", wintypes.ULONG),
    ]


def _cng_aes_gcm(encrypt: bool, key: bytes, nonce: bytes, data: bytes, aad: bytes, tag: bytes = b"") -> tuple[bytes, bytes]:
    if platform.system() != "Windows":
        raise RuntimeError("Windows CNG fallback is only available on Windows.")

    bcrypt = ctypes.windll.bcrypt
    h_alg = ctypes.c_void_p()
    h_key = ctypes.c_void_p()

    status = bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(h_alg), "AES", None, 0)
    if status != 0:
        raise OSError(f"BCryptOpenAlgorithmProvider failed: 0x{status:08x}")

    try:
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        status = bcrypt.BCryptSetProperty(
            h_alg, "ChainingMode", ctypes.cast(mode, ctypes.c_void_p), ctypes.sizeof(mode), 0
        )
        if status != 0:
            raise OSError(f"BCryptSetProperty(ChainingModeGCM) failed: 0x{status:08x}")

        key_buf = ctypes.create_string_buffer(key, len(key))
        status = bcrypt.BCryptGenerateSymmetricKey(
            h_alg, ctypes.byref(h_key), None, 0, key_buf, len(key), 0
        )
        if status != 0:
            raise OSError(f"BCryptGenerateSymmetricKey failed: 0x{status:08x}")

        try:
            nonce_buf = ctypes.create_string_buffer(nonce, len(nonce))
            aad_buf = ctypes.create_string_buffer(aad, len(aad)) if aad else None
            tag_buf = ctypes.create_string_buffer(tag, 16) if not encrypt else ctypes.create_string_buffer(16)

            auth_info = _BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO()
            auth_info.cbSize = ctypes.sizeof(_BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO)
            auth_info.dwInfoVersion = 1
            auth_info.pbNonce = ctypes.cast(nonce_buf, ctypes.c_void_p)
            auth_info.cbNonce = len(nonce)
            auth_info.pbAuthData = ctypes.cast(aad_buf, ctypes.c_void_p) if aad_buf else None
            auth_info.cbAuthData = len(aad)
            auth_info.pbTag = ctypes.cast(tag_buf, ctypes.c_void_p)
            auth_info.cbTag = 16

            in_buf = ctypes.create_string_buffer(data, len(data)) if data else ctypes.create_string_buffer(1)
            out_buf = ctypes.create_string_buffer(max(1, len(data)))
            cb_result = wintypes.ULONG(0)

            fn = bcrypt.BCryptEncrypt if encrypt else bcrypt.BCryptDecrypt
            status = fn(
                h_key,
                in_buf,
                len(data),
                ctypes.byref(auth_info),
                None,
                0,
                out_buf,
                len(data),
                ctypes.byref(cb_result),
                0,
            )
            if status != 0:
                raise ValueError(f"AES-GCM {'encryption' if encrypt else 'authentication/decryption'} failed: 0x{status:08x}")

            return bytes(out_buf[: cb_result.value]), bytes(tag_buf[:16])
        finally:
            bcrypt.BCryptDestroyKey(h_key)
    finally:
        bcrypt.BCryptCloseAlgorithmProvider(h_alg, 0)


CNG_AVAILABLE = platform.system() == "Windows"
AES_GCM_AVAILABLE = CRYPTOGRAPHY_AVAILABLE or CNG_AVAILABLE


def _require_crypto() -> None:
    if not AES_GCM_AVAILABLE:
        raise RuntimeError("No AES-256-GCM provider available (install 'cryptography' or run on Windows).")


def derive_key(password: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    """Derive a 256-bit key from a password and 16-byte salt using PBKDF2-HMAC-SHA256."""
    if not password:
        raise ValueError("Password must not be empty.")
    if len(salt) < 16:
        raise ValueError("Salt must be at least 16 bytes.")
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)


def encrypt_bytes(plaintext: bytes, key: bytes, aad: bytes = b"JARVIS_v4") -> bytes:
    """Encrypt bytes with AES-256-GCM. Returns nonce (12B) + ciphertext + tag (16B)."""
    _require_crypto()
    if len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key.")
    nonce = os.urandom(12)
    if CRYPTOGRAPHY_AVAILABLE and AESGCM is not None:
        return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)
    ct, tag = _cng_aes_gcm(True, key, nonce, plaintext, aad)
    return nonce + ct + tag


def decrypt_bytes(blob: bytes, key: bytes, aad: bytes = b"JARVIS_v4") -> bytes:
    """Decrypt bytes produced by encrypt_bytes."""
    _require_crypto()
    if len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key.")
    if len(blob) < 28:
        raise ValueError("Encrypted payload is too short or corrupted.")
    nonce = blob[:12]
    if CRYPTOGRAPHY_AVAILABLE and AESGCM is not None:
        return AESGCM(key).decrypt(nonce, blob[12:], aad)
    ct, tag = blob[12:-16], blob[-16:]
    pt, _ = _cng_aes_gcm(False, key, nonce, ct, aad, tag=tag)
    return pt


def export_encrypted_backup(payload: dict[str, Any], password: str, output_path: Path) -> dict[str, Any]:
    """Serialize payload as JSON and write an authenticated AES-256-GCM encrypted backup file."""
    _require_crypto()
    salt = os.urandom(16)
    key = derive_key(password, salt)
    raw_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    aad = f"JARVIS_BACKUP_v{BACKUP_FORMAT_VERSION}".encode("ascii")
    sealed = encrypt_bytes(raw_json, key, aad=aad)

    envelope = {
        "version": BACKUP_FORMAT_VERSION,
        "kdf": "pbkdf2_hmac_sha256",
        "iterations": PBKDF2_ITERATIONS,
        "salt_b64": base64.b64encode(salt).decode("ascii"),
        "cipher": "aes-256-gcm",
        "payload_b64": base64.b64encode(sealed).decode("ascii"),
        "created_at": time.time(),
    }
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
    return {"ok": True, "path": str(out), "bytes": out.stat().st_size}


def import_encrypted_backup(backup_path: Path, password: str) -> dict[str, Any]:
    """Read, authenticate, and decrypt an encrypted backup file."""
    _require_crypto()
    p = Path(backup_path)
    if not p.is_file():
        raise FileNotFoundError(f"Backup file not found: {p}")
    envelope = json.loads(p.read_text(encoding="utf-8"))
    version = int(envelope["version"])
    if version != BACKUP_FORMAT_VERSION:
        raise ValueError(f"Unsupported backup version: {version}")
    salt = base64.b64decode(envelope["salt_b64"])
    iterations = int(envelope.get("iterations", PBKDF2_ITERATIONS))
    sealed = base64.b64decode(envelope["payload_b64"])
    key = derive_key(password, salt, iterations=iterations)
    aad = f"JARVIS_BACKUP_v{version}".encode("ascii")
    raw_json = decrypt_bytes(sealed, key, aad=aad)
    data = json.loads(raw_json.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Decrypted backup payload is not a JSON object.")
    return data
