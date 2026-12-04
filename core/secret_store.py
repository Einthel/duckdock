"""
Защищённое локальное хранилище секретов на базе Windows DPAPI (CryptProtectData/CryptUnprotectData).
Шифрует секреты ключом текущего пользователя Windows и сохраняет вне репозитория (%APPDATA%\\DuckDock\\secrets.dpapi).
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import logging
import os
from pathlib import Path
import threading
from typing import Dict, Optional

from core.config_schema import load_config, save_config

logger = logging.getLogger(__name__)

YANDEX_MUSIC_TOKEN_KEY = "yandex_music_token"
_CRYPTPROTECT_UI_FORBIDDEN = 0x01
_STORE_LOCK = threading.Lock()

try:
    import win32crypt  # type: ignore[import-untyped]

    HAS_WIN32CRYPT = True
except ImportError:
    win32crypt = None  # type: ignore[assignment]
    HAS_WIN32CRYPT = False


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _protect_bytes(raw: bytes) -> bytes:
    """Шифрует байты с помощью Windows DPAPI (текущий пользователь Windows)."""
    if HAS_WIN32CRYPT and win32crypt is not None:
        return bytes(win32crypt.CryptProtectData(raw, None, None, None, None, _CRYPTPROTECT_UI_FORBIDDEN))

    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is only available on Windows")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw) if raw else (ctypes.c_ubyte * 1)()
    in_blob = _DATA_BLOB(len(raw), buf)
    out_blob = _DATA_BLOB()

    if not crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _unprotect_bytes(protected: bytes) -> bytes:
    """Расшифровывает байты с помощью Windows DPAPI."""
    if HAS_WIN32CRYPT and win32crypt is not None:
        _desc, plain = win32crypt.CryptUnprotectData(
            protected,
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
        )
        return bytes(plain)

    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is only available on Windows")

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = (ctypes.c_ubyte * len(protected)).from_buffer_copy(protected) if protected else (ctypes.c_ubyte * 1)()
    in_blob = _DATA_BLOB(len(protected), buf)
    out_blob = _DATA_BLOB()

    if not crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def resolve_secrets_path(secrets_path: Optional[Path | str] = None) -> Path:
    """Возвращает путь к файлу зашифрованных секретов в пользовательском профиле ОС."""
    if secrets_path is not None:
        return Path(secrets_path)
    appdata = os.environ.get("APPDATA")
    base_dir = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base_dir / "DuckDock" / "secrets.dpapi"


def _read_store_locked(target: Path) -> Dict[str, str]:
    if not target.exists():
        return {}
    try:
        encrypted = target.read_bytes()
        if not encrypted:
            return {}
        plaintext = _unprotect_bytes(encrypted)
        data = json.loads(plaintext.decode("utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if isinstance(v, str)}
    except Exception as exc:
        logger.warning("secret_store: failed to read %s (%s)", target.name, type(exc).__name__)
    return {}


def _write_store_locked(target: Path, store: Dict[str, str]) -> bool:
    tmp_path = target.parent / f"{target.name}.tmp"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(store, ensure_ascii=False).encode("utf-8")
        encrypted = _protect_bytes(raw)
        tmp_path.write_bytes(encrypted)
        tmp_path.replace(target)
        return True
    except Exception as exc:
        logger.warning("secret_store: failed to write %s (%s)", target.name, type(exc).__name__)
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        return False


def load_secret(key: str, secrets_path: Optional[Path | str] = None) -> str:
    """Возвращает расшифрованный секрет по ключу или пустую строку."""
    target = resolve_secrets_path(secrets_path)
    with _STORE_LOCK:
        store = _read_store_locked(target)
        return store.get(key, "")


def save_secret(key: str, value: str, secrets_path: Optional[Path | str] = None) -> bool:
    """Шифрует и сохраняет секрет. Пустое значение удаляет ключ."""
    normalized = (value or "").strip()
    if not normalized:
        return delete_secret(key, secrets_path=secrets_path)
    target = resolve_secrets_path(secrets_path)
    with _STORE_LOCK:
        store = _read_store_locked(target)
        store[key] = normalized
        return _write_store_locked(target, store)


def delete_secret(key: str, secrets_path: Optional[Path | str] = None) -> bool:
    """Удаляет секрет из защищённого хранилища."""
    target = resolve_secrets_path(secrets_path)
    with _STORE_LOCK:
        if not target.exists():
            return True
        store = _read_store_locked(target)
        if key not in store:
            return True
        store.pop(key, None)
        return _write_store_locked(target, store)


def has_secret(key: str, secrets_path: Optional[Path | str] = None) -> bool:
    """Проверяет наличие непустого секрета без возврата его значения."""
    return bool(load_secret(key, secrets_path=secrets_path))


def migrate_yandex_token_from_config(
    config_path: Optional[Path | str] = None,
    secrets_path: Optional[Path | str] = None,
) -> str:
    """
    Переносит устаревший yandex_music_token из config.json в DPAPI-хранилище
    и очищает поле в config.json, чтобы секрет не попал в Git.
    """
    cfg = load_config(config_path)
    legacy_token = (cfg.media.yandex_music_token or "").strip()
    if legacy_token:
        if save_secret(YANDEX_MUSIC_TOKEN_KEY, legacy_token, secrets_path=secrets_path):
            cfg.media.yandex_music_token = ""
            save_config(cfg, config_path)
            logger.info("secret_store: migrated legacy yandex_music_token from config.json to DPAPI")
        return legacy_token
    return load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_path)


__all__ = [
    "HAS_WIN32CRYPT",
    "YANDEX_MUSIC_TOKEN_KEY",
    "delete_secret",
    "has_secret",
    "load_secret",
    "migrate_yandex_token_from_config",
    "resolve_secrets_path",
    "save_secret",
]
