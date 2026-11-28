"""
Пакет Единого центра настроек DuckDock (SettingsCenter).
"""
from modules.settings.center.base import BaseSettingsTab, PlaceholderSettingsTab
from modules.settings.center.manager import SettingsCenterManager
from modules.settings.center.window import SettingsCenterWindow

__all__ = [
    "BaseSettingsTab",
    "PlaceholderSettingsTab",
    "SettingsCenterWindow",
    "SettingsCenterManager",
]
