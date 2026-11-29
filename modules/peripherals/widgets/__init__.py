"""Переиспользуемые UI-виджеты модуля беспроводной периферии."""
from modules.peripherals.widgets.battery_badge_strip import BatteryBadgeStrip
from modules.peripherals.widgets.battery_card import PeripheralsShowcaseCard
from modules.peripherals.widgets.battery_panel import PeripheralsSensorsWidget

__all__ = [
    "BatteryBadgeStrip",
    "PeripheralsSensorsWidget",
    "PeripheralsShowcaseCard",
]
