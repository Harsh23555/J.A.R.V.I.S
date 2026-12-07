"""
backend/core — Core security, credential, encrypted storage, and audit primitives for JARVIS.
"""
from .audit import AuditLogger, audit_logger
from .credentials import CredentialStore, credential_store
from .crypto import (
    decrypt_bytes,
    derive_key,
    encrypt_bytes,
    export_encrypted_backup,
    import_encrypted_backup,
)
from .database import SecureSQLiteDB

__all__ = [
    "AuditLogger",
    "audit_logger",
    "CredentialStore",
    "credential_store",
    "SecureSQLiteDB",
    "derive_key",
    "encrypt_bytes",
    "decrypt_bytes",
    "export_encrypted_backup",
    "import_encrypted_backup",
]
