"""Компактная полоса мини-бейджей заряда периферии для DeckRightSection и TouchBar."""
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from core.event_bus import bus
from core.theme import BORDER_SURFACE_2, RADIUS_SM, SURFACE_1_PANEL
from core.ui_base import TouchModuleView
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.widgets.helpers import (
    get_battery_color,
    get_category_icon,
    parse_devices_payload,
)


class BatteryBadgeStrip(TouchModuleView):
    """
    Компактная полоса бейджей активных беспроводных устройств (до 3-4 штук).
    Скрывает отключенные/спящие устройства. Инвариант: Qt.NoFocus.
    """

    def __init__(self, max_items: int = 3, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("battery_badge_strip")
        self._max_items = max(1, int(max_items))
        self._devices: List[PeripheralBatteryInfo] = []
        self._bus_connected = False

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

        bus.peripherals_updated.connect(self._on_peripherals_updated)
        self._bus_connected = True
        self.setVisible(False)

    def _on_peripherals_updated(self, raw_items: list) -> None:
        self.update_devices(parse_devices_payload(raw_items))

    def update_devices(self, devices: List[PeripheralBatteryInfo]) -> None:
        """Обновляет список отображаемых бейджей."""
        self._devices = list(devices)
        self._render()

    def _clear(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _render(self) -> None:
        self._clear()
        active = [d for d in self._devices if d.is_connected and d.battery_percent is not None]
        if not active:
            self.setVisible(False)
            return

        self.setVisible(True)
        for dev in active[: self._max_items]:
            icon = get_category_icon(dev.category)
            color = get_battery_color(dev.battery_percent, is_connected=True, is_charging=dev.is_charging)
            bolt = "⚡" if dev.is_charging else ""
            badge = QLabel(f"{icon} {bolt}{dev.battery_percent}%", self)
            badge.setFocusPolicy(Qt.NoFocus)
            badge.setStyleSheet(
                f"background-color: {SURFACE_1_PANEL}; color: {color}; border: 1px solid {BORDER_SURFACE_2}; "
                f"border-radius: {RADIUS_SM}px; padding: 2px 6px; font-size: 11px; font-weight: 600;"
            )
            self._layout.addWidget(badge)
        self._layout.addStretch()

    def retranslate_ui(self) -> None:
        self._render()

    def cleanup(self) -> None:
        if self._bus_connected:
            try:
                bus.peripherals_updated.disconnect(self._on_peripherals_updated)
            except Exception:
                pass
            self._bus_connected = False
        super().cleanup()
