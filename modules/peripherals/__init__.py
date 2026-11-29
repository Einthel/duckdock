"""Модуль мониторинга заряда беспроводной периферии (modules/peripherals)."""
from modules.peripherals.models import (
    BatterySource,
    DeviceCategory,
    PeripheralBatteryInfo,
    PeripheralsConfig,
    PeripheralsSnapshot,
)
from modules.peripherals.service import PeripheralsService

__all__ = [
    "BatterySource",
    "DeviceCategory",
    "PeripheralBatteryInfo",
    "PeripheralsConfig",
    "PeripheralsSnapshot",
    "PeripheralsService",
]
