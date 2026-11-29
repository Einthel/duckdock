"""
Единый реестр модулей DuckDock (module_id), вкладок сайдбара,
вкладок SettingsCenterWindow и слотов расширений (Extension Slots).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

from PySide6.QtWidgets import QWidget

from core.settings_base import BaseSettingsTab


@dataclass(frozen=True)
class ModuleDescriptor:
    """Декларативное описание модуля в оболочке DuckDock."""

    module_id: str
    icon: str
    sidebar_title_key: str
    settings_title_key: str
    sidebar_index: Optional[int] = None
    settings_tab_id: Optional[str] = None


MODULE_REGISTRY: Tuple[ModuleDescriptor, ...] = (
    ModuleDescriptor(
        module_id="media",
        icon="▶",
        sidebar_title_key="sidebar.tabs.media",
        settings_title_key="settings.center.tabs.media",
        sidebar_index=0,
        settings_tab_id="media",
    ),
    ModuleDescriptor(
        module_id="telemetry",
        icon="⚡",
        sidebar_title_key="sidebar.tabs.sensors",
        settings_title_key="settings.center.tabs.telemetry",
        sidebar_index=1,
        settings_tab_id="telemetry",
    ),
    ModuleDescriptor(
        module_id="deck",
        icon="🎛",
        sidebar_title_key="sidebar.tabs.deck",
        settings_title_key="settings.center.tabs.deck",
        sidebar_index=2,
        settings_tab_id="deck",
    ),
    ModuleDescriptor(
        module_id="audio",
        icon="🔊",
        sidebar_title_key="sidebar.tabs.audio",
        settings_title_key="settings.center.tabs.audio",
        sidebar_index=3,
        settings_tab_id="audio",
    ),
    ModuleDescriptor(
        module_id="showcase",
        icon="📊",
        sidebar_title_key="sidebar.tabs.showcase",
        settings_title_key="settings.center.tabs.general",
        sidebar_index=4,
        settings_tab_id="general",
    ),
    ModuleDescriptor(
        module_id="general",
        icon="⚙",
        sidebar_title_key="sidebar.tabs.settings",
        settings_title_key="settings.center.tabs.general",
        sidebar_index=None,
        settings_tab_id="general",
    ),
    ModuleDescriptor(
        module_id="peripherals",
        icon="🔋",
        sidebar_title_key="settings.center.tabs.peripherals",
        settings_title_key="settings.center.tabs.peripherals",
        sidebar_index=None,
        settings_tab_id="peripherals",
    ),
)

MODULES_BY_ID: Dict[str, ModuleDescriptor] = {m.module_id: m for m in MODULE_REGISTRY}

SIDEBAR_MODULES: Tuple[ModuleDescriptor, ...] = tuple(
    sorted(
        (m for m in MODULE_REGISTRY if m.sidebar_index is not None),
        key=lambda m: int(m.sidebar_index),  # type: ignore[arg-type]
    )
)

SETTINGS_TAB_ORDER: Tuple[str, ...] = (
    "media",
    "telemetry",
    "deck",
    "audio",
    "general",
    "peripherals",
)

SETTINGS_MODULES: Tuple[ModuleDescriptor, ...] = tuple(
    MODULES_BY_ID[mid] for mid in SETTINGS_TAB_ORDER
)

_SETTINGS_INDEX_BY_ID: Dict[str, int] = {
    mid: idx for idx, mid in enumerate(SETTINGS_TAB_ORDER)
}

_settings_tab_factories: Dict[str, Callable[[], BaseSettingsTab]] = {}
_extension_widget_factories: Dict[str, Callable[[Optional[QWidget]], QWidget]] = {}


def get_module_id_for_sidebar_index(index: int) -> str:
    """Вернуть module_id для индекса вкладки 7\" сайдбара (или 'general' для динамических)."""
    for desc in SIDEBAR_MODULES:
        if desc.sidebar_index == index:
            return desc.module_id
    return "general"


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
    "SETTINGS_TAB_ORDER",
    "SETTINGS_MODULES",
    "get_module_id_for_sidebar_index",
    "get_settings_index",
    "get_settings_module_id_for_sidebar_index",
    "register_settings_tab_factory",
    "get_settings_tab_factories",
    "register_extension_widget",
    "create_extension_widget",
]
