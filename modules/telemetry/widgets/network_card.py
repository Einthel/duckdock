"""
NOC-карточка сети и пинга (NetworkCard) для дашборда телеметрии.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.i18n import t
from core.theme import ACCENT_CYAN, FONT_FAMILY_MONO, STATUS_DANGER, STATUS_SUCCESS, STATUS_WARNING, TEXT_SECONDARY_MED
from core.widgets.sparkline import SparklineWidget
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.widgets.formatters import _format_net_speed


class NetworkCard(QFrame):
    """Карточка Network & Ping со скоростями RX/TX, задержкой ping и спарклайном."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "noc-card")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_net_title = QLabel(t("telemetry.cards.network"), self)
        self.lbl_net_title.setProperty("class", "noc-card-title")
        self.lbl_net_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_net_title)
        t_row.addStretch()

        self.lbl_net_ping = QLabel(t("telemetry.labels.ping_ms", ping="--"), self)
        self.lbl_net_ping.setStyleSheet(f"color: {STATUS_SUCCESS}; font-weight: 700; font-size: 11px;")
        self.lbl_net_ping.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_net_ping)
        layout.addLayout(t_row)

        self.val_net_rx = QLabel(f"↓ {_format_net_speed(0.0)}", self)
        self.val_net_rx.setProperty("class", "noc-card-val-big")
        self.val_net_rx.setStyleSheet(f"color: {ACCENT_CYAN};")
        self.val_net_rx.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_net_rx)

        self.val_net_tx = QLabel(f"↑ {_format_net_speed(0.0)}", self)
        self.val_net_tx.setStyleSheet(
            f"color: {TEXT_SECONDARY_MED}; font-size: 11px; font-weight: 600; font-family: {FONT_FAMILY_MONO};"
        )
        self.val_net_tx.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_net_tx)

        self.spark_net = SparklineWidget(
            parent=self,
            maxlen=60,
            fixed_color=ACCENT_CYAN,
            line_width=1.5,
            fill_opacity=0.2,
            show_beacon=False,
            show_grid=False,
            auto_scale=True,
        )
        self.spark_net.setMinimumHeight(38)
        layout.addWidget(self.spark_net)

        self.lbl_net_sub = QLabel(t("telemetry.labels.dns_gateway"), self)
        self.lbl_net_sub.setProperty("class", "noc-card-subtext")
        self.lbl_net_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_net_sub)

    def update_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        if snapshot.ping_ms >= 0:
            self.lbl_net_ping.setText(t("telemetry.labels.ping_ms", ping=f"{snapshot.ping_ms:.0f}"))
            if snapshot.ping_ms < 50:
                self.lbl_net_ping.setStyleSheet(f"color: {STATUS_SUCCESS}; font-weight: 700; font-size: 11px;")
            elif snapshot.ping_ms < 100:
                self.lbl_net_ping.setStyleSheet(f"color: {STATUS_WARNING}; font-weight: 700; font-size: 11px;")
            else:
                self.lbl_net_ping.setStyleSheet(f"color: {STATUS_DANGER}; font-weight: 700; font-size: 11px;")
        else:
            self.lbl_net_ping.setText(t("telemetry.labels.disconnected"))
            self.lbl_net_ping.setStyleSheet(f"color: {STATUS_DANGER}; font-weight: 700; font-size: 11px;")

        self.val_net_rx.setText(f"↓ {_format_net_speed(snapshot.net_rx_kbps)}")
        self.val_net_tx.setText(f"↑ {_format_net_speed(snapshot.net_tx_kbps)}")
        self.spark_net.add_value(snapshot.net_rx_kbps / 1024.0)

    def retranslate_ui(self, has_snapshot: bool = False) -> None:
        self.lbl_net_title.setText(t("telemetry.cards.network"))
        self.lbl_net_sub.setText(t("telemetry.labels.dns_gateway"))
        if not has_snapshot:
            self.lbl_net_ping.setText(t("telemetry.labels.disconnected"))
            self.val_net_rx.setText(f"↓ {_format_net_speed(0.0)}")
            self.val_net_tx.setText(f"↑ {_format_net_speed(0.0)}")
