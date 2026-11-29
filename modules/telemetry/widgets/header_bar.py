"""
Верхняя панель статуса дашборда телеметрии (TelemetryHeaderBar, 36px).
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from core.i18n import t
from core.theme import TEXT_MUTED_SUBTLE
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.widgets.formatters import _format_uptime


class TelemetryHeaderBar(QFrame):
    """Панель статуса LHM, UAC, системного аптайма и частоты NOC Stream."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setProperty("class", "noc-header-bar")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(10)

        self.lbl_lhm_status = QLabel(t("telemetry.header.lhm_active"), self)
        self.lbl_lhm_status.setProperty("class", "header-badge badge-lhm-active")
        self.lbl_lhm_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_lhm_status)

        self.lbl_uac_status = QLabel(t("telemetry.header.uac_admin"), self)
        self.lbl_uac_status.setProperty("class", "header-badge badge-uac-admin")
        self.lbl_uac_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_uac_status)

        layout.addStretch()

        self.lbl_uptime = QLabel(t("telemetry.header.uptime", uptime="--"), self)
        self.lbl_uptime.setProperty("class", "header-uptime")
        self.lbl_uptime.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_uptime)

        self.lbl_stream = QLabel(t("telemetry.header.stream", interval=1000), self)
        self.lbl_stream.setProperty("class", "header-uptime")
        self.lbl_stream.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE};")
        self.lbl_stream.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_stream)

    def update_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        if snapshot.is_lhm_active:
            self.lbl_lhm_status.setText(t("telemetry.header.lhm_active"))
            self.lbl_lhm_status.setProperty("class", "header-badge badge-lhm-active")
        else:
            self.lbl_lhm_status.setText(t("telemetry.header.lhm_fallback"))
            self.lbl_lhm_status.setProperty("class", "header-badge badge-lhm-fallback")
        self.lbl_lhm_status.style().unpolish(self.lbl_lhm_status)
        self.lbl_lhm_status.style().polish(self.lbl_lhm_status)

        if snapshot.is_admin:
            self.lbl_uac_status.setText(t("telemetry.header.uac_admin"))
            self.lbl_uac_status.setProperty("class", "header-badge badge-uac-admin")
        else:
            self.lbl_uac_status.setText(t("telemetry.header.uac_user"))
            self.lbl_uac_status.setProperty("class", "header-badge badge-uac-user")
        self.lbl_uac_status.style().unpolish(self.lbl_uac_status)
        self.lbl_uac_status.style().polish(self.lbl_uac_status)

        self.lbl_uptime.setText(t("telemetry.header.uptime", uptime=_format_uptime(snapshot.uptime_seconds)))

    def retranslate_ui(self, has_snapshot: bool = False, poll_interval_ms: int = 1000) -> None:
        self.lbl_stream.setText(t("telemetry.header.stream", interval=poll_interval_ms))
        if not has_snapshot:
            self.lbl_lhm_status.setText(t("telemetry.header.lhm_active"))
            self.lbl_uac_status.setText(t("telemetry.header.uac_admin"))
            self.lbl_uptime.setText(t("telemetry.header.uptime", uptime=_format_uptime(0)))
