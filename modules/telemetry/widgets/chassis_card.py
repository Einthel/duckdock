"""
NOC-карточка корпуса и материнской платы (ChassisCard) для дашборда телеметрии.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.i18n import t
from core.theme import STATUS_SUCCESS_ALT, TEXT_MUTED_SUBTLE, TEXT_PRIMARY_HIGH, TEXT_SECONDARY_MED
from modules.telemetry.models import TelemetrySnapshot


class ChassisCard(QFrame):
    """Карточка Chassis & Motherboard с VRM-температурой и оборотами корпусных вентиляторов."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "noc-card")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_chassis_title = QLabel(t("telemetry.cards.chassis"), self)
        self.lbl_chassis_title.setProperty("class", "noc-card-title")
        self.lbl_chassis_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_chassis_title)
        t_row.addStretch()

        self.lbl_vrm_temp = QLabel(t("telemetry.labels.vrm_temp", temp="--"), self)
        self.lbl_vrm_temp.setStyleSheet(f"color: {TEXT_SECONDARY_MED}; font-weight: 700; font-size: 11px;")
        self.lbl_vrm_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_vrm_temp)
        layout.addLayout(t_row)

        self.val_chassis_fans = QLabel(t("telemetry.labels.fan_rpm", rpm="--"), self)
        self.val_chassis_fans.setProperty("class", "noc-card-val-big")
        self.val_chassis_fans.setStyleSheet(f"font-size: 15px; color: {TEXT_PRIMARY_HIGH};")
        self.val_chassis_fans.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_chassis_fans)

        self.val_chassis_subfans = QLabel(t("telemetry.labels.fans_active"), self)
        self.val_chassis_subfans.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE}; font-size: 11px; font-weight: 600;")
        self.val_chassis_subfans.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_chassis_subfans)

        layout.addStretch()

        self.lbl_cooling_status = QLabel(t("telemetry.labels.optimal_airflow"), self)
        self.lbl_cooling_status.setStyleSheet(
            f"color: {STATUS_SUCCESS_ALT}; font-weight: 800; font-size: 10px; letter-spacing: 0.5px;"
        )
        self.lbl_cooling_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_cooling_status)

        self.lbl_chassis_sub = QLabel(t("telemetry.labels.super_io_bus"), self)
        self.lbl_chassis_sub.setProperty("class", "noc-card-subtext")
        self.lbl_chassis_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_chassis_sub)

    def update_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        if snapshot.vrm_temp > 0:
            self.lbl_vrm_temp.setText(t("telemetry.labels.vrm_temp", temp=f"{snapshot.vrm_temp:.0f}"))
        else:
            self.lbl_vrm_temp.setText(t("telemetry.labels.vrm_temp", temp="--"))

        if snapshot.chassis_fans_rpm:
            max_fan = max(snapshot.chassis_fans_rpm)
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm=max_fan))
            fan_chips = ", ".join(f"{rpm}" for rpm in snapshot.chassis_fans_rpm[:3])
            self.val_chassis_subfans.setText(t("telemetry.labels.fans_list", fans=fan_chips))
        elif snapshot.cpu_fan_rpm > 0:
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm=snapshot.cpu_fan_rpm))
            self.val_chassis_subfans.setText(t("telemetry.labels.cpu_fan_active"))
        else:
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm="--"))
            self.val_chassis_subfans.setText(t("telemetry.labels.passive_cooling"))

    def retranslate_ui(self, has_snapshot: bool = False) -> None:
        self.lbl_chassis_title.setText(t("telemetry.cards.chassis"))
        self.lbl_cooling_status.setText(t("telemetry.labels.optimal_airflow"))
        self.lbl_chassis_sub.setText(t("telemetry.labels.super_io_bus"))
        if not has_snapshot:
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm="--"))
            self.val_chassis_subfans.setText(t("telemetry.labels.passive_cooling"))
            self.lbl_vrm_temp.setText(t("telemetry.labels.vrm_temp", temp="--"))
