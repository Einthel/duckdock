"""Общие визуальные хелперы для виджетов заряда периферии."""
from typing import List, Optional

from modules.peripherals.models import DeviceCategory, PeripheralBatteryInfo

CATEGORY_ICONS: dict[DeviceCategory, str] = {
    "mouse": "🖱",
    "keyboard": "⌨",
    "headset": "🎧",
    "gamepad": "🎮",
    "other": "🔋",
}


def get_category_icon(category: str) -> str:
    """Возвращает иконку для категории устройства."""
    return CATEGORY_ICONS.get(category, "🔋")  # type: ignore[arg-type]


def get_battery_color(percent: Optional[int], is_connected: bool = True, is_charging: bool = False) -> str:
    """Возвращает HEX-цвет индикатора заряда."""
    if not is_connected:
        return "#64748b"
    if is_charging:
        return "#38bdf8"
    if percent is None:
        return "#94a3b8"
    if percent > 40:
        return "#4ade80"
    if percent > 15:
        return "#fbbf24"
    return "#f87171"


def parse_devices_payload(raw_items: list) -> List[PeripheralBatteryInfo]:
    """Безопасно преобразует список словарей из EventBus в модели PeripheralBatteryInfo."""
    devices: List[PeripheralBatteryInfo] = []
    for item in raw_items or []:
        if isinstance(item, PeripheralBatteryInfo):
            devices.append(item)
        elif isinstance(item, dict):
            try:
                devices.append(PeripheralBatteryInfo.model_validate(item))
            except Exception:
                continue
    return devices
