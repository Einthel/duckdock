"""
Единый реестр модулей DuckDock (module_id), вкладок сайдбара,
вкладок SettingsCenterWindow и слотов расширений (Extension Slots).
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional, Tuple

from PySide6.QtWidgets import QWidget

from core.settings_base import BaseSettingsTab


def _resource_base_dirs() -> list[Path]:
    """Возвращает базовые директории поиска относительных ресурсов (dev и frozen)."""
    if getattr(sys, "frozen", False):
        dirs: list[Path] = [Path(sys.executable).resolve().parent]
        if hasattr(sys, "_MEIPASS"):
            meipass_dir = Path(sys._MEIPASS)  # type: ignore[attr-defined]
            if meipass_dir not in dirs:
                dirs.append(meipass_dir)
        return dirs
    return [Path(__file__).resolve().parent.parent]


def resolve_resource_path(rel_path: Optional[str]) -> Optional[str]:
    """Разрешить относительный путь ресурса для dev-режима и frozen-сборки."""
    if not rel_path:
        return None
    candidate = Path(rel_path)
    if candidate.is_absolute():
        return str(candidate)
    base_dirs = _resource_base_dirs()
    for base_dir in base_dirs:
        resolved = base_dir / candidate
        if resolved.exists():
            return str(resolved)
    return str(base_dirs[-1] / candidate)


def to_relative_resource_path(path_str: Optional[str]) -> Optional[str]:
    """Преобразует путь внутри проекта/папки программы в относительный POSIX-путь."""
    if not path_str:
        return None
    candidate = Path(path_str)
    if not candidate.is_absolute():
        return candidate.as_posix()
    resolved_candidate = candidate.resolve()
    for base_dir in _resource_base_dirs():
        try:
            rel = resolved_candidate.relative_to(base_dir.resolve())
            return rel.as_posix()
        except ValueError:
            continue
    return path_str


@dataclass(frozen=True)
class ModuleDescriptor:
    """Декларативное описание модуля в оболочке DuckDock."""

    module_id: str
    icon: str
    sidebar_title_key: str
    settings_title_key: str
    sidebar_index: Optional[int] = None
    settings_tab_id: Optional[str] = None
    icon_bg_gradient: Tuple[str, str] = ("#1e293b", "#0f172a")
    accent_color: str = "#38bdf8"
    show_on_home: bool = True
    icon_path: Optional[str] = None


MODULE_REGISTRY: Tuple[ModuleDescriptor, ...] = (
    ModuleDescriptor(
        module_id="youtube",
        icon="▶",
        sidebar_title_key="sidebar.tabs.youtube",
        settings_title_key="settings.center.tabs.media",
        sidebar_index=0,
        settings_tab_id="media",
        icon_bg_gradient=("#ef4444", "#dc2626"),
        accent_color="#ef4444",
        show_on_home=True,
        icon_path="resources/icons/apple/youtube.svg",
    ),
    ModuleDescriptor(
        module_id="youtube_music",
        icon="🎵",
        sidebar_title_key="sidebar.tabs.youtube_music",
        settings_title_key="settings.center.tabs.media",
        sidebar_index=1,
        settings_tab_id="media",
        icon_bg_gradient=("#f43f5e", "#e11d48"),
        accent_color="#f43f5e",
        show_on_home=True,
        icon_path="resources/icons/apple/youtube_music.svg",
    ),
    ModuleDescriptor(
        module_id="twitch",
        icon="📺",
        sidebar_title_key="sidebar.tabs.twitch",
        settings_title_key="settings.center.tabs.media",
        sidebar_index=2,
        settings_tab_id="media",
        icon_bg_gradient=("#9146ff", "#6441a5"),
        accent_color="#9146ff",
        show_on_home=True,
        icon_path="resources/icons/apple/twitch.svg",
    ),
    ModuleDescriptor(
        module_id="telemetry",
        icon="⚡",
        sidebar_title_key="sidebar.tabs.sensors",
        settings_title_key="settings.center.tabs.telemetry",
        sidebar_index=3,
        settings_tab_id="telemetry",
        icon_bg_gradient=("#f59e0b", "#d97706"),
        accent_color="#f59e0b",
        show_on_home=True,
        icon_path="resources/icons/apple/monitoring.svg",
    ),
    ModuleDescriptor(
        module_id="deck",
        icon="🎛",
        sidebar_title_key="sidebar.tabs.deck",
        settings_title_key="settings.center.tabs.deck",
        sidebar_index=4,
        settings_tab_id="deck",
        icon_bg_gradient=("#8b5cf6", "#6366f1"),
        accent_color="#8b5cf6",
        show_on_home=True,
        icon_path="resources/icons/apple/duckdeck.svg",
    ),
    ModuleDescriptor(
        module_id="audio",
        icon="🔊",
        sidebar_title_key="sidebar.tabs.audio",
        settings_title_key="settings.center.tabs.audio",
        sidebar_index=5,
        settings_tab_id="audio",
        icon_bg_gradient=("#10b981", "#059669"),
        accent_color="#10b981",
        show_on_home=True,
        icon_path="resources/icons/apple/audio.svg",
    ),
    ModuleDescriptor(
        module_id="showcase",
        icon="📊",
        sidebar_title_key="sidebar.tabs.showcase",
        settings_title_key="settings.center.tabs.general",
        sidebar_index=6,
        settings_tab_id="general",
        icon_bg_gradient=("#3b82f6", "#2563eb"),
        accent_color="#3b82f6",
        show_on_home=True,
        icon_path="resources/icons/apple/showcase.svg",
    ),
    ModuleDescriptor(
        module_id="music",
        icon="🎵",
        sidebar_title_key="sidebar.tabs.music",
        settings_title_key="sidebar.tabs.music",
        sidebar_index=None,
        settings_tab_id=None,
        icon_bg_gradient=("#ec4899", "#db2777"),
        accent_color="#ec4899",
        show_on_home=True,
        icon_path="resources/icons/apple/music.svg",
    ),
    ModuleDescriptor(
        module_id="general",
        icon="⚙",
        sidebar_title_key="sidebar.tabs.settings",
        settings_title_key="settings.center.tabs.general",
        sidebar_index=None,
        settings_tab_id="general",
        icon_bg_gradient=("#64748b", "#475569"),
        accent_color="#94a3b8",
        show_on_home=True,
        icon_path="resources/icons/apple/settings.svg",
    ),
    ModuleDescriptor(
        module_id="peripherals",
        icon="🔋",
        sidebar_title_key="settings.center.tabs.peripherals",
        settings_title_key="settings.center.tabs.peripherals",
        sidebar_index=None,
        settings_tab_id="peripherals",
        icon_bg_gradient=("#06b6d4", "#0891b2"),
        accent_color="#06b6d4",
        show_on_home=False,
    ),
    ModuleDescriptor(
        module_id="duckmain",
        icon="🚘",
        sidebar_title_key="settings.center.tabs.duckmain",
        settings_title_key="settings.center.tabs.duckmain",
        sidebar_index=None,
        settings_tab_id="duckmain",
        icon_bg_gradient=("#6366f1", "#4f46e5"),
        accent_color="#6366f1",
        show_on_home=False,
    ),
    ModuleDescriptor(
        module_id="media",
        icon="▶",
        sidebar_title_key="settings.center.tabs.media",
        settings_title_key="settings.center.tabs.media",
        sidebar_index=None,
        settings_tab_id="media",
        icon_bg_gradient=("#ef4444", "#dc2626"),
        accent_color="#ef4444",
        show_on_home=False,
    ),
)

MODULES_BY_ID: Dict[str, ModuleDescriptor] = {m.module_id: m for m in MODULE_REGISTRY}

SIDEBAR_MODULES: Tuple[ModuleDescriptor, ...] = tuple(
    sorted(
        (m for m in MODULE_REGISTRY if m.sidebar_index is not None),
        key=lambda m: int(m.sidebar_index),  # type: ignore[arg-type]
    )
)

HOME_MODULES: Tuple[ModuleDescriptor, ...] = tuple(
    m for m in MODULE_REGISTRY if m.show_on_home
)

SETTINGS_TAB_ORDER: Tuple[str, ...] = (
    "general",
    "media",
    "telemetry",
    "deck",
    "audio",
    "peripherals",
    "duckmain",
)

SETTINGS_MODULES: Tuple[ModuleDescriptor, ...] = tuple(
    MODULES_BY_ID[mid] for mid in SETTINGS_TAB_ORDER
)

_SETTINGS_INDEX_BY_ID: Dict[str, int] = {
    mid: idx for idx, mid in enumerate(SETTINGS_TAB_ORDER)
}

_settings_tab_factories: Dict[str, Callable[[], BaseSettingsTab]] = {}
_extension_widget_factories: Dict[str, Callable[[Optional[QWidget]], QWidget]] = {}


def is_module_enabled(
    module_id: str,
    disabled_modules: Optional[Iterable[str]] = None,
) -> bool:
    """Проверить, активен ли модуль с учётом списка disabled_modules."""
    if not disabled_modules:
        return True
    return module_id not in set(disabled_modules)


def get_active_sidebar_modules(
    disabled_modules: Optional[Iterable[str]] = None,
) -> Tuple[ModuleDescriptor, ...]:
    """Вернуть кортеж активных модулей сайдбара с учётом disabled_modules."""
    if not disabled_modules:
        return SIDEBAR_MODULES
    disabled = set(disabled_modules)
    return tuple(m for m in SIDEBAR_MODULES if m.module_id not in disabled)


def get_active_home_modules(
    disabled_modules: Optional[Iterable[str]] = None,
) -> Tuple[ModuleDescriptor, ...]:
    """Вернуть кортеж активных модулей главного экрана с учётом disabled_modules."""
    if not disabled_modules:
        return HOME_MODULES
    disabled = set(disabled_modules)
    return tuple(m for m in HOME_MODULES if m.module_id not in disabled)


def get_module_id_for_sidebar_index(index: int) -> str:
    """Вернуть module_id для индекса вкладки 7\" сайдбара (или 'general' для динамических)."""
    for desc in SIDEBAR_MODULES:
        if desc.sidebar_index == index:
            return desc.module_id
    return "general"


def get_module_descriptor(module_id: str) -> Optional[ModuleDescriptor]:
    """Вернуть ModuleDescriptor по module_id (или None)."""
    return MODULES_BY_ID.get(module_id)


def get_settings_tab_id(module_id: str) -> Optional[str]:
    """Вернуть settings_tab_id для module_id из реестра."""
    desc = MODULES_BY_ID.get(module_id)
    return desc.settings_tab_id if desc is not None else None


def get_settings_index(module_or_tab: int | str) -> int:
    """Разрешить int или module_id (включая 'showcase' -> 'general') в индекс вкладки SettingsCenter."""
    if isinstance(module_or_tab, int):
        return module_or_tab
    desc = MODULES_BY_ID.get(module_or_tab)
    target_id = desc.settings_tab_id if (desc and desc.settings_tab_id) else module_or_tab
    return _SETTINGS_INDEX_BY_ID.get(target_id, _SETTINGS_INDEX_BY_ID["general"])


def get_settings_module_id_for_sidebar_index(index: int) -> str:
    """Вернуть целевой settings module_id для активной вкладки сайдбара."""
    mod_id = get_module_id_for_sidebar_index(index)
    desc = MODULES_BY_ID.get(mod_id)
    return desc.settings_tab_id if (desc and desc.settings_tab_id) else "general"


def register_settings_tab_factory(
    module_or_index: int | str,
    factory: Callable[[], BaseSettingsTab],
) -> None:
    """Зарегистрировать фабрику вкладки настроек по module_id или индексу."""
    if isinstance(module_or_index, int):
        if 0 <= module_or_index < len(SETTINGS_TAB_ORDER):
            module_id = SETTINGS_TAB_ORDER[module_or_index]
        else:
            raise IndexError(f"Settings tab index out of range: {module_or_index}")
    else:
        module_id = module_or_index
    _settings_tab_factories[module_id] = factory


def get_settings_tab_factories() -> Dict[str, Callable[[], BaseSettingsTab]]:
    """Вернуть копию зарегистрированных фабрик вкладок настроек."""
    return dict(_settings_tab_factories)


def register_extension_widget(
    slot_id: str,
    factory: Callable[[Optional[QWidget]], QWidget],
) -> None:
    """Зарегистрировать фабрику виджета-расширения для слота (без прямого импорта модулей)."""
    _extension_widget_factories[slot_id] = factory


def create_extension_widget(
    slot_id: str,
    parent: Optional[QWidget] = None,
) -> Optional[QWidget]:
    """Создать виджет-расширение по slot_id, если фабрика зарегистрирована."""
    factory = _extension_widget_factories.get(slot_id)
    if factory is None:
        return None
    return factory(parent)


__all__ = [
    "ModuleDescriptor",
    "MODULE_REGISTRY",
    "MODULES_BY_ID",
    "SIDEBAR_MODULES",
    "HOME_MODULES",
    "SETTINGS_TAB_ORDER",
    "SETTINGS_MODULES",
    "is_module_enabled",
    "get_active_sidebar_modules",
    "get_active_home_modules",
    "get_module_descriptor",
    "get_settings_tab_id",
    "get_module_id_for_sidebar_index",
    "get_settings_index",
    "get_settings_module_id_for_sidebar_index",
    "register_settings_tab_factory",
    "get_settings_tab_factories",
    "register_extension_widget",
    "create_extension_widget",
    "resolve_resource_path",
]
