"""
Вкладка 4 Единого центра настроек: Звуковые устройства и микрофон (AudioSettingsTab).
Управление устройствами вывода (eRender), микрофоном (eCapture) и фильтром процессов микшера.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtMultimedia import QAudioDevice, QMediaDevices, QSoundEffect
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
from core.module_registry import resolve_resource_path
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
        self._test_sound_effect: Optional[QSoundEffect] = None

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

        out_top_row = QHBoxLayout()
        out_form = QFormLayout()
        self.lbl_default_output = QLabel(self.grp_output)
        self.cmb_default_output = QComboBox(self.grp_output)
        self.cmb_default_output.currentIndexChanged.connect(self._mark_dirty)
        out_form.addRow(self.lbl_default_output, self.cmb_default_output)

        self.btn_refresh_devices = QPushButton(self.grp_output)
        self.btn_refresh_devices.setProperty("class", "center-action-btn")
        self.btn_refresh_devices.setCursor(Qt.PointingHandCursor)
        self.btn_refresh_devices.clicked.connect(self.refresh_devices)

        out_top_row.addLayout(out_form, 1)
        out_top_row.addWidget(self.btn_refresh_devices)
        out_vbox.addLayout(out_top_row)

        self.tbl_output_devices = QTableWidget(0, 3, self.grp_output)
        self.tbl_output_devices.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_output_devices.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_output_devices.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_output_devices.setMinimumHeight(130)
        self.tbl_output_devices.itemChanged.connect(self._on_device_item_changed)
        out_vbox.addWidget(self.tbl_output_devices)
        main_layout.addWidget(self.grp_output)

        # 2. Средний ряд (50/50): Микрофон (слева) и Звук панели и интерфейса (справа)
        mid_row = QHBoxLayout()
        mid_row.setSpacing(14)

        self.grp_mic = QGroupBox(container)
        mic_vbox = QVBoxLayout(self.grp_mic)
        mic_vbox.setSpacing(8)

        self.lbl_default_mic = QLabel(self.grp_mic)
        self.cmb_default_mic = QComboBox(self.grp_mic)
        self.cmb_default_mic.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_default_mic.currentIndexChanged.connect(self._mark_dirty)
        mic_vbox.addWidget(self.lbl_default_mic)
        mic_vbox.addWidget(self.cmb_default_mic)

        self.lbl_mic_volume = QLabel(self.grp_mic)
        mic_ctrl_row = QHBoxLayout()
        mic_ctrl_row.setSpacing(8)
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
        mic_vbox.addWidget(self.lbl_mic_volume)
        mic_vbox.addLayout(mic_ctrl_row)
        mic_vbox.addStretch(1)

        self.grp_panel_sound = QGroupBox(container)
        panel_sound_vbox = QVBoxLayout(self.grp_panel_sound)
        panel_sound_vbox.setSpacing(8)

        self.lbl_panel_sound_device = QLabel(self.grp_panel_sound)
        self.cmb_panel_sound_device = QComboBox(self.grp_panel_sound)
        self.cmb_panel_sound_device.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self._populate_panel_sound_devices()
        self.cmb_panel_sound_device.currentIndexChanged.connect(self._mark_dirty)
        panel_sound_vbox.addWidget(self.lbl_panel_sound_device)
        panel_sound_vbox.addWidget(self.cmb_panel_sound_device)

        self.lbl_panel_sound_volume = QLabel(self.grp_panel_sound)
        panel_vol_row = QHBoxLayout()
        panel_vol_row.setSpacing(10)
        self.sld_panel_sound_volume = QSlider(Qt.Horizontal, self.grp_panel_sound)
        self.sld_panel_sound_volume.setRange(0, 100)
        self.sld_panel_sound_volume.valueChanged.connect(self._on_panel_sound_volume_changed)
        self.lbl_panel_sound_volume_pct = QLabel("80%", self.grp_panel_sound)
        self.lbl_panel_sound_volume_pct.setMinimumWidth(36)
        self.lbl_panel_sound_volume_pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.btn_test_panel_sound = QPushButton(self.grp_panel_sound)
        self.btn_test_panel_sound.setProperty("class", "center-action-btn")
        self.btn_test_panel_sound.setCursor(Qt.PointingHandCursor)
        self.btn_test_panel_sound.clicked.connect(self._on_test_panel_sound)

        # TODO: Заглушка для будущего редактора звуков интерфейса (кастомизация звуков нажатий, загрузка своих WAV)
        self.btn_panel_sound_settings = QPushButton("⚙", self.grp_panel_sound)
        self.btn_panel_sound_settings.setProperty("class", "center-icon-btn")
        self.btn_panel_sound_settings.setCursor(Qt.PointingHandCursor)
        self.btn_panel_sound_settings.clicked.connect(self._on_panel_sound_editor_stub)

        panel_vol_row.addWidget(self.sld_panel_sound_volume, 1)
        panel_vol_row.addWidget(self.lbl_panel_sound_volume_pct)
        panel_vol_row.addWidget(self.btn_test_panel_sound)
        panel_vol_row.addWidget(self.btn_panel_sound_settings)
        panel_sound_vbox.addWidget(self.lbl_panel_sound_volume)
        panel_sound_vbox.addLayout(panel_vol_row)
        panel_sound_vbox.addStretch(1)

        mid_row.addWidget(self.grp_mic, 1)
        mid_row.addWidget(self.grp_panel_sound, 1)
        main_layout.addLayout(mid_row)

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

        session_row = QHBoxLayout()
        self.cmb_active_sessions = QComboBox(self.grp_filter)
        self.cmb_active_sessions.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.btn_add_session_process = QPushButton(self.grp_filter)
        self.btn_add_session_process.setProperty("class", "center-action-btn")
        self.btn_add_session_process.setCursor(Qt.PointingHandCursor)
        self.btn_add_session_process.clicked.connect(self._add_selected_session_process)
        session_row.addWidget(self.cmb_active_sessions, 1)
        session_row.addWidget(self.btn_add_session_process)
        filter_vbox.addLayout(session_row)

        main_layout.addWidget(self.grp_filter)
        main_layout.addStretch(1)
        disable_wheel_on_inputs(self)

    def reload_devices_and_config(self) -> None:
        self._is_loading = True
        try:
            audio_cfg = self._config.audio
            self._initial_playback_id = self.audio_manager.get_default_playback_device_id()
            self._initial_capture_id = (
                audio_cfg.preferred_mic_id or self.audio_manager.get_default_capture_device_id()
            )

            self._populate_playback_and_capture_devices(
                selected_out_id=self._initial_playback_id,
                selected_mic_id=self._initial_capture_id,
                quick_ids=set(audio_cfg.quick_toggle_device_ids),
                hidden_ids=set(audio_cfg.hidden_device_ids),
            )

            mic_vol_pct = int(round(self.audio_manager.get_mic_volume() * 100))
            self.sld_mic_volume.setValue(mic_vol_pct)
            self.lbl_mic_pct.setText(f"{mic_vol_pct}%")
            self._update_mic_mute_btn()

            self.lst_hidden_processes.clear()
            for proc_name in audio_cfg.hidden_process_names:
                self.lst_hidden_processes.addItem(proc_name)

            self._populate_panel_sound_devices(selected_dev_id=audio_cfg.panel_sound_device_id)
            self.sld_panel_sound_volume.setValue(int(audio_cfg.panel_sound_volume))
            self.lbl_panel_sound_volume_pct.setText(f"{int(audio_cfg.panel_sound_volume)}%")

            self._populate_active_sessions()
            self._set_dirty(False)
        finally:
            self._is_loading = False

    def refresh_devices(self) -> None:
        """Перечитывает аудиоустройства и активные сессии с сохранением текущих несохранённых выборов."""
        selected_out = self.cmb_default_output.currentData()
        selected_mic = self.cmb_default_mic.currentData()
        selected_panel_sound = self.cmb_panel_sound_device.currentData()

        quick_ids: set[str] = set()
        hidden_ids: set[str] = set()
        for row in range(self.tbl_output_devices.rowCount()):
            name_item = self.tbl_output_devices.item(row, 0)
            quick_item = self.tbl_output_devices.item(row, 1)
            hide_item = self.tbl_output_devices.item(row, 2)
            dev_id = name_item.data(Qt.UserRole) if name_item else None
            if not dev_id:
                continue
            if quick_item and quick_item.checkState() == Qt.Checked:
                quick_ids.add(dev_id)
            if hide_item and hide_item.checkState() == Qt.Checked:
                hidden_ids.add(dev_id)

        self._is_loading = True
        try:
            self._populate_playback_and_capture_devices(
                selected_out_id=selected_out,
                selected_mic_id=selected_mic,
                quick_ids=quick_ids,
                hidden_ids=hidden_ids,
            )
            self._populate_panel_sound_devices(selected_dev_id=selected_panel_sound)
            self._populate_active_sessions()
        finally:
            self._is_loading = False

    def _populate_playback_and_capture_devices(
        self,
        selected_out_id: Optional[str],
        selected_mic_id: Optional[str],
        quick_ids: set[str],
        hidden_ids: set[str],
    ) -> None:
        playback_devices = self.audio_manager.get_playback_devices()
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
            quick_item.setCheckState(Qt.Checked if dev.id in quick_ids else Qt.Unchecked)
            self.tbl_output_devices.setItem(row, 1, quick_item)

            hide_item = QTableWidgetItem()
            hide_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            hide_item.setCheckState(Qt.Checked if dev.id in hidden_ids else Qt.Unchecked)
            self.tbl_output_devices.setItem(row, 2, hide_item)

        if selected_out_id:
            idx = self.cmb_default_output.findData(selected_out_id)
            if idx >= 0:
                self.cmb_default_output.setCurrentIndex(idx)

        capture_devices = self.audio_manager.get_capture_devices()
        self.cmb_default_mic.clear()
        for mic in capture_devices:
            self.cmb_default_mic.addItem(mic.name, mic.id)
        if selected_mic_id:
            m_idx = self.cmb_default_mic.findData(selected_mic_id)
            if m_idx >= 0:
                self.cmb_default_mic.setCurrentIndex(m_idx)

    def _populate_panel_sound_devices(self, selected_dev_id: Optional[str] = None) -> None:
        self.cmb_panel_sound_device.clear()
        self.cmb_panel_sound_device.addItem(t("settings.center.general.panel_sound_default"), None)
        try:
            for dev in QMediaDevices.audioOutputs():
                dev_id = bytes(dev.id()).decode("utf-8", errors="ignore")
                if dev_id:
                    self.cmb_panel_sound_device.addItem(dev.description(), dev_id)
        except Exception:
            pass
        if selected_dev_id:
            snd_idx = self.cmb_panel_sound_device.findData(selected_dev_id)
            if snd_idx < 0:
                self.cmb_panel_sound_device.addItem(selected_dev_id, selected_dev_id)
                snd_idx = self.cmb_panel_sound_device.findData(selected_dev_id)
            self.cmb_panel_sound_device.setCurrentIndex(max(0, snd_idx))
        else:
            self.cmb_panel_sound_device.setCurrentIndex(0)

    def _populate_active_sessions(self) -> None:
        self.cmb_active_sessions.clear()
        seen: set[str] = set()
        try:
            sessions = self.audio_manager.get_sessions()
        except Exception:
            sessions = []

        for s in sessions:
            proc = (getattr(s, "process_name", "") or "").strip()
            if not proc or proc.lower() in seen:
                continue
            seen.add(proc.lower())
            disp_name = (getattr(s, "name", "") or "").strip()
            label = f"{disp_name} ({proc})" if disp_name and disp_name.lower() != proc.lower() else proc
            self.cmb_active_sessions.addItem(label, proc)

        if self.cmb_active_sessions.count() == 0:
            self.cmb_active_sessions.addItem(t("settings.center.audio.no_active_sessions"), None)
            self.btn_add_session_process.setEnabled(False)
        else:
            self.btn_add_session_process.setEnabled(True)

    def _on_panel_sound_volume_changed(self, value: int) -> None:
        self.lbl_panel_sound_volume_pct.setText(f"{value}%")
        self._mark_dirty()

    @staticmethod
    def _resolve_audio_output_device(device_id: Optional[str]) -> Optional[QAudioDevice]:
        try:
            if not device_id:
                default_dev = QMediaDevices.defaultAudioOutput()
                return default_dev if not default_dev.isNull() else None
            for dev in QMediaDevices.audioOutputs():
                dev_id = bytes(dev.id()).decode("utf-8", errors="ignore")
                if dev_id == device_id or dev.description() == device_id:
                    return dev
        except Exception:
            pass
        return None

    def _on_panel_sound_editor_stub(self) -> None:
        """Заглушка для будущего редактора звуков нажатий и загрузки пользовательских WAV."""
        return None

    def _on_test_panel_sound(self) -> None:
        """Воспроизвести тестовый звук интерфейса с выбранным устройством и громкостью."""
        sound_path = resolve_resource_path("resources/deck/sounds/button_click.wav")
        if not sound_path or not Path(sound_path).is_file():
            return
        if self._test_sound_effect is None:
            self._test_sound_effect = QSoundEffect(self)
        dev = self._resolve_audio_output_device(self.cmb_panel_sound_device.currentData())
        if dev is not None and not dev.isNull():
            try:
                self._test_sound_effect.setAudioDevice(dev)
            except Exception:
                pass
        target_url = QUrl.fromLocalFile(sound_path)
        if self._test_sound_effect.source() != target_url:
            self._test_sound_effect.setSource(target_url)
        self._test_sound_effect.setVolume(max(0.0, min(1.0, self.sld_panel_sound_volume.value() / 100.0)))
        self._test_sound_effect.play()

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
        self._append_hidden_process_name(name)
        self.edit_process_name.clear()

    def _add_selected_session_process(self) -> None:
        proc = self.cmb_active_sessions.currentData()
        if not proc:
            return
        self._append_hidden_process_name(str(proc).strip())

    def _append_hidden_process_name(self, name: str) -> None:
        if not name:
            return
        existing = [
            self.lst_hidden_processes.item(i).text().lower()
            for i in range(self.lst_hidden_processes.count())
        ]
        if name.lower() not in existing:
            self.lst_hidden_processes.addItem(name)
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
            panel_sound_device_id=self.cmb_panel_sound_device.currentData(),
            panel_sound_volume=self.sld_panel_sound_volume.value(),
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
        new_audio = self.build_audio_config()
        updated_cfg = latest_cfg.model_copy(update={"audio": new_audio})
        if not save_config(updated_cfg, self._config_path):
            return False

        self._config = updated_cfg
        self._set_dirty(False)
        bus.audio_config_updated.emit(new_audio.model_dump())
        return True

    def discard_changes(self) -> None:
        self._config = load_config(self._config_path)
        self.reload_devices_and_config()

    def retranslate_ui(self) -> None:
        self.grp_output.setTitle(t("settings.center.audio.output_section"))
        self.lbl_default_output.setText(t("settings.center.audio.default_output"))
        self.btn_refresh_devices.setText(t("settings.center.audio.refresh_devices"))
        self.tbl_output_devices.setHorizontalHeaderLabels([
            t("settings.center.audio.col_device"),
            t("settings.center.audio.col_quick_toggle"),
            t("settings.center.audio.col_hidden"),
        ])

        self.grp_mic.setTitle(t("settings.center.audio.mic_section"))
        self.lbl_default_mic.setText(t("settings.center.audio.default_mic"))
        self.lbl_mic_volume.setText(t("settings.center.audio.mic_volume"))
        self._update_mic_mute_btn()

        self.grp_panel_sound.setTitle(t("settings.center.general.panel_sound_title"))
        self.lbl_panel_sound_device.setText(t("settings.center.general.panel_sound_device"))
        if self.cmb_panel_sound_device.count() > 0:
            self.cmb_panel_sound_device.setItemText(0, t("settings.center.general.panel_sound_default"))
        self.lbl_panel_sound_volume.setText(t("settings.center.general.panel_sound_volume"))
        self.btn_test_panel_sound.setText(t("settings.center.audio.test_panel_sound"))
        self.btn_panel_sound_settings.setToolTip(t("settings.center.audio.panel_sound_editor_todo"))

        self.grp_filter.setTitle(t("settings.center.audio.filter_section"))
        self.edit_process_name.setPlaceholderText(t("settings.center.audio.process_placeholder"))
        self.btn_add_process.setText(t("settings.center.general.add_app"))
        self.btn_remove_process.setText(t("settings.center.general.remove_app"))
        self.btn_add_session_process.setText(t("settings.center.audio.add_from_session"))
        if self.cmb_active_sessions.count() == 1 and self.cmb_active_sessions.itemData(0) is None:
            self.cmb_active_sessions.setItemText(0, t("settings.center.audio.no_active_sessions"))

    def cleanup(self) -> None:
        if self._test_sound_effect is not None:
            try:
                self._test_sound_effect.stop()
                self._test_sound_effect.deleteLater()
            except Exception:
                pass
            self._test_sound_effect = None
        super().cleanup()


__all__ = ["AudioSettingsTab"]
