"""
NOC-карточка оперативной памяти (RamCard) для дашборда телеметрии.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from core.i18n import t
from core.theme import STATUS_SUCCESS_ALT
from core.widgets.sparkline import SparklineWidget
from modules.telemetry.models import TelemetrySnapshot


class RamCard(QFrame):
    """Карточка DDR5 RAM с объемом, процентом использования и спарклайном."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "noc-card")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_ram_title = QLabel(t("telemetry.cards.ram"), self)
        self.lbl_ram_title.setProperty("class", "noc-card-title")
        self.lbl_ram_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_ram_title)
        t_row.addStretch()

        self.lbl_ram_pct = QLabel("0%", self)
        self.lbl_ram_pct.setStyleSheet(f"color: {STATUS_SUCCESS_ALT}; font-weight: 700; font-size: 11px;")
        self.lbl_ram_pct.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_ram_pct)
        layout.addLayout(t_row)

        self.val_ram_gb = QLabel(f"-- / -- {t('telemetry.labels.unit_gb')}", self)
        self.val_ram_gb.setProperty("class", "noc-card-val-big")
        self.val_ram_gb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_ram_gb)

        self.bar_ram = QProgressBar(self)
        self.bar_ram.setProperty("class", "noc-progress noc-progress-ram")
        self.bar_ram.setRange(0, 100)
        self.bar_ram.setValue(0)
        self.bar_ram.setTextVisible(False)
        self.bar_ram.setFixedHeight(5)
        self.bar_ram.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.bar_ram)

        self.spark_ram = SparklineWidget(
            parent=self,
            maxlen=60,
            min_val=0.0,
            max_val=100.0,
            fixed_color=STATUS_SUCCESS_ALT,
            line_width=1.5,
            fill_opacity=0.2,
            show_beacon=False,
            show_grid=False,
            auto_scale=False,
        )
        self.spark_ram.setMinimumHeight(38)
        layout.addWidget(self.spark_ram)

        self.lbl_ram_sub = QLabel(t("telemetry.labels.high_speed_channel"), self)
        self.lbl_ram_sub.setProperty("class", "noc-card-subtext")
        self.lbl_ram_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_ram_sub)

    def update_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        if snapshot.ram_total_gb > 0:
            self.val_ram_gb.setText(
                t("telemetry.labels.ram_gb", used=f"{snapshot.ram_used_gb:.1f}", total=f"{snapshot.ram_total_gb:.1f}")
            )
        else:
            self.val_ram_gb.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
        ram_pct = int(min(100.0, max(0.0, snapshot.ram_load_pct)))
        self.lbl_ram_pct.setText(f"{ram_pct}%")
        self.bar_ram.setValue(ram_pct)
        self.spark_ram.add_value(snapshot.ram_load_pct)

    def retranslate_ui(self, has_snapshot: bool = False) -> None:
        self.lbl_ram_title.setText(t("telemetry.cards.ram"))
        self.lbl_ram_sub.setText(t("telemetry.labels.high_speed_channel"))
        if not has_snapshot:
            self.val_ram_gb.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
