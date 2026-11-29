"""
Re-export shim: конфигурация перенесена в core.config_schema.
"""
from core.config_schema import (  # noqa: F401
    AppConfig,
    AudioConfig,
    DimmerConfig,
    DisplayConfig,
    LayoutConfig,
    MediaConfig,
    MediaServiceConfig,
    PeripheralsConfig,
    StealthConfig,
    TelemetryCardConfig,
    TelemetryConfig,
    TrackedAppConfig,
    _resolve_config_path,
    load_config,
    save_config,
)

__all__ = [
    "DisplayConfig",
    "LayoutConfig",
    "StealthConfig",
    "DimmerConfig",
    "TrackedAppConfig",
    "MediaServiceConfig",
    "MediaConfig",
    "TelemetryCardConfig",
    "TelemetryConfig",
    "AudioConfig",
    "PeripheralsConfig",
    "AppConfig",
    "_resolve_config_path",
    "load_config",
    "save_config",
]
