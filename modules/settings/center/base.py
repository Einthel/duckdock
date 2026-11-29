"""
Re-export shim: базовые контракты вкладок перенесены в core.settings_base.
"""
from core.settings_base import (  # noqa: F401
    BaseSettingsTab,
    NoWheelEventFilter,
    PlaceholderSettingsTab,
    disable_wheel_on_inputs,
)

__all__ = [
    "BaseSettingsTab",
    "PlaceholderSettingsTab",
    "NoWheelEventFilter",
    "disable_wheel_on_inputs",
]
