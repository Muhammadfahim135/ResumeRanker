"""Private document storage. Files get random names, live outside any web root, are encrypted when
a key is configured, and are only served through authorised endpoints."""

import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _root() -> Path:
    root = get_settings().storage_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def _cipher() -> Fernet | None:
    key = get_settings().file_encryption_key
    return Fernet(key) if key else None


def save(data: bytes) -> str:
    cipher = _cipher()
    key = f"{uuid.uuid4().hex}{'.enc' if cipher else '.bin'}"
    path = _root() / key[:2] / key
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(cipher.encrypt(data) if cipher else data)
    return key


def _path(key: str) -> Path:
    path = (_root() / key[:2] / key).resolve()
    if not path.is_relative_to(_root().resolve()):
        raise ValueError("Invalid storage key")
    return path


def load(key: str) -> bytes:
    data = _path(key).read_bytes()
    if not key.endswith(".enc"):
        return data
    cipher = _cipher()
    if cipher is None:
        raise RuntimeError("This file is encrypted and FILE_ENCRYPTION_KEY is not set.")
    try:
        return cipher.decrypt(data)
    except InvalidToken as exc:
        raise RuntimeError("This file was encrypted with a different key.") from exc


def delete(key: str) -> None:
    _path(key).unlink(missing_ok=True)
