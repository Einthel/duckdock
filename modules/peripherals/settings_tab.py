"""Вкладка настроек модуля беспроводной периферии для SettingsCenter."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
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
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.widgets.helpers import parse_devices_payload
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.config_schema import AppConfig, PeripheralsConfig, load_config, save_config

DEVICE_CATEGORIES = ("mouse", "keyboard", "headset", "gamepad", "other")


class PeripheralsSettingsTab(BaseSettingsTab):
    """Вкладка настроек мониторинга заряда беспроводной периферии."""

    def __init__(
        self,
        config_path: Optional[Path | str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("peripherals_settings_tab")
        self._config_path = config_path
        self._app_config: AppConfig = load_config(self._config_path)
        self._saved_cfg: PeripheralsConfig = self._app_config.peripherals.model_copy(deep=True)
        self._devices: List[PeripheralBatteryInfo] = []
        self._row_controls: Dict[str, tuple[QLineEdit, QComboBox, QCheckBox]] = {}
        self._dirty = False
        self._bus_connected = False

        self._init_ui()
        disable_wheel_on_inputs(self)
        bus.peripherals_updated.connect(self._on_peripherals_updated)
        self._bus_connected = True
        self.discard_changes()
        self.retranslate_ui()
        bus.peripherals_snapshot_requested.emit()

    def _init_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)

        container = QWidget(scroll)
        scroll.setWidget(container)

        root = QVBoxLayout(container)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)

        # Группа 1: Основные параметры
        self.grp_general = QGroupBox(container)
        form = QFormLayout(self.grp_general)
        form.setSpacing(10)

        self.chk_enabled = QCheckBox(self.grp_general)
        self.chk_enabled.setFocusPolicy(Qt.NoFocus)
        self.chk_enabled.toggled.connect(self._mark_dirty)
        form.addRow(self.chk_enabled)

        self.lbl_poll_interval = QLabel(self.grp_general)
        self.spin_poll_interval = QSpinBox(self.grp_general)
        self.spin_poll_interval.setRange(15, 300)
        self.spin_poll_interval.valueChanged.connect(self._mark_dirty)
        form.addRow(self.lbl_poll_interval, self.spin_poll_interval)

        self.lbl_low_threshold = QLabel(self.grp_general)
        self.spin_low_threshold = QSpinBox(self.grp_general)
        self.spin_low_threshold.setRange(5, 50)
        self.spin_low_threshold.valueChanged.connect(self._mark_dirty)
        form.addRow(self.lbl_low_threshold, self.spin_low_threshold)

        self.chk_alert_sound = QCheckBox(self.grp_general)
        self.chk_alert_sound.setFocusPolicy(Qt.NoFocus)
        self.chk_alert_sound.toggled.connect(self._mark_dirty)
        form.addRow(self.chk_alert_sound)

        root.addWidget(self.grp_general)

        # Группа 2: Обнаруженные устройства
        self.grp_devices = QGroupBox(container)
        dev_layout = QVBoxLayout(self.grp_devices)
        dev_layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.addStretch()
        self.btn_refresh = QPushButton(self.grp_devices)
        self.btn_refresh.setFocusPolicy(Qt.NoFocus)
        self.btn_refresh.clicked.connect(lambda: bus.peripherals_refresh_requested.emit())
        top_row.addWidget(self.btn_refresh)
        dev_layout.addLayout(top_row)

        self.lbl_no_devices = QLabel(self.grp_devices)
        self.lbl_no_devices.setStyleSheet("color: #94a3b8;")
        dev_layout.addWidget(self.lbl_no_devices)

        self.tbl_devices = QTableWidget(0, 4, self.grp_devices)
        self.tbl_devices.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_devices.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_devices.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_devices.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_devices.verticalHeader().setVisible(False)
        self.tbl_devices.setMinimumHeight(180)
        dev_layout.addWidget(self.tbl_devices)

        root.addWidget(self.grp_devices)
        root.addStretch()

    def _mark_dirty(self, *_args) -> None:
        if not self._dirty:
            self._dirty = True
            self.dirty_changed.emit(True)

    def _set_dirty(self, value: bool) -> None:
        if self._dirty != value:
            self._dirty = value
            self.dirty_changed.emit(value)

    def is_dirty(self) -> bool:
        return self._dirty

    def _on_peripherals_updated(self, raw_items: list) -> None:
        self.update_devices(parse_devices_payload(raw_items))

    def update_devices(self, devices: List[PeripheralBatteryInfo]) -> None:
        """Обновляет таблицу обнаруженных устройств."""
        self._devices = list(devices)
        self._rebuild_devices_table()

    def _rebuild_devices_table(self) -> None:
        self._row_controls.clear()
        self.tbl_devices.setRowCount(0)

        if not self._devices:
            self.lbl_no_devices.setVisible(True)
            self.tbl_devices.setVisible(False)
            return

        self.lbl_no_devices.setVisible(False)
        self.tbl_devices.setVisible(True)

        hidden_set = set(self._saved_cfg.hidden_devices)
        for row, dev in enumerate(self._devices):
            self.tbl_devices.insertRow(row)
            name_item = QTableWidgetItem(dev.name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
            self.tbl_devices.setItem(row, 0, name_item)

            alias_edit = QLineEdit(self._saved_cfg.aliases.get(dev.device_id, ""), self.tbl_devices)
            alias_edit.textChanged.connect(self._mark_dirty)
            self.tbl_devices.setCellWidget(row, 1, alias_edit)

            cat_combo = QComboBox(self.tbl_devices)
            for cat in DEVICE_CATEGORIES:
                cat_combo.addItem(t(f"peripherals.category.{cat}"), cat)
            current_cat = self._saved_cfg.categories.get(dev.device_id, dev.category)
            idx = cat_combo.findData(current_cat)
            if idx >= 0:
                cat_combo.setCurrentIndex(idx)
            cat_combo.currentIndexChanged.connect(self._mark_dirty)
            self.tbl_devices.setCellWidget(row, 2, cat_combo)

            hide_chk = QCheckBox(self.tbl_devices)
            hide_chk.setFocusPolicy(Qt.NoFocus)
            hide_chk.setChecked(dev.device_id in hidden_set)
            hide_chk.toggled.connect(self._mark_dirty)
            self.tbl_devices.setCellWidget(row, 3, hide_chk)

            self._row_controls[dev.device_id] = (alias_edit, cat_combo, hide_chk)

    def _collect_config(self) -> PeripheralsConfig:
        aliases = dict(self._saved_cfg.aliases)
        categories = dict(self._saved_cfg.categories)
        hidden = set(self._saved_cfg.hidden_devices)

        for dev_id, (alias_edit, cat_combo, hide_chk) in self._row_controls.items():
            alias_val = alias_edit.text().strip()
            if alias_val:
                aliases[dev_id] = alias_val
            else:
                aliases.pop(dev_id, None)

            cat_val = cat_combo.currentData()
            if cat_val in DEVICE_CATEGORIES:
                categories[dev_id] = cat_val  # type: ignore[assignment]

            if hide_chk.isChecked():
                hidden.add(dev_id)
            else:
                hidden.discard(dev_id)

        return PeripheralsConfig(
            enabled=self.chk_enabled.isChecked(),
            poll_interval_sec=self.spin_poll_interval.value(),
            low_battery_threshold=self.spin_low_threshold.value(),
            alert_sound_enabled=self.chk_alert_sound.isChecked(),
            aliases=aliases,
            categories=categories,
            hidden_devices=sorted(hidden),
        )

    def apply_changes(self) -> bool:
        new_cfg = self._collect_config()
        self._app_config = load_config(self._config_path)
        self._app_config.peripherals = new_cfg
        if not save_config(self._app_config, self._config_path):
            return False
        self._saved_cfg = new_cfg.model_copy(deep=True)
        self._set_dirty(False)
        bus.peripherals_config_updated.emit(new_cfg.model_dump())
        return True

    def discard_changes(self) -> None:
        self._app_config = load_config(self._config_path)
        self._saved_cfg = self._app_config.peripherals.model_copy(deep=True)

        widgets = (self.chk_enabled, self.spin_poll_interval, self.spin_low_threshold, self.chk_alert_sound)
        for w in widgets:
            w.blockSignals(True)
        try:
            self.chk_enabled.setChecked(self._saved_cfg.enabled)
            self.spin_poll_interval.setValue(self._saved_cfg.poll_interval_sec)
            self.spin_low_threshold.setValue(self._saved_cfg.low_battery_threshold)
            self.chk_alert_sound.setChecked(self._saved_cfg.alert_sound_enabled)
        finally:
            for w in widgets:
                w.blockSignals(False)

        self._rebuild_devices_table()
        self._set_dirty(False)

    def retranslate_ui(self) -> None:
        self.grp_general.setTitle(t("peripherals.settings.group_general"))
        self.grp_devices.setTitle(t("peripherals.settings.group_devices"))
        self.chk_enabled.setText(t("peripherals.settings.enabled"))
        self.lbl_poll_interval.setText(t("peripherals.settings.poll_interval"))
        self.lbl_low_threshold.setText(t("peripherals.settings.low_threshold"))
        self.chk_alert_sound.setText(t("peripherals.settings.alert_sound"))
        self.btn_refresh.setText(t("peripherals.refresh_btn"))
        self.lbl_no_devices.setText(t("peripherals.settings.no_devices"))
        self.tbl_devices.setHorizontalHeaderLabels(
            [
                t("peripherals.settings.col_device"),
                t("peripherals.settings.col_alias"),
                t("peripherals.settings.col_category"),
                t("peripherals.settings.col_hide"),
            ]
        )
        for _dev_id, (_alias, cat_combo, _hide) in self._row_controls.items():
            cat_combo.blockSignals(True)
            try:
                for i in range(cat_combo.count()):
                    cat_key = cat_combo.itemData(i)
                    cat_combo.setItemText(i, t(f"peripherals.category.{cat_key}"))
            finally:
                cat_combo.blockSignals(False)

    def cleanup(self) -> None:
        if self._bus_connected:
            try:
                bus.peripherals_updated.disconnect(self._on_peripherals_updated)
            except Exception:
                pass
            self._bus_connected = False
        super().cleanup()
