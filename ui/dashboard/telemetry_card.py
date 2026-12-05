"""
Карточка TelemetryPeripheralsCard для DuckMain Dashboard.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.i18n import t
from ui.dashboard.styles import CATEGORY_ICONS, set_widget_state


class TelemetryPeripheralsCard(QFrame):
    """Правая нижняя карточка Dashboard (~45%): температуры CPU/GPU и заряд периферии."""

    open_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_telemetry_card")
        self.setProperty("dashboardCard", "true")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._cpu_temp: Optional[float] = None
        self._gpu_temp: Optional[float] = None
        self._devices: List[Dict[str, Any]] = []
        self._press_pos: Optional[QPointF] = None

        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.lbl_title = QLabel(self)
        self.lbl_title.setProperty("dashboardTitle", "true")
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        header.addWidget(self.lbl_title)

        header.addStretch(1)

        self.btn_open_sensors = QPushButton(self)
        self.btn_open_sensors.setProperty("dashHeaderBtn", "true")
        self.btn_open_sensors.setFocusPolicy(Qt.NoFocus)
        self.btn_open_sensors.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_open_sensors.clicked.connect(self.open_requested.emit)
        header.addWidget(self.btn_open_sensors)

        root.addLayout(header)

        # Строка температур CPU и GPU
        temps_row = QHBoxLayout()
        temps_row.setContentsMargins(0, 0, 0, 0)
        temps_row.setSpacing(10)

        self.cpu_pill, self.lbl_cpu_caption, self.lbl_cpu_val = self._create_temp_pill()
        self.gpu_pill, self.lbl_gpu_caption, self.lbl_gpu_val = self._create_temp_pill()
        temps_row.addWidget(self.cpu_pill, stretch=1)
        temps_row.addWidget(self.gpu_pill, stretch=1)

        root.addLayout(temps_row)

        # Список периферийных устройств (до 2 строк/чипов)
        self.periph_container = QVBoxLayout()
        self.periph_container.setContentsMargins(0, 0, 0, 0)
        self.periph_container.setSpacing(6)

        self.lbl_periph_empty = QLabel(self)
        self.lbl_periph_empty.setProperty("dashboardSubtitle", "true")
        self.lbl_periph_empty.setFocusPolicy(Qt.NoFocus)
        self.periph_container.addWidget(self.lbl_periph_empty)

        self._periph_labels: List[QLabel] = []
        for _ in range(2):
            lbl = QLabel(self)
            lbl.setProperty("periphItem", "true")
            lbl.setProperty("low", "false")
            lbl.setFocusPolicy(Qt.NoFocus)
            lbl.hide()
            self._periph_labels.append(lbl)
            self.periph_container.addWidget(lbl)

        root.addLayout(self.periph_container, stretch=1)

    def _create_temp_pill(self) -> Tuple[QFrame, QLabel, QLabel]:
        pill = QFrame(self)
        pill.setProperty("tempPill", "true")
        pill.setFocusPolicy(Qt.NoFocus)

        lay = QHBoxLayout(pill)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(6)

        cap = QLabel(pill)
        cap.setProperty("dashboardSubtitle", "true")
        cap.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(cap)

        lay.addStretch(1)

        val = QLabel(pill)
        val.setProperty("tempValue", "true")
        val.setProperty("state", "ok")
        val.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(val)

        return pill, cap, val

    def update_sensors(self, data: dict) -> None:
        if not isinstance(data, dict):
            return
        self._cpu_temp = self._parse_temp(data.get("cpu_temp"))
        self._gpu_temp = self._parse_temp(data.get("gpu_temp"))
        self._render_temps()

    def update_peripherals(self, devices: list) -> None:
        if not isinstance(devices, list):
            return
        self._devices = [d for d in devices if isinstance(d, dict)]
        self._render_peripherals()

    @staticmethod
    def _parse_temp(val: Any) -> Optional[float]:
        if val is None:
            return None
        try:
            f = float(val)
            return f if f > 0 else None
        except (TypeError, ValueError):
            return None

    def _render_temps(self) -> None:
        for lbl, val in ((self.lbl_cpu_val, self._cpu_temp), (self.lbl_gpu_val, self._gpu_temp)):
            if val is None:
                lbl.setText(t("duckmain.dashboard.temp_na"))
                set_widget_state(lbl, "state", "ok")
            else:
                iv = int(round(val))
                lbl.setText(f"{iv}°C")
                state = "error" if iv >= 80 else ("warn" if iv >= 68 else "ok")
                set_widget_state(lbl, "state", state)

    def _render_peripherals(self) -> None:
        connected = [d for d in self._devices if d.get("is_connected", True)]
        visible = (connected or self._devices)[:2]

        if not visible:
            self.lbl_periph_empty.show()
            for lbl in self._periph_labels:
                lbl.hide()
            return

        self.lbl_periph_empty.hide()
        for idx, lbl in enumerate(self._periph_labels):
            if idx >= len(visible):
                lbl.hide()
                continue
            d = visible[idx]
            cat = str(d.get("category") or "other")
            icon = CATEGORY_ICONS.get(cat, "🔋")
            name = str(d.get("alias") or d.get("name") or cat).strip()
            if len(name) > 20:
                name = f"{name[:18]}…"
            pct = d.get("battery_percent")
            pct_str = f"{int(pct)}%" if pct is not None else "--%"
            charging = " ⚡" if d.get("is_charging") else ""
            is_low = bool(d.get("is_low_battery") or (isinstance(pct, (int, float)) and pct <= 15))
            lbl.setText(f"{icon}  {name}  •  {pct_str}{charging}")
            set_widget_state(lbl, "low", "true" if is_low else "false")
            lbl.show()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press_pos = QPointF(event.globalPosition())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            delta = event.globalPosition() - self._press_pos
            self._press_pos = None
            if abs(delta.x()) < 16 and abs(delta.y()) < 16:
                self.open_requested.emit()
        super().mouseReleaseEvent(event)

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t("duckmain.dashboard.telemetry_title"))
        self.btn_open_sensors.setText(f"{t('duckmain.dashboard.telemetry_open')} ›")
        self.lbl_cpu_caption.setText(t("duckmain.dashboard.cpu_label"))
        self.lbl_gpu_caption.setText(t("duckmain.dashboard.gpu_label"))
        self.lbl_periph_empty.setText(t("duckmain.dashboard.no_peripherals"))
        self._render_temps()
        self._render_peripherals()
