"""Encrypt or decrypt the local SQLite database for the GitHub Actions runner.

Only the encrypted ``bot.db.enc`` belongs in the repository.  The Fernet key is
read from DB_ENCRYPT_KEY, which must be a GitHub Actions secret, never a file.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


DB_PATH = Path(os.getenv("DB_PATH", "bot.db"))
ENC_PATH = Path(f"{DB_PATH}.enc")


def cipher() -> Fernet:
    key = os.getenv("DB_ENCRYPT_KEY", "").strip().encode()
    if not key:
        raise SystemExit("DB_ENCRYPT_KEY is required.")
    try:
        return Fernet(key)
    except (ValueError, TypeError) as exc:
        raise SystemExit("DB_ENCRYPT_KEY is not a valid Fernet key.") from exc


def write_private(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass  # Windows does not support POSIX permission bits.
    os.replace(tmp, path)


def decrypt() -> None:
    if not ENC_PATH.exists():
        print("No encrypted database yet; a new one will be created.")
        return
    try:
        plain = cipher().decrypt(ENC_PATH.read_bytes())
    except InvalidToken as exc:
        raise SystemExit("Cannot decrypt database: wrong key or damaged encrypted file.") from exc
    write_private(DB_PATH, plain)
    print("Database decrypted for this temporary runner.")


def encrypt() -> None:
    if not DB_PATH.exists():
        raise SystemExit("Database file was not created; nothing to encrypt.")
    # Checkpoint WAL before reading so no recent answers are accidentally omitted.
    con = sqlite3.connect(DB_PATH)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Database integrity check failed; encrypted copy was not replaced.")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    write_private(ENC_PATH, cipher().encrypt(DB_PATH.read_bytes()))
    DB_PATH.unlink()
    for suffix in ("-wal", "-shm"):
        Path(f"{DB_PATH}{suffix}").unlink(missing_ok=True)
    print("Database encrypted; plaintext copy removed.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"encrypt", "decrypt"}:
        raise SystemExit("Usage: python scripts/crypto_db.py encrypt|decrypt")
    {"encrypt": encrypt, "decrypt": decrypt}[sys.argv[1]]()
