"""
Hero-карточка процессора (CpuMasterCard) для дашборда телеметрии.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from core.i18n import t
from core.theme import FONT_FAMILY_MONO, STATUS_WARNING
from core.widgets.sparkline import SparklineWidget
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.widgets.formatters import _format_temp, _temp_color_hex


class CpuMasterCard(QFrame):
    """Hero-карточка CPU Master с температурой, частотой, питанием, кулером/помпой и спарклайном."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "hero-card")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._has_cpu_name = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        # Верхняя плашка: Tag + Название процессора + Ватты
        top_row = QHBoxLayout()
        self.lbl_cpu_tag = QLabel(t("telemetry.cards.cpu_master"), self)
        self.lbl_cpu_tag.setProperty("class", "hero-tag")
        self.lbl_cpu_tag.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_cpu_tag)

        self.lbl_cpu_name = QLabel(t("telemetry.labels.cpu_placeholder"), self)
        self.lbl_cpu_name.setProperty("class", "hero-title")
        self.lbl_cpu_name.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_cpu_name)
        top_row.addStretch()

        self.lbl_cpu_power_badge = QLabel(f"-- {t('telemetry.labels.unit_w')}", self)
        self.lbl_cpu_power_badge.setStyleSheet(
            f"color: {STATUS_WARNING}; font-weight: 700; font-size: 11px; font-family: {FONT_FAMILY_MONO};"
        )
        self.lbl_cpu_power_badge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_cpu_power_badge)
        layout.addLayout(top_row)

        # Средний блок метрик: Крупная температура + чипы
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        temp_col = QVBoxLayout()
        temp_col.setSpacing(2)

        self.lbl_cpu_temp = QLabel(t("telemetry.labels.temp_placeholder"), self)
        self.lbl_cpu_temp.setProperty("class", "hero-temp-large")
        self.lbl_cpu_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_cpu_temp)

        self.lbl_cpu_t_sub = QLabel(t("telemetry.labels.tctl_tdie"), self)
        self.lbl_cpu_t_sub.setProperty("class", "hero-temp-sub")
        self.lbl_cpu_t_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_cpu_t_sub)

        self.bar_cpu_load = QProgressBar(self)
        self.bar_cpu_load.setProperty("class", "noc-progress")
        self.bar_cpu_load.setRange(0, 100)
        self.bar_cpu_load.setValue(0)
        self.bar_cpu_load.setTextVisible(False)
        self.bar_cpu_load.setFixedHeight(6)
        self.bar_cpu_load.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.bar_cpu_load)

        mid_row.addLayout(temp_col, 5)

        chips_grid = QGridLayout()
        chips_grid.setHorizontalSpacing(10)
        chips_grid.setVerticalSpacing(4)

        self.lbl_k_cpu_load = QLabel(t("telemetry.labels.load"), self)
        self.lbl_k_cpu_load.setProperty("class", "hero-chip-key")
        self.val_cpu_load = QLabel("0.0%", self)
        self.val_cpu_load.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_load, 0, 0)
        chips_grid.addWidget(self.val_cpu_load, 0, 1)

        self.lbl_k_cpu_clock = QLabel(t("telemetry.labels.clock"), self)
        self.lbl_k_cpu_clock.setProperty("class", "hero-chip-key")
        self.val_cpu_clock = QLabel(f"-- {t('telemetry.labels.unit_ghz')}", self)
        self.val_cpu_clock.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_clock, 0, 2)
        chips_grid.addWidget(self.val_cpu_clock, 0, 3)

        self.lbl_k_cpu_fan = QLabel(t("telemetry.labels.cooler"), self)
        self.lbl_k_cpu_fan.setProperty("class", "hero-chip-key")
        self.val_cpu_fan = QLabel(f"-- {t('telemetry.labels.unit_rpm')}", self)
        self.val_cpu_fan.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_fan, 1, 0)
        chips_grid.addWidget(self.val_cpu_fan, 1, 1)

        self.lbl_k_cpu_pump = QLabel(t("telemetry.labels.pump"), self)
        self.lbl_k_cpu_pump.setProperty("class", "hero-chip-key")
        self.val_cpu_pump = QLabel(f"-- {t('telemetry.labels.unit_rpm')}", self)
        self.val_cpu_pump.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_pump, 1, 2)
        chips_grid.addWidget(self.val_cpu_pump, 1, 3)

        for w in (
            self.lbl_k_cpu_load,
            self.val_cpu_load,
            self.lbl_k_cpu_clock,
            self.val_cpu_clock,
            self.lbl_k_cpu_fan,
            self.val_cpu_fan,
            self.lbl_k_cpu_pump,
            self.val_cpu_pump,
        ):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        mid_row.addLayout(chips_grid, 6)
        layout.addLayout(mid_row)

        self.spark_cpu = SparklineWidget(
            parent=self,
            maxlen=60,
            min_val=30.0,
            max_val=90.0,
            warning_threshold=60.0,
            critical_threshold=80.0,
            line_width=2.0,
            fill_opacity=0.25,
            show_beacon=True,
            show_grid=True,
            auto_scale=False,
        )
        self.spark_cpu.setToolTip(t("telemetry.tooltips.sparkline"))
        self.spark_cpu.setMinimumHeight(64)
        layout.addWidget(self.spark_cpu)

    def update_snapshot(
        self,
        snapshot: TelemetrySnapshot,
        unit: str = "C",
        warn_temp: Optional[int] = None,
        crit_temp: Optional[int] = None,
    ) -> None:
        if snapshot.cpu_name:
            self._has_cpu_name = True
            self.lbl_cpu_name.setText(snapshot.cpu_name)
        if snapshot.cpu_power > 0:
            self.lbl_cpu_power_badge.setText(t("telemetry.labels.power_val", power=f"{snapshot.cpu_power:.1f}"))
        else:
            self.lbl_cpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")

        cpu_temp = snapshot.cpu_temp
        if cpu_temp > 0:
            self.lbl_cpu_temp.setText(_format_temp(cpu_temp, unit=unit, decimals=1))
            self.lbl_cpu_temp.setStyleSheet(
                f"color: {_temp_color_hex(cpu_temp, warn_temp, crit_temp)};"
            )
            self.spark_cpu.add_value(cpu_temp)
        else:
            self.lbl_cpu_temp.setText(f"--.-°{unit}")

        self.val_cpu_load.setText(f"{snapshot.cpu_load:.1f}%")
        self.bar_cpu_load.setValue(int(min(100.0, max(0.0, snapshot.cpu_load))))

        if snapshot.cpu_clock > 0:
            if snapshot.cpu_clock >= 1000.0:
                self.val_cpu_clock.setText(t("telemetry.labels.clock_ghz", clock=f"{snapshot.cpu_clock / 1000.0:.2f}"))
            else:
                self.val_cpu_clock.setText(t("telemetry.labels.clock_mhz", clock=f"{snapshot.cpu_clock:.0f}"))
        else:
            self.val_cpu_clock.setText(f"-- {t('telemetry.labels.unit_ghz')}")

        if snapshot.cpu_fan_rpm > 0:
            self.val_cpu_fan.setText(t("telemetry.labels.fan_rpm_val", rpm=snapshot.cpu_fan_rpm))
        else:
            self.val_cpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")

        if snapshot.pump_rpm > 0:
            self.val_cpu_pump.setText(t("telemetry.labels.pump_rpm_val", rpm=snapshot.pump_rpm))
        else:
            self.val_cpu_pump.setText(f"-- {t('telemetry.labels.unit_rpm')}")

    def retranslate_ui(self, has_snapshot: bool = False) -> None:
        self.lbl_cpu_tag.setText(t("telemetry.cards.cpu_master"))
        self.lbl_cpu_t_sub.setText(t("telemetry.labels.tctl_tdie"))
        self.lbl_k_cpu_load.setText(t("telemetry.labels.load"))
        self.lbl_k_cpu_clock.setText(t("telemetry.labels.clock"))
        self.lbl_k_cpu_fan.setText(t("telemetry.labels.cooler"))
        self.lbl_k_cpu_pump.setText(t("telemetry.labels.pump"))
        self.spark_cpu.setToolTip(t("telemetry.tooltips.sparkline"))
        if not has_snapshot:
            if not self._has_cpu_name:
                self.lbl_cpu_name.setText(t("telemetry.labels.cpu_placeholder"))
            self.lbl_cpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")
            self.val_cpu_clock.setText(f"-- {t('telemetry.labels.unit_ghz')}")
            self.val_cpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")
            self.val_cpu_pump.setText(f"-- {t('telemetry.labels.unit_rpm')}")
