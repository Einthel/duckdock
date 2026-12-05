"""
Вкладка 2 Единого центра настроек: Конструктор HardwareMonitor (TelemetrySettingsTab).
Управление пресетом сетки, видимостью/порядком карточек, порогами температур и интервалом опроса.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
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
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.config_schema import (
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
        self.tbl_cards.verticalHeader().setDefaultSectionSize(38)
        self.tbl_cards.setMinimumHeight(230)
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

    @staticmethod
    def _localized_card_name(card_id: str) -> str:
        known_keys = {
            "cpu": "settings.center.telemetry.card_cpu",
            "gpu": "settings.center.telemetry.card_gpu",
            "ram": "settings.center.telemetry.card_ram",
            "network": "settings.center.telemetry.card_network",
            "nvme": "settings.center.telemetry.card_nvme",
            "chassis": "settings.center.telemetry.card_chassis",
        }
        key = known_keys.get(card_id)
        return t(key) if key else card_id

    @staticmethod
    def _make_color_icon(color_hex: Optional[str]) -> QIcon:
        if not color_hex:
            return QIcon()
        color = QColor(color_hex)
        if not color.isValid():
            return QIcon()
        pm = QPixmap(14, 14)
        pm.fill(color)
        return QIcon(pm)

    def _create_temp_spinbox(self, value: Optional[int]) -> QSpinBox:
        spn = QSpinBox(self.tbl_cards)
        spn.setRange(0, 250)
        spn.setSpecialValueText("—")
        spn.setSuffix("°")
        spn.setMinimumWidth(78)
        spn.setValue(int(value) if value is not None and value > 0 else 0)
        spn.valueChanged.connect(self._mark_dirty)
        disable_wheel_on_inputs(spn)
        return spn

    def _create_color_cell(self, color_hex: Optional[str]) -> QWidget:
        wrapper = QWidget(self.tbl_cards)
        hbox = QHBoxLayout(wrapper)
        hbox.setContentsMargins(4, 2, 4, 2)
        hbox.setSpacing(4)

        btn_pick = QPushButton(wrapper)
        btn_pick.setProperty("class", "center-action-btn")
        btn_pick.setCursor(Qt.PointingHandCursor)
        btn_pick.setMinimumWidth(96)

        btn_reset = QPushButton("✕", wrapper)
        btn_reset.setProperty("class", "center-icon-btn")
        btn_reset.setCursor(Qt.PointingHandCursor)
        btn_reset.setFixedWidth(26)

        wrapper._color_value = color_hex if color_hex else None
        wrapper._btn_pick = btn_pick
        wrapper._btn_reset = btn_reset

        def _sync_btn() -> None:
            val = wrapper._color_value
            if val:
                btn_pick.setText(val)
                btn_pick.setIcon(self._make_color_icon(val))
                btn_reset.setEnabled(True)
            else:
                btn_pick.setText(t("settings.center.telemetry.color_default"))
                btn_pick.setIcon(QIcon())
                btn_reset.setEnabled(False)

        def _on_pick() -> None:
            initial = QColor(wrapper._color_value) if wrapper._color_value else QColor("#3B82F6")
            chosen = QColorDialog.getColor(initial, self, t("settings.center.telemetry.pick_color"))
            if chosen.isValid():
                wrapper._color_value = chosen.name().upper()
                _sync_btn()
                self._mark_dirty()

        def _on_reset() -> None:
            if wrapper._color_value is not None:
                wrapper._color_value = None
                _sync_btn()
                self._mark_dirty()

        wrapper._sync_btn = _sync_btn
        btn_pick.clicked.connect(_on_pick)
        btn_reset.clicked.connect(_on_reset)
        _sync_btn()

        hbox.addWidget(btn_pick, 1)
        hbox.addWidget(btn_reset)
        return wrapper

    def _append_card_row(self, card: TelemetryCardConfig) -> None:
        row = self.tbl_cards.rowCount()
        self.tbl_cards.insertRow(row)
        self._populate_card_row(row, card)

    def _populate_card_row(self, row: int, card: TelemetryCardConfig) -> None:
        id_item = QTableWidgetItem(self._localized_card_name(card.id))
        id_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        id_item.setData(Qt.UserRole, card.id)

        vis_item = QTableWidgetItem()
        vis_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        vis_item.setCheckState(Qt.Checked if card.visible else Qt.Unchecked)

        self.tbl_cards.setItem(row, 0, id_item)
        self.tbl_cards.setItem(row, 1, vis_item)
        self.tbl_cards.setCellWidget(row, 2, self._create_temp_spinbox(card.warn_temp))
        self.tbl_cards.setCellWidget(row, 3, self._create_temp_spinbox(card.crit_temp))
        self.tbl_cards.setCellWidget(row, 4, self._create_color_cell(card.accent_color))

    def _read_card_from_row(self, row: int) -> TelemetryCardConfig:
        id_item = self.tbl_cards.item(row, 0)
        card_id = str(id_item.data(Qt.UserRole) or id_item.text()).strip() if id_item else ""
        vis_item = self.tbl_cards.item(row, 1)
        visible = vis_item.checkState() == Qt.Checked if vis_item else True

        spn_warn = self.tbl_cards.cellWidget(row, 2)
        warn_val = spn_warn.value() if isinstance(spn_warn, QSpinBox) else 0
        warn_temp = warn_val if warn_val > 0 else None

        spn_crit = self.tbl_cards.cellWidget(row, 3)
        crit_val = spn_crit.value() if isinstance(spn_crit, QSpinBox) else 0
        crit_temp = crit_val if crit_val > 0 else None

        color_widget = self.tbl_cards.cellWidget(row, 4)
        accent = getattr(color_widget, "_color_value", None) if color_widget is not None else None

        return TelemetryCardConfig(
            id=card_id,
            visible=visible,
            order=row,
            warn_temp=warn_temp,
            crit_temp=crit_temp,
            accent_color=accent,
        )

    def _move_selected_row(self, delta: int) -> None:
        row = self.tbl_cards.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.tbl_cards.rowCount():
            return

        self._is_loading = True
        try:
            card_a = self._read_card_from_row(row)
            card_b = self._read_card_from_row(target)
            self._populate_card_row(row, card_b)
            self._populate_card_row(target, card_a)
            self.tbl_cards.setCurrentCell(target, 0)
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _collect_cards(self) -> List[TelemetryCardConfig]:
        return [self._read_card_from_row(row) for row in range(self.tbl_cards.rowCount())]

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
        cards = self._collect_cards()
        for card in cards:
            if (
                card.warn_temp is not None
                and card.crit_temp is not None
                and card.warn_temp >= card.crit_temp
            ):
                QMessageBox.warning(
                    self,
                    t("settings.center.telemetry.grp_cards"),
                    t("settings.center.telemetry.invalid_temp_range", card=self._localized_card_name(card.id)),
                )
                return False

        cfg = load_config(self._config_path)
        preset = str(self.cmb_preset.currentData() or "noc_2_4")
        temp_unit = str(self.cmb_temp_unit.currentData() or "C")
        source_priority = str(self.cmb_source.currentData() or "lhm")

        cfg.telemetry = TelemetryConfig(
            preset=preset if preset in ("noc_2_4", "compact_6", "hero_only") else "noc_2_4",
            poll_interval_ms=self.spn_interval.value(),
            temp_unit="F" if temp_unit == "F" else "C",
            source_priority="aida64" if source_priority == "aida64" else "lhm",
            cards=cards or cfg.telemetry.cards,
        )
        if not save_config(cfg, self._config_path):
            return False
        self._config = cfg
        bus.telemetry_config_updated.emit(cfg.telemetry.model_dump())
        self._set_dirty(False)
        return True

    def discard_changes(self) -> None:
        cfg = load_config(self._config_path)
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

        for row in range(self.tbl_cards.rowCount()):
            id_item = self.tbl_cards.item(row, 0)
            if id_item is not None:
                card_id = str(id_item.data(Qt.UserRole) or id_item.text())
                id_item.setText(self._localized_card_name(card_id))
            color_widget = self.tbl_cards.cellWidget(row, 4)
            if color_widget is not None and hasattr(color_widget, "_sync_btn"):
                color_widget._sync_btn()


__all__ = ["TelemetrySettingsTab"]
