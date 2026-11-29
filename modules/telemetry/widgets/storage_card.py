"""
NOC-карточка NVMe накопителя (StorageCard) для дашборда телеметрии.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from core.i18n import t
from core.theme import ACCENT_CYAN, STATUS_WARNING, TEXT_PRIMARY_HIGH
from core.widgets.sparkline import SparklineWidget
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.widgets.formatters import _format_temp, _temp_color_hex


class StorageCard(QFrame):
    """Карточка NVMe Storage с температурой, активностью и спарклайном."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "noc-card")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._has_storage_name = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_storage_title = QLabel(t("telemetry.cards.storage"), self)
        self.lbl_storage_title.setProperty("class", "noc-card-title")
        self.lbl_storage_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_storage_title)
        t_row.addStretch()

        self.lbl_storage_temp = QLabel(t("telemetry.labels.storage_temp_placeholder"), self)
        self.lbl_storage_temp.setStyleSheet(f"color: {ACCENT_CYAN}; font-weight: 700; font-size: 11px;")
        self.lbl_storage_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_storage_temp)
        layout.addLayout(t_row)

        self.val_storage_name = QLabel(t("telemetry.labels.storage_placeholder"), self)
        self.val_storage_name.setProperty("class", "noc-card-val-big")
        self.val_storage_name.setStyleSheet(f"font-size: 14px; color: {TEXT_PRIMARY_HIGH};")
        self.val_storage_name.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_storage_name)

        act_row = QHBoxLayout()
        self.lbl_storage_act_key = QLabel(t("telemetry.labels.activity"), self)
        self.lbl_storage_act_key.setProperty("class", "hero-chip-key")
        self.val_storage_act = QLabel("0%", self)
        self.val_storage_act.setProperty("class", "hero-chip-val")
        act_row.addWidget(self.lbl_storage_act_key)
        act_row.addStretch()
        act_row.addWidget(self.val_storage_act)
        layout.addLayout(act_row)

        self.bar_storage = QProgressBar(self)
        self.bar_storage.setProperty("class", "noc-progress")
        self.bar_storage.setRange(0, 100)
        self.bar_storage.setValue(0)
        self.bar_storage.setTextVisible(False)
        self.bar_storage.setFixedHeight(5)
        self.bar_storage.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.bar_storage)

        self.spark_storage = SparklineWidget(
            parent=self,
            maxlen=60,
            min_val=20.0,
            max_val=80.0,
            fixed_color=STATUS_WARNING,
            line_width=1.5,
            fill_opacity=0.2,
            show_beacon=False,
            show_grid=False,
            auto_scale=False,
        )
        self.spark_storage.setMinimumHeight(38)
        layout.addWidget(self.spark_storage)

        self.lbl_storage_sub = QLabel(t("telemetry.labels.pcie_direct_io"), self)
        self.lbl_storage_sub.setProperty("class", "noc-card-subtext")
        self.lbl_storage_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_storage_sub)

    def update_snapshot(
        self,
        snapshot: TelemetrySnapshot,
        unit: str = "C",
        warn_temp: Optional[int] = None,
        crit_temp: Optional[int] = None,
    ) -> None:
        if snapshot.storage_name:
            self._has_storage_name = True
            self.val_storage_name.setText(snapshot.storage_name[:24])
        if snapshot.storage_temp > 0:
            self.lbl_storage_temp.setText(_format_temp(snapshot.storage_temp, unit=unit, decimals=0))
            self.lbl_storage_temp.setStyleSheet(
                f"color: {_temp_color_hex(snapshot.storage_temp, warn_temp, crit_temp)};"
            )
            self.spark_storage.add_value(snapshot.storage_temp)
        else:
            self.lbl_storage_temp.setText(f"--°{unit}")
        st_act = int(min(100.0, max(0.0, snapshot.storage_activity)))
        self.val_storage_act.setText(f"{st_act}%")
        self.bar_storage.setValue(st_act)

    def retranslate_ui(self, has_snapshot: bool = False) -> None:
        self.lbl_storage_title.setText(t("telemetry.cards.storage"))
        self.lbl_storage_act_key.setText(t("telemetry.labels.activity"))
        self.lbl_storage_sub.setText(t("telemetry.labels.pcie_direct_io"))
        if not has_snapshot and not self._has_storage_name:
            self.val_storage_name.setText(t("telemetry.labels.storage_placeholder"))
