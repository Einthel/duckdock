"""Компактная обзорная карточка беспроводной периферии для ShowcaseView."""
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_CYAN,
    BORDER_SURFACE_2,
    RADIUS_MD,
    SURFACE_1_PANEL,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
)
from core.ui_base import TouchModuleView
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.widgets.helpers import (
    get_battery_color,
    get_category_icon,
    parse_devices_payload,
)


class PeripheralsShowcaseCard(TouchModuleView):
    """
    Компактная карточка активных беспроводных устройств для первой страницы (ShowcaseView).
    Показывает только подключенные устройства (is_connected=True).
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("peripherals_showcase_card")
        self._devices: List[PeripheralBatteryInfo] = []
        self._bus_connected = False

        self._init_ui()
        bus.peripherals_updated.connect(self._on_peripherals_updated)
        self._bus_connected = True
        self.retranslate_ui()

    def _init_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.card = QFrame(self)
        self.card.setProperty("class", "diag-card")
        self.card.setFocusPolicy(Qt.NoFocus)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(6)

        self.lbl_title = QLabel(self.card)
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        self.lbl_title.setStyleSheet(f"color: {ACCENT_CYAN}; font-weight: bold; font-size: 13px;")
        card_layout.addWidget(self.lbl_title)

        self.items_layout = QHBoxLayout()
        self.items_layout.setSpacing(10)
        card_layout.addLayout(self.items_layout)

        self.lbl_empty = QLabel(self.card)
        self.lbl_empty.setFocusPolicy(Qt.NoFocus)
        self.lbl_empty.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE}; font-size: 12px;")
        card_layout.addWidget(self.lbl_empty)

        outer.addWidget(self.card)

    def _on_peripherals_updated(self, raw_items: list) -> None:
        self.update_devices(parse_devices_payload(raw_items))

    def update_devices(self, devices: List[PeripheralBatteryInfo]) -> None:
        """Обновляет отображение активных устройств."""
        self._devices = list(devices)
        self._render_devices()

    def _clear_items(self) -> None:
        while self.items_layout.count():
            item = self.items_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _render_devices(self) -> None:
        self._clear_items()
        active = [d for d in self._devices if d.is_connected]
        if not active:
            self.lbl_empty.setVisible(True)
            return

        self.lbl_empty.setVisible(False)
        for dev in active[:4]:
            pill = QFrame(self.card)
            pill.setFocusPolicy(Qt.NoFocus)
            pill.setStyleSheet(
                f"background-color: {SURFACE_1_PANEL}; border: 1px solid {BORDER_SURFACE_2}; border-radius: {RADIUS_MD}px; padding: 4px 8px;"
            )
            pill_layout = QHBoxLayout(pill)
            pill_layout.setContentsMargins(6, 4, 6, 4)
            pill_layout.setSpacing(6)

            lbl_icon = QLabel(get_category_icon(dev.category), pill)
            lbl_icon.setFocusPolicy(Qt.NoFocus)
            lbl_icon.setStyleSheet("font-size: 14px; border: none; background: transparent;")
            pill_layout.addWidget(lbl_icon)

            lbl_name = QLabel(dev.display_name, pill)
            lbl_name.setFocusPolicy(Qt.NoFocus)
            lbl_name.setStyleSheet(f"color: {TEXT_PRIMARY_HIGH}; font-size: 12px; font-weight: 600; border: none; background: transparent;")
            pill_layout.addWidget(lbl_name)

            pct_text = f"{dev.battery_percent}%" if dev.battery_percent is not None else t("peripherals.status.unknown")
            if dev.is_charging:
                pct_text = f"⚡ {pct_text}"
            color = get_battery_color(dev.battery_percent, is_connected=True, is_charging=dev.is_charging)
            lbl_pct = QLabel(pct_text, pill)
            lbl_pct.setFocusPolicy(Qt.NoFocus)
            lbl_pct.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 700; border: none; background: transparent;")
            pill_layout.addWidget(lbl_pct)

            self.items_layout.addWidget(pill)

        self.items_layout.addStretch()

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t("peripherals.title"))
        self.lbl_empty.setText(t("peripherals.empty_active"))
        self._render_devices()

    def cleanup(self) -> None:
        if self._bus_connected:
            try:
                bus.peripherals_updated.disconnect(self._on_peripherals_updated)
            except Exception:
                pass
            self._bus_connected = False
        super().cleanup()
