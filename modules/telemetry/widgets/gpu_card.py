"""
Hero-карточка видеокарты (GpuMasterCard) для дашборда телеметрии.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from core.i18n import t
from core.theme import ACCENT_PURPLE, FONT_FAMILY_MONO, STATUS_DANGER, STATUS_WARNING, TEXT_MUTED_SUBTLE
from core.widgets.sparkline import SparklineWidget
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.widgets.formatters import _format_temp, _temp_color_hex


class GpuMasterCard(QFrame):
    """Hero-карточка GPU Master с температурой, hotspot, VRAM, кулером, питанием и спарклайном."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "hero-card")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        self.lbl_gpu_tag = QLabel(t("telemetry.cards.gpu_master"), self)
        self.lbl_gpu_tag.setProperty("class", "hero-tag")
        self.lbl_gpu_tag.setStyleSheet(f"color: {ACCENT_PURPLE};")
        self.lbl_gpu_tag.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_gpu_tag)

        self.lbl_gpu_name = QLabel(t("telemetry.labels.discrete_gpu"), self)
        self.lbl_gpu_name.setProperty("class", "hero-title")
        self.lbl_gpu_name.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_gpu_name)
        top_row.addStretch()

        self.lbl_gpu_power_badge = QLabel(f"-- {t('telemetry.labels.unit_w')}", self)
        self.lbl_gpu_power_badge.setStyleSheet(
            f"color: {STATUS_WARNING}; font-weight: 700; font-size: 11px; font-family: {FONT_FAMILY_MONO};"
        )
        self.lbl_gpu_power_badge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_gpu_power_badge)
        layout.addLayout(top_row)

        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        temp_col = QVBoxLayout()
        temp_col.setSpacing(2)

        self.lbl_gpu_temp = QLabel(t("telemetry.labels.temp_placeholder"), self)
        self.lbl_gpu_temp.setProperty("class", "hero-temp-large")
        self.lbl_gpu_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_gpu_temp)

        self.lbl_gpu_hotspot = QLabel(t("telemetry.labels.hotspot", temp="--.-"), self)
        self.lbl_gpu_hotspot.setProperty("class", "hero-temp-sub")
        self.lbl_gpu_hotspot.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_gpu_hotspot)

        self.bar_gpu_vram = QProgressBar(self)
        self.bar_gpu_vram.setProperty("class", "noc-progress noc-progress-gpu")
        self.bar_gpu_vram.setRange(0, 100)
        self.bar_gpu_vram.setValue(0)
        self.bar_gpu_vram.setTextVisible(False)
        self.bar_gpu_vram.setFixedHeight(6)
        self.bar_gpu_vram.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.bar_gpu_vram)

        mid_row.addLayout(temp_col, 5)

        chips_grid = QGridLayout()
        chips_grid.setHorizontalSpacing(10)
        chips_grid.setVerticalSpacing(4)

        self.lbl_k_gpu_load = QLabel(t("telemetry.labels.load"), self)
        self.lbl_k_gpu_load.setProperty("class", "hero-chip-key")
        self.val_gpu_load = QLabel("0.0%", self)
        self.val_gpu_load.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_load, 0, 0)
        chips_grid.addWidget(self.val_gpu_load, 0, 1)

        self.lbl_k_gpu_vram = QLabel(t("telemetry.labels.vram"), self)
        self.lbl_k_gpu_vram.setProperty("class", "hero-chip-key")
        self.val_gpu_vram = QLabel(f"-- / -- {t('telemetry.labels.unit_gb')}", self)
        self.val_gpu_vram.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_vram, 0, 2)
        chips_grid.addWidget(self.val_gpu_vram, 0, 3)

        self.lbl_k_gpu_fan = QLabel(t("telemetry.labels.cooler"), self)
        self.lbl_k_gpu_fan.setProperty("class", "hero-chip-key")
        self.val_gpu_fan = QLabel(f"-- {t('telemetry.labels.unit_rpm')}", self)
        self.val_gpu_fan.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_fan, 1, 0)
        chips_grid.addWidget(self.val_gpu_fan, 1, 1)

        self.lbl_k_gpu_power = QLabel(t("telemetry.labels.power"), self)
        self.lbl_k_gpu_power.setProperty("class", "hero-chip-key")
        self.val_gpu_power = QLabel(f"-- {t('telemetry.labels.unit_w')}", self)
        self.val_gpu_power.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_power, 1, 2)
        chips_grid.addWidget(self.val_gpu_power, 1, 3)

        for w in (
            self.lbl_k_gpu_load,
            self.val_gpu_load,
            self.lbl_k_gpu_vram,
            self.val_gpu_vram,
            self.lbl_k_gpu_fan,
            self.val_gpu_fan,
            self.lbl_k_gpu_power,
            self.val_gpu_power,
        ):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        mid_row.addLayout(chips_grid, 6)
        layout.addLayout(mid_row)

        self.spark_gpu = SparklineWidget(
            parent=self,
            maxlen=60,
            min_val=30.0,
            max_val=90.0,
            warning_threshold=65.0,
            critical_threshold=82.0,
            line_width=2.0,
            fill_opacity=0.25,
            show_beacon=True,
            show_grid=True,
            auto_scale=False,
        )
        self.spark_gpu.setToolTip(t("telemetry.tooltips.sparkline"))
        self.spark_gpu.setMinimumHeight(64)
        layout.addWidget(self.spark_gpu)

    def update_snapshot(
        self,
        snapshot: TelemetrySnapshot,
        unit: str = "C",
        warn_temp: Optional[int] = None,
        crit_temp: Optional[int] = None,
    ) -> None:
        if snapshot.gpu_name:
            self.lbl_gpu_name.setText(snapshot.gpu_name)
        if snapshot.gpu_power > 0:
            self.lbl_gpu_power_badge.setText(t("telemetry.labels.power_val", power=f"{snapshot.gpu_power:.1f}"))
            self.val_gpu_power.setText(t("telemetry.labels.power_val", power=f"{snapshot.gpu_power:.0f}"))
        else:
            self.lbl_gpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")
            self.val_gpu_power.setText(f"-- {t('telemetry.labels.unit_w')}")

        gpu_temp = snapshot.gpu_temp
        if gpu_temp > 0:
            self.lbl_gpu_temp.setText(_format_temp(gpu_temp, unit=unit, decimals=1))
            self.lbl_gpu_temp.setStyleSheet(
                f"color: {_temp_color_hex(gpu_temp, warn_temp, crit_temp)};"
            )
            self.spark_gpu.add_value(gpu_temp)
        else:
            self.lbl_gpu_temp.setText(f"--.-°{unit}")

        if snapshot.gpu_hotspot > 0:
            self.lbl_gpu_hotspot.setText(t("telemetry.labels.hotspot", temp=f"{snapshot.gpu_hotspot:.1f}"))
            if snapshot.gpu_hotspot >= 85.0:
                self.lbl_gpu_hotspot.setStyleSheet(f"color: {STATUS_DANGER}; font-weight: 700;")
            elif snapshot.gpu_hotspot >= 75.0:
                self.lbl_gpu_hotspot.setStyleSheet(f"color: {STATUS_WARNING}; font-weight: 700;")
            else:
                self.lbl_gpu_hotspot.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE}; font-weight: 600;")
        else:
            self.lbl_gpu_hotspot.setText(t("telemetry.labels.hotspot", temp="--.-"))

        self.val_gpu_load.setText(f"{snapshot.gpu_load:.1f}%")

        if snapshot.gpu_vram_total > 0:
            used_gb = snapshot.gpu_vram_used / 1024.0
            tot_gb = snapshot.gpu_vram_total / 1024.0
            pct = snapshot.vram_percent
            self.val_gpu_vram.setText(t("telemetry.labels.vram_gb", used=f"{used_gb:.1f}", total=f"{tot_gb:.1f}"))
            self.bar_gpu_vram.setValue(int(min(100.0, max(0.0, pct))))
        else:
            self.val_gpu_vram.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
            self.bar_gpu_vram.setValue(0)

        if snapshot.gpu_fan_rpm > 0:
            self.val_gpu_fan.setText(t("telemetry.labels.fan_rpm_val", rpm=snapshot.gpu_fan_rpm))
        else:
            self.val_gpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")

    def retranslate_ui(self, has_snapshot: bool = False) -> None:
        self.lbl_gpu_tag.setText(t("telemetry.cards.gpu_master"))
        self.lbl_k_gpu_load.setText(t("telemetry.labels.load"))
        self.lbl_k_gpu_vram.setText(t("telemetry.labels.vram"))
        self.lbl_k_gpu_fan.setText(t("telemetry.labels.cooler"))
        self.lbl_k_gpu_power.setText(t("telemetry.labels.power"))
        self.spark_gpu.setToolTip(t("telemetry.tooltips.sparkline"))
        if not has_snapshot:
            self.lbl_gpu_hotspot.setText(t("telemetry.labels.hotspot", temp="--.-"))
            self.lbl_gpu_name.setText(t("telemetry.labels.discrete_gpu"))
            self.lbl_gpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")
            self.val_gpu_power.setText(f"-- {t('telemetry.labels.unit_w')}")
            self.val_gpu_vram.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
            self.val_gpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")
