"""
Константы ключей действий и вспомогательные функции форматирования клавиш
для инспектора свойств кнопки DuckDeck.
"""
from __future__ import annotations

from typing import Any

# Список 5 фирменных неоновых цветов
ACCENT_COLORS = [
    "#38bdf8",  # Cyan
    "#10b981",  # Emerald
    "#f59e0b",  # Amber
    "#f43f5e",  # Rose
    "#a855f7",  # Violet
]

# Ровно 8 базовых ортогональных примитивов DuckDeck
ACTION_PRIMITIVE_KEYS = [
    "hotkey",
    "launch",
    "audio",
    "media",
    "text",
    "system",
    "deck_nav",
    "macro",
]

# Источники данных живых тайлов (Live Status Tiles)
STATUS_SOURCE_KEYS = [
    "none",
    "mic_mute",
    "audio_device",
    "dimmer",
    "cpu_temp",
    "gpu_temp",
]

# Настройка индивидуального звука клика (sound_override)
CLICK_SOUND_KEYS = [
    "default",
    "muted",
    "custom",
]

# Режимы хоткея
HOTKEY_MODE_KEYS = [
    "press",
    "toggle",
]

# Типы запуска Launch
LAUNCH_KIND_KEYS = [
    "app",
    "file",
    "url",
]

# Категории аудиоподсистемы
AUDIO_CATEGORY_KEYS = [
    "volume",
    "device",
]

# Цели регулировки громкости
VOLUME_TARGET_KEYS = [
    "focus_app",
    "master",
    "mic",
]

# Действия со звуком
VOLUME_ACTION_KEYS = [
    "toggle_mute",
    "volume_up",
    "volume_down",
]

# Режимы аудиоустройства
AUDIO_DEVICE_MODE_KEYS = [
    "toggle",
    "set",
]

# Команды мультимедиа
MEDIA_COMMAND_KEYS = [
    "play_pause",
    "next_track",
    "prev_track",
    "stop",
    "mute",
    "volume_up",
    "volume_down",
]

# Системные команды (все 5 команд SystemActionParams)
SYSTEM_COMMAND_KEYS = [
    "toggle_dimmer",
    "screenshot",
    "lock_workstation",
    "sleep_display",
    "close_window",
]

# Цели скриншота
SCREENSHOT_TARGET_KEYS = [
    "primary",
    "active_window",
]


def _parse_keys_list(hotkey_str: str) -> list[str]:
    """Парсит строку 'Ctrl + Shift + D' в ['ctrl', 'shift', 'd']."""
    if not hotkey_str or not hotkey_str.strip():
        return []
    return [k.strip().lower() for k in hotkey_str.split("+") if k.strip()]


def _format_keys_list(keys: Any) -> str:
    """Форматирует список клавиш ['ctrl', 'd'] в 'Ctrl + D'."""
    if not isinstance(keys, list):
        return str(keys) if keys else ""
    parts: list[str] = []
    for k in keys:
        lk = str(k).strip().lower()
        if not lk:
            continue
        if lk == "ctrl":
            parts.append("Ctrl")
        elif lk == "alt":
            parts.append("Alt")
        elif lk == "shift":
            parts.append("Shift")
        elif lk in ("win", "cmd", "meta"):
            parts.append("Win")
        elif lk.startswith("f") and lk[1:].isdigit():
            parts.append(lk.upper())
        elif len(lk) == 1:
            parts.append(lk.upper())
        else:
            parts.append(lk.capitalize())
    return " + ".join(parts)
