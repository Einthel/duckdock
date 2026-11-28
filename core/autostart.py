"""
Управление автозапуском DuckDock при старте Windows через реестр (HKCU\\...\\Run).
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

logger = logging.getLogger("duckdock.core.autostart")

_RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_VALUE_NAME = "DuckDock"


def _build_launch_command() -> str:
    """Формирует команду запуска DuckDock для ключа автозагрузки Windows."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    main_py = Path(__file__).resolve().parents[1] / "main.py"
    return f'"{Path(sys.executable).resolve()}" "{main_py}"'


def is_windows_autostart_enabled() -> bool:
    """Проверяет, добавлен ли DuckDock в автозагрузку текущего пользователя."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, _APP_VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception as exc:
        logger.debug("Не удалось прочитать статус автозагрузки: %s", exc)
        return False


def set_windows_autostart(enabled: bool) -> bool:
    """Включает или отключает автозапуск DuckDock в реестре Windows."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            _RUN_KEY_PATH,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, _APP_VALUE_NAME, 0, winreg.REG_SZ, _build_launch_command())
            else:
                try:
                    winreg.DeleteValue(key, _APP_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception as exc:
        logger.warning("Не удалось обновить автозагрузку Windows: %s", exc)
        return False


__all__ = ["is_windows_autostart_enabled", "set_windows_autostart"]
