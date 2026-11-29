"""Модуль мониторинга заряда беспроводной периферии (modules/peripherals)."""
from modules.peripherals.models import (
    BatterySource,
    DeviceCategory,
    PeripheralBatteryInfo,
    PeripheralsConfig,
    PeripheralsSnapshot,
)
from core.module_registry import register_extension_widget
from modules.peripherals.service import PeripheralsService


def _create_peripherals_sensors_widget(parent=None):
    from modules.peripherals.widgets.battery_panel import PeripheralsSensorsWidget

    return PeripheralsSensorsWidget(parent)


def _create_battery_badge_strip(parent=None):
    from modules.peripherals.widgets.battery_badge_strip import BatteryBadgeStrip

    return BatteryBadgeStrip(parent=parent)


register_extension_widget("telemetry.peripherals_panel", _create_peripherals_sensors_widget)
register_extension_widget("deck.battery_strip", _create_battery_badge_strip)

__all__ = [
    "BatterySource",
    "DeviceCategory",
    "PeripheralBatteryInfo",
    "PeripheralsConfig",
    "PeripheralsSnapshot",
    "PeripheralsService",
]
