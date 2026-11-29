"""
Вкладка 4 Единого центра настроек: Звуковые устройства и микрофон (AudioSettingsTab).
Управление устройствами вывода (eRender), микрофоном (eCapture) и фильтром процессов микшера.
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
    QLineEdit,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.i18n import t
from modules.audio.service import AudioManager
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.config_schema import AppConfig, AudioConfig, load_config, save_config


class AudioSettingsTab(BaseSettingsTab):
    """
    Вкладка настроек аудиоустройств, микрофона и фильтрации процессов AudioMixerView.
    """

    def __init__(
        self,
        audio_manager: Optional[AudioManager] = None,
        config: Optional[AppConfig] = None,
        config_path: Optional[Path | str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.audio_manager = audio_manager if audio_manager is not None else AudioManager()
        self._config_path = config_path
        self._config = config if config is not None else load_config(config_path)
        self._dirty: bool = False
        self._is_loading: bool = False
        self._initial_playback_id: Optional[str] = None
        self._initial_capture_id: Optional[str] = None

        self._init_ui()
        self.reload_devices_and_config()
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

        # 1. Секция вывода (eRender)
        self.grp_output = QGroupBox(container)
        out_vbox = QVBoxLayout(self.grp_output)

        out_form = QFormLayout()
        self.lbl_default_output = QLabel(self.grp_output)
        self.cmb_default_output = QComboBox(self.grp_output)
        self.cmb_default_output.currentIndexChanged.connect(self._mark_dirty)
        out_form.addRow(self.lbl_default_output, self.cmb_default_output)
        out_vbox.addLayout(out_form)

        self.tbl_output_devices = QTableWidget(0, 3, self.grp_output)
        self.tbl_output_devices.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_output_devices.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_output_devices.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_output_devices.setMinimumHeight(130)
        self.tbl_output_devices.itemChanged.connect(self._on_device_item_changed)
        out_vbox.addWidget(self.tbl_output_devices)
        main_layout.addWidget(self.grp_output)

        # 2. Секция микрофона (eCapture)
        self.grp_mic = QGroupBox(container)
        mic_form = QFormLayout(self.grp_mic)

        self.lbl_default_mic = QLabel(self.grp_mic)
        self.cmb_default_mic = QComboBox(self.grp_mic)
        self.cmb_default_mic.currentIndexChanged.connect(self._mark_dirty)
        mic_form.addRow(self.lbl_default_mic, self.cmb_default_mic)

        self.lbl_mic_volume = QLabel(self.grp_mic)
        mic_ctrl_row = QHBoxLayout()
        self.sld_mic_volume = QSlider(Qt.Horizontal, self.grp_mic)
        self.sld_mic_volume.setRange(0, 100)
        self.sld_mic_volume.valueChanged.connect(self._on_mic_slider_changed)

        self.lbl_mic_pct = QLabel("100%", self.grp_mic)
        self.lbl_mic_pct.setMinimumWidth(42)
        self.btn_mic_mute = QPushButton(self.grp_mic)
        self.btn_mic_mute.setProperty("class", "center-action-btn")
        self.btn_mic_mute.clicked.connect(self._on_mic_mute_clicked)

        mic_ctrl_row.addWidget(self.sld_mic_volume, 1)
        mic_ctrl_row.addWidget(self.lbl_mic_pct)
        mic_ctrl_row.addWidget(self.btn_mic_mute)
        mic_form.addRow(self.lbl_mic_volume, mic_ctrl_row)
        main_layout.addWidget(self.grp_mic)

        # 3. Фильтр процессов микшера (hidden_process_names)
        self.grp_filter = QGroupBox(container)
        filter_vbox = QVBoxLayout(self.grp_filter)

        self.lst_hidden_processes = QListWidget(self.grp_filter)
        self.lst_hidden_processes.setMaximumHeight(110)
        filter_vbox.addWidget(self.lst_hidden_processes)

        add_row = QHBoxLayout()
        self.edit_process_name = QLineEdit(self.grp_filter)
        self.btn_add_process = QPushButton(self.grp_filter)
        self.btn_add_process.setProperty("class", "center-action-btn")
        self.btn_add_process.clicked.connect(self._add_hidden_process)
        self.btn_remove_process = QPushButton(self.grp_filter)
        self.btn_remove_process.setProperty("class", "center-action-btn")
        self.btn_remove_process.clicked.connect(self._remove_hidden_process)

        add_row.addWidget(self.edit_process_name, 1)
        add_row.addWidget(self.btn_add_process)
        add_row.addWidget(self.btn_remove_process)
        filter_vbox.addLayout(add_row)

        main_layout.addWidget(self.grp_filter)
        main_layout.addStretch(1)
        disable_wheel_on_inputs(self)

    def reload_devices_and_config(self) -> None:
        self._is_loading = True
        try:
            audio_cfg = self._config.audio
            playback_devices = self.audio_manager.get_playback_devices()
            self._initial_playback_id = self.audio_manager.get_default_playback_device_id()

            self.cmb_default_output.clear()
            self.tbl_output_devices.setRowCount(0)
            for dev in playback_devices:
                self.cmb_default_output.addItem(dev.name, dev.id)
                row = self.tbl_output_devices.rowCount()
                self.tbl_output_devices.insertRow(row)

                name_item = QTableWidgetItem(dev.name)
                name_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                name_item.setData(Qt.UserRole, dev.id)
                self.tbl_output_devices.setItem(row, 0, name_item)

                quick_item = QTableWidgetItem()
                quick_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                quick_item.setCheckState(
                    Qt.Checked if dev.id in audio_cfg.quick_toggle_device_ids else Qt.Unchecked
                )
                self.tbl_output_devices.setItem(row, 1, quick_item)

                hide_item = QTableWidgetItem()
                hide_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                hide_item.setCheckState(
                    Qt.Checked if dev.id in audio_cfg.hidden_device_ids else Qt.Unchecked
                )
                self.tbl_output_devices.setItem(row, 2, hide_item)

            if self._initial_playback_id:
                idx = self.cmb_default_output.findData(self._initial_playback_id)
                if idx >= 0:
                    self.cmb_default_output.setCurrentIndex(idx)

            capture_devices = self.audio_manager.get_capture_devices()
            self._initial_capture_id = (
                audio_cfg.preferred_mic_id or self.audio_manager.get_default_capture_device_id()
            )
            self.cmb_default_mic.clear()
            for mic in capture_devices:
                self.cmb_default_mic.addItem(mic.name, mic.id)
            if self._initial_capture_id:
                m_idx = self.cmb_default_mic.findData(self._initial_capture_id)
                if m_idx >= 0:
                    self.cmb_default_mic.setCurrentIndex(m_idx)

            mic_vol_pct = int(round(self.audio_manager.get_mic_volume() * 100))
            self.sld_mic_volume.setValue(mic_vol_pct)
            self.lbl_mic_pct.setText(f"{mic_vol_pct}%")
            self._update_mic_mute_btn()

            self.lst_hidden_processes.clear()
            for proc_name in audio_cfg.hidden_process_names:
                self.lst_hidden_processes.addItem(proc_name)

            self._set_dirty(False)
        finally:
            self._is_loading = False

    def _on_mic_slider_changed(self, value: int) -> None:
        self.lbl_mic_pct.setText(f"{value}%")
        if not self._is_loading:
            self.audio_manager.set_mic_volume(value / 100.0)

    def _on_mic_mute_clicked(self) -> None:
        self.audio_manager.toggle_mic_mute()
        self._update_mic_mute_btn()

    def _update_mic_mute_btn(self) -> None:
        muted = self.audio_manager.is_mic_muted()
        self.btn_mic_mute.setText(
            t("settings.center.audio.mic_unmute")
            if muted
            else t("settings.center.audio.mic_mute")
        )

    def _add_hidden_process(self) -> None:
        name = self.edit_process_name.text().strip()
        if not name:
            return
        existing = [
            self.lst_hidden_processes.item(i).text().lower()
            for i in range(self.lst_hidden_processes.count())
        ]
        if name.lower() not in existing:
            self.lst_hidden_processes.addItem(name)
            self.edit_process_name.clear()
            self._mark_dirty()

    def _remove_hidden_process(self) -> None:
        row = self.lst_hidden_processes.currentRow()
        if row >= 0:
            self.lst_hidden_processes.takeItem(row)
            self._mark_dirty()

    def _on_device_item_changed(self, _item: QTableWidgetItem) -> None:
        self._mark_dirty()

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self.dirty_changed.emit(dirty)

    def _mark_dirty(self, *_args) -> None:
        if not self._is_loading:
            self._set_dirty(True)

    def is_dirty(self) -> bool:
        return self._dirty

    def build_audio_config(self) -> AudioConfig:
        quick_ids: List[str] = []
        hidden_ids: List[str] = []
        for row in range(self.tbl_output_devices.rowCount()):
            name_item = self.tbl_output_devices.item(row, 0)
            quick_item = self.tbl_output_devices.item(row, 1)
            hide_item = self.tbl_output_devices.item(row, 2)
            dev_id = name_item.data(Qt.UserRole) if name_item else None
            if not dev_id:
                continue
            if quick_item and quick_item.checkState() == Qt.Checked:
                quick_ids.append(dev_id)
            if hide_item and hide_item.checkState() == Qt.Checked:
                hidden_ids.append(dev_id)

        hidden_procs = [
            self.lst_hidden_processes.item(i).text()
            for i in range(self.lst_hidden_processes.count())
        ]
        preferred_mic = self.cmb_default_mic.currentData()

        return AudioConfig(
            hidden_device_ids=hidden_ids,
            quick_toggle_device_ids=quick_ids,
            preferred_mic_id=preferred_mic,
            hidden_process_names=hidden_procs,
            panel_sound_device_id=self._config.audio.panel_sound_device_id,
            panel_sound_volume=self._config.audio.panel_sound_volume,
        )

    def apply_changes(self) -> bool:
        selected_out = self.cmb_default_output.currentData()
        if selected_out and selected_out != self._initial_playback_id:
            if self.audio_manager.set_default_playback_device(selected_out):
                self._initial_playback_id = selected_out

        selected_mic = self.cmb_default_mic.currentData()
        if selected_mic and selected_mic != self._initial_capture_id:
            if self.audio_manager.set_default_capture_device(selected_mic):
                self._initial_capture_id = selected_mic

        latest_cfg = load_config(self._config_path)
        new_audio = self.build_audio_config().model_copy(
            update={
                "panel_sound_device_id": latest_cfg.audio.panel_sound_device_id,
                "panel_sound_volume": latest_cfg.audio.panel_sound_volume,
            }
        )
        updated_cfg = latest_cfg.model_copy(update={"audio": new_audio})
        if not save_config(updated_cfg, self._config_path):
            return False

        self._config = updated_cfg
        self._set_dirty(False)
        bus.audio_config_updated.emit(new_audio.model_dump())
        return True

    def discard_changes(self) -> None:
        self.reload_devices_and_config()

    def retranslate_ui(self) -> None:
        self.grp_output.setTitle(t("settings.center.audio.output_section"))
        self.lbl_default_output.setText(t("settings.center.audio.default_output"))
        self.tbl_output_devices.setHorizontalHeaderLabels([
            t("settings.center.audio.col_device"),
            t("settings.center.audio.col_quick_toggle"),
            t("settings.center.audio.col_hidden"),
        ])

        self.grp_mic.setTitle(t("settings.center.audio.mic_section"))
        self.lbl_default_mic.setText(t("settings.center.audio.default_mic"))
        self.lbl_mic_volume.setText(t("settings.center.audio.mic_volume"))
        self._update_mic_mute_btn()

        self.grp_filter.setTitle(t("settings.center.audio.filter_section"))
        self.edit_process_name.setPlaceholderText(t("settings.center.audio.process_placeholder"))
        self.btn_add_process.setText(t("settings.center.general.add_app"))
        self.btn_remove_process.setText(t("settings.center.general.remove_app"))


__all__ = ["AudioSettingsTab"]
