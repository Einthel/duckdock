"""
Вкладка 2 Единого центра настроек: Конструктор HardwareMonitor (TelemetrySettingsTab).
Управление пресетом сетки, видимостью/порядком карточек, порогами температур и интервалом опроса.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.i18n import t
from modules.settings.center.base import BaseSettingsTab, disable_wheel_on_inputs
from modules.settings.config import (
    AppConfig,
    TelemetryCardConfig,
    TelemetryConfig,
    load_config,
    save_config,
)


class TelemetrySettingsTab(BaseSettingsTab):
    """
    Вкладка 2: Визуальный конструктор NOC-дашборда SensorsView.
    """

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        config_path: Optional[Path | str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._config_path = config_path
        self._config = config if config is not None else load_config(config_path)
        self._dirty: bool = False
        self._is_loading: bool = False

        self._init_ui()
        self._load_from_config(self._config.telemetry)
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        root.addWidget(scroll)

        container = QWidget(scroll)
        scroll.setWidget(container)
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(14)

        # 1. Общие параметры телеметрии
        self.grp_general = QGroupBox(container)
        form = QFormLayout(self.grp_general)

        self.lbl_preset = QLabel(self.grp_general)
        self.cmb_preset = QComboBox(self.grp_general)
        self.cmb_preset.addItem("", "noc_2_4")
        self.cmb_preset.addItem("", "compact_6")
        self.cmb_preset.addItem("", "hero_only")
        self.cmb_preset.currentIndexChanged.connect(self._mark_dirty)
        form.addRow(self.lbl_preset, self.cmb_preset)

        self.lbl_interval = QLabel(self.grp_general)
        self.spn_interval = QSpinBox(self.grp_general)
        self.spn_interval.setRange(250, 10000)
        self.spn_interval.setSingleStep(250)
        self.spn_interval.valueChanged.connect(self._mark_dirty)
        form.addRow(self.lbl_interval, self.spn_interval)

        self.lbl_temp_unit = QLabel(self.grp_general)
        self.cmb_temp_unit = QComboBox(self.grp_general)
        self.cmb_temp_unit.addItem("°C", "C")
        self.cmb_temp_unit.addItem("°F", "F")
        self.cmb_temp_unit.currentIndexChanged.connect(self._mark_dirty)
        form.addRow(self.lbl_temp_unit, self.cmb_temp_unit)

        self.lbl_source = QLabel(self.grp_general)
        self.cmb_source = QComboBox(self.grp_general)
        self.cmb_source.addItem("LibreHardwareMonitor", "lhm")
        self.cmb_source.addItem("AIDA64 Shared Memory", "aida64")
        self.cmb_source.currentIndexChanged.connect(self._mark_dirty)
        form.addRow(self.lbl_source, self.cmb_source)
        main_layout.addWidget(self.grp_general)

        # 2. Конструктор карточек
        self.grp_cards = QGroupBox(container)
        cards_vbox = QVBoxLayout(self.grp_cards)

        self.tbl_cards = QTableWidget(0, 5, self.grp_cards)
        self.tbl_cards.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_cards.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_cards.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_cards.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_cards.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tbl_cards.setMinimumHeight(200)
        self.tbl_cards.itemChanged.connect(self._on_card_item_changed)
        cards_vbox.addWidget(self.tbl_cards)

        order_row = QHBoxLayout()
        self.btn_move_up = QPushButton(self.grp_cards)
        self.btn_move_up.setProperty("class", "center-action-btn")
        self.btn_move_up.clicked.connect(lambda: self._move_selected_row(-1))

        self.btn_move_down = QPushButton(self.grp_cards)
        self.btn_move_down.setProperty("class", "center-action-btn")
        self.btn_move_down.clicked.connect(lambda: self._move_selected_row(1))

        order_row.addWidget(self.btn_move_up)
        order_row.addWidget(self.btn_move_down)
        order_row.addStretch(1)
        cards_vbox.addLayout(order_row)
        main_layout.addWidget(self.grp_cards)

        main_layout.addStretch(1)
        disable_wheel_on_inputs(container)

    def _load_from_config(self, cfg: TelemetryConfig) -> None:
        self._is_loading = True
        try:
            idx = self.cmb_preset.findData(cfg.preset)
            if idx >= 0:
                self.cmb_preset.setCurrentIndex(idx)
            self.spn_interval.setValue(cfg.poll_interval_ms)
            idx_u = self.cmb_temp_unit.findData(cfg.temp_unit)
            if idx_u >= 0:
                self.cmb_temp_unit.setCurrentIndex(idx_u)
            idx_s = self.cmb_source.findData(cfg.source_priority)
            if idx_s >= 0:
                self.cmb_source.setCurrentIndex(idx_s)

            self.tbl_cards.setRowCount(0)
            for card in sorted(cfg.cards, key=lambda c: c.order):
                self._append_card_row(card)
        finally:
            self._is_loading = False
        self._set_dirty(False)

    def _append_card_row(self, card: TelemetryCardConfig) -> None:
        row = self.tbl_cards.rowCount()
        self.tbl_cards.insertRow(row)

        id_item = QTableWidgetItem(card.id)
        id_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)

        vis_item = QTableWidgetItem()
        vis_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        vis_item.setCheckState(Qt.Checked if card.visible else Qt.Unchecked)

        warn_item = QTableWidgetItem("" if card.warn_temp is None else str(card.warn_temp))
        crit_item = QTableWidgetItem("" if card.crit_temp is None else str(card.crit_temp))
        accent_item = QTableWidgetItem(card.accent_color or "")

        self.tbl_cards.setItem(row, 0, id_item)
        self.tbl_cards.setItem(row, 1, vis_item)
        self.tbl_cards.setItem(row, 2, warn_item)
        self.tbl_cards.setItem(row, 3, crit_item)
        self.tbl_cards.setItem(row, 4, accent_item)

    def _move_selected_row(self, delta: int) -> None:
        row = self.tbl_cards.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.tbl_cards.rowCount():
            return

        self._is_loading = True
        try:
            row_data = []
            for col in range(self.tbl_cards.columnCount()):
                item = self.tbl_cards.item(row, col)
                row_data.append((item.text() if item else "", item.checkState() if item else Qt.Unchecked))
            target_data = []
            for col in range(self.tbl_cards.columnCount()):
                item = self.tbl_cards.item(target, col)
                target_data.append((item.text() if item else "", item.checkState() if item else Qt.Unchecked))

            for col in range(self.tbl_cards.columnCount()):
                self.tbl_cards.item(row, col).setText(target_data[col][0])
                self.tbl_cards.item(target, col).setText(row_data[col][0])
                if col == 1:
                    self.tbl_cards.item(row, col).setCheckState(target_data[col][1])
                    self.tbl_cards.item(target, col).setCheckState(row_data[col][1])

            self.tbl_cards.setCurrentCell(target, 0)
        finally:
            self._is_loading = False
        self._mark_dirty()

    @staticmethod
    def _parse_optional_int(raw: str) -> Optional[int]:
        text = raw.strip()
        if not text:
            return None
        try:
            return int(text)
        except ValueError:
            return None

    def _collect_cards(self) -> List[TelemetryCardConfig]:
        cards: List[TelemetryCardConfig] = []
        for row in range(self.tbl_cards.rowCount()):
            card_id = self.tbl_cards.item(row, 0).text().strip()
            vis_item = self.tbl_cards.item(row, 1)
            visible = vis_item.checkState() == Qt.Checked if vis_item else True
            warn_temp = self._parse_optional_int(self.tbl_cards.item(row, 2).text())
            crit_temp = self._parse_optional_int(self.tbl_cards.item(row, 3).text())
            accent = self.tbl_cards.item(row, 4).text().strip() or None
            cards.append(
                TelemetryCardConfig(
                    id=card_id,
                    visible=visible,
                    order=row,
                    warn_temp=warn_temp,
                    crit_temp=crit_temp,
                    accent_color=accent,
                )
            )
        return cards

    def _on_card_item_changed(self, _item: QTableWidgetItem) -> None:
        self._mark_dirty()

    def _mark_dirty(self, *_args) -> None:
        if not self._is_loading:
            self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self.dirty_changed.emit(dirty)

    def is_dirty(self) -> bool:
        return self._dirty

    def apply_changes(self) -> bool:
        cfg = self._config if self._config_path is None else load_config(self._config_path)
        preset = str(self.cmb_preset.currentData() or "noc_2_4")
        temp_unit = str(self.cmb_temp_unit.currentData() or "C")
        source_priority = str(self.cmb_source.currentData() or "lhm")

        cfg.telemetry = TelemetryConfig(
            preset=preset if preset in ("noc_2_4", "compact_6", "hero_only") else "noc_2_4",
            poll_interval_ms=self.spn_interval.value(),
            temp_unit="F" if temp_unit == "F" else "C",
            source_priority="aida64" if source_priority == "aida64" else "lhm",
            cards=self._collect_cards() or cfg.telemetry.cards,
        )
        save_config(cfg, self._config_path)
        self._config = cfg
        bus.telemetry_config_updated.emit(cfg.telemetry.model_dump())
        self._set_dirty(False)
        return True

    def discard_changes(self) -> None:
        cfg = load_config(self._config_path) if self._config_path else self._config
        self._config = cfg
        self._load_from_config(cfg.telemetry)

    def retranslate_ui(self) -> None:
        self.grp_general.setTitle(t("settings.center.telemetry.grp_general"))
        self.lbl_preset.setText(t("settings.center.telemetry.preset"))
        self.cmb_preset.setItemText(0, t("settings.center.telemetry.preset_noc"))
        self.cmb_preset.setItemText(1, t("settings.center.telemetry.preset_compact"))
        self.cmb_preset.setItemText(2, t("settings.center.telemetry.preset_hero"))
        self.lbl_interval.setText(t("settings.center.telemetry.poll_interval"))
        self.lbl_temp_unit.setText(t("settings.center.telemetry.temp_unit"))
        self.lbl_source.setText(t("settings.center.telemetry.source_priority"))

        self.grp_cards.setTitle(t("settings.center.telemetry.grp_cards"))
        self.tbl_cards.setHorizontalHeaderLabels([
            t("settings.center.telemetry.col_card"),
            t("settings.center.telemetry.col_visible"),
            t("settings.center.telemetry.col_warn"),
            t("settings.center.telemetry.col_crit"),
            t("settings.center.telemetry.col_accent"),
        ])
        self.btn_move_up.setText(t("settings.center.telemetry.move_up"))
        self.btn_move_down.setText(t("settings.center.telemetry.move_down"))


__all__ = ["TelemetrySettingsTab"]
