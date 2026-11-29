"""
Подсистема настроек и конфигурации DuckDock.
"""
from core.config_schema import (
    AppConfig,
    DimmerConfig,
    DisplayConfig,
    LayoutConfig,
    StealthConfig,
    TrackedAppConfig,
    load_config,
    save_config,
)

__all__ = [
    "AppConfig",
    "DisplayConfig",
    "LayoutConfig",
    "StealthConfig",
    "DimmerConfig",
    "TrackedAppConfig",
    "load_config",
    "save_config",
]
