"""Расширенная секция беспроводной периферии для SensorsView."""
from datetime import datetime
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    BORDER_HOVER,
    BORDER_SURFACE_1,
    RADIUS_MD,
    RADIUS_SM,
    SURFACE_1_PANEL,
    SURFACE_2_CARD,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
    TOUCH_MIN_SIZE,
)
from core.ui_base import TouchModuleView
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.widgets.helpers import (
    get_battery_color,
    get_category_icon,
    parse_devices_payload,
)


class PeripheralsSensorsWidget(TouchModuleView):
    """
    Расширенная панель заряда периферии для SensorsView.
    Отображает активные и спящие устройства, источник данных, время обновления и кнопку опроса.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("peripherals_sensors_panel")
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

        self.frame = QFrame(self)
        self.frame.setFocusPolicy(Qt.NoFocus)
        self.frame.setStyleSheet(
            f"QFrame {{ background-color: {SURFACE_1_PANEL}; border: 1px solid {BORDER_SURFACE_1}; border-radius: {RADIUS_MD}px; }}"
        )
        root = QVBoxLayout(self.frame)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)

        self.lbl_title = QLabel(self.frame)
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        self.lbl_title.setStyleSheet(f"color: {TEXT_PRIMARY_HIGH}; font-size: 12px; font-weight: 700; border: none;")
        header.addWidget(self.lbl_title)

        header.addStretch()

        self.btn_refresh = QPushButton(self.frame)
        self.btn_refresh.setFocusPolicy(Qt.NoFocus)
        self.btn_refresh.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_refresh.setStyleSheet(
            f"QPushButton {{ background-color: {SURFACE_2_CARD}; color: {ACCENT_CYAN}; border: 1px solid {BORDER_HOVER}; "
            f"border-radius: {RADIUS_SM}px; padding: 3px 12px; font-size: 11px; font-weight: 600; "
            f"min-width: {TOUCH_MIN_SIZE}px; min-height: {TOUCH_MIN_SIZE}px; }}"
            f"QPushButton:pressed {{ background-color: {ACCENT_BLUE}; color: #ffffff; }}"
        )
        self.btn_refresh.clicked.connect(lambda: bus.peripherals_refresh_requested.emit())
        header.addWidget(self.btn_refresh)
        root.addLayout(header)

        self.devices_layout = QHBoxLayout()
        self.devices_layout.setSpacing(8)
        root.addLayout(self.devices_layout)

        self.lbl_empty = QLabel(self.frame)
        self.lbl_empty.setFocusPolicy(Qt.NoFocus)
        self.lbl_empty.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE}; font-size: 11px; border: none;")
        root.addWidget(self.lbl_empty)

        outer.addWidget(self.frame)

    def _on_peripherals_updated(self, raw_items: list) -> None:
        self.update_devices(parse_devices_payload(raw_items))

    def update_devices(self, devices: List[PeripheralBatteryInfo]) -> None:
        """Обновляет список карточек устройств."""
        self._devices = list(devices)
        self._render_devices()

    def _clear_devices(self) -> None:
        while self.devices_layout.count():
            item = self.devices_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _render_devices(self) -> None:
        self._clear_devices()
        if not self._devices:
            self.lbl_empty.setVisible(True)
            return

        self.lbl_empty.setVisible(False)
        for dev in self._devices[:5]:
            card = QFrame(self.frame)
            card.setFocusPolicy(Qt.NoFocus)
            border_color = BORDER_SURFACE_1 if dev.is_connected else BORDER_HOVER
            card.setStyleSheet(
                f"QFrame {{ background-color: {SURFACE_2_CARD}; border: 1px solid {border_color}; border-radius: {RADIUS_SM}px; }}"
            )
            col = QVBoxLayout(card)
            col.setContentsMargins(8, 6, 8, 6)
            col.setSpacing(2)

            top = QHBoxLayout()
            top.setSpacing(6)
            lbl_icon = QLabel(get_category_icon(dev.category), card)
            lbl_icon.setFocusPolicy(Qt.NoFocus)
            lbl_icon.setStyleSheet("font-size: 13px; border: none;")
            top.addWidget(lbl_icon)

            lbl_name = QLabel(dev.display_name, card)
            lbl_name.setFocusPolicy(Qt.NoFocus)
            name_color = TEXT_PRIMARY_HIGH if dev.is_connected else TEXT_SECONDARY_MED
            lbl_name.setStyleSheet(f"color: {name_color}; font-size: 11px; font-weight: 700; border: none;")
            top.addWidget(lbl_name)
            top.addStretch()

            pct_str = f"{dev.battery_percent}%" if dev.battery_percent is not None else t("peripherals.status.unknown")
            color = get_battery_color(dev.battery_percent, is_connected=dev.is_connected, is_charging=dev.is_charging)
            lbl_pct = QLabel(pct_str, card)
            lbl_pct.setFocusPolicy(Qt.NoFocus)
            lbl_pct.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 700; border: none;")
            top.addWidget(lbl_pct)
            col.addLayout(top)

            meta = QHBoxLayout()
            meta.setSpacing(6)
            src_label = t(f"peripherals.source.{dev.source}")
            time_str = (
                datetime.fromtimestamp(dev.last_seen_ts).strftime("%H:%M")
                if dev.last_seen_ts > 0
                else "--:--"
            )
            if not dev.is_connected:
                status_text = f"{t('peripherals.status.sleep')} · {src_label} · {time_str}"
            elif dev.is_charging:
                status_text = f"{t('peripherals.status.charging')} · {src_label} · {time_str}"
            else:
                status_text = f"{src_label} · {t('peripherals.updated_at', time=time_str)}"

            lbl_meta = QLabel(status_text, card)
            lbl_meta.setFocusPolicy(Qt.NoFocus)
            lbl_meta.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE}; font-size: 10px; border: none;")
            meta.addWidget(lbl_meta)
            col.addLayout(meta)

            self.devices_layout.addWidget(card, 1)

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t("peripherals.title"))
        self.btn_refresh.setText(t("peripherals.refresh_btn"))
        self.lbl_empty.setText(t("peripherals.empty"))
        self._render_devices()

    def cleanup(self) -> None:
        if self._bus_connected:
            try:
                bus.peripherals_updated.disconnect(self._on_peripherals_updated)
            except Exception:
                pass
            self._bus_connected = False
        super().cleanup()
