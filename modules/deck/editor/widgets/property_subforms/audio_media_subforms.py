"""
Подформы инспектора для аудиоподсистемы и мультимедийных команд Windows.
"""
from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QWidget

from core.i18n import t
from modules.deck.editor.styles import INPUT_HEIGHT
from modules.deck.editor.widgets.property_subforms.constants import (
    AUDIO_CATEGORY_KEYS,
    AUDIO_DEVICE_MODE_KEYS,
    MEDIA_COMMAND_KEYS,
    VOLUME_ACTION_KEYS,
    VOLUME_TARGET_KEYS,
)


class AudioSubform(QWidget):
    """
    Подформа 2: Единая панель аудиоподсистемы (28 px).
    Переключатель режима: 'Громкость / Mute' | 'Аудиоустройство'.
    Список аудиоустройств передается через Dependency Injection (set_audio_devices).
    """

    params_changed = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)
        self._audio_devices: list[tuple[str, str]] = []

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.combo_category = QComboBox(self)
        self.combo_category.setFixedHeight(INPUT_HEIGHT)
        self.combo_category.setFixedWidth(130)
        self.combo_category.setCursor(Qt.PointingHandCursor)
        self.combo_category.setFocusPolicy(Qt.NoFocus)
        for key in AUDIO_CATEGORY_KEYS:
            self.combo_category.addItem(t(f"deck.editor.inspector.audio_categories.{key}"), key)
        self.combo_category.currentIndexChanged.connect(self._on_category_changed)

        # Группа громкости / Mute
        self.combo_target = QComboBox(self)
        self.combo_target.setFixedHeight(INPUT_HEIGHT)
        self.combo_target.setCursor(Qt.PointingHandCursor)
        self.combo_target.setFocusPolicy(Qt.NoFocus)
        for key in VOLUME_TARGET_KEYS:
            loc_k = "microphone" if key == "mic" else key
            self.combo_target.addItem(t(f"deck.editor.inspector.volume_targets.{loc_k}"), key)
        self.combo_target.currentIndexChanged.connect(self._emit_params)

        self.combo_action = QComboBox(self)
        self.combo_action.setFixedHeight(INPUT_HEIGHT)
        self.combo_action.setCursor(Qt.PointingHandCursor)
        self.combo_action.setFocusPolicy(Qt.NoFocus)
        for key in VOLUME_ACTION_KEYS:
            self.combo_action.addItem(t(f"deck.editor.inspector.volume_actions.{key}"), key)
        self.combo_action.currentIndexChanged.connect(self._emit_params)

        # Группа переключения / выбора устройства
        self.combo_dev_mode = QComboBox(self)
        self.combo_dev_mode.setFixedHeight(INPUT_HEIGHT)
        self.combo_dev_mode.setCursor(Qt.PointingHandCursor)
        self.combo_dev_mode.setFocusPolicy(Qt.NoFocus)
        for key in AUDIO_DEVICE_MODE_KEYS:
            loc_k = "specific" if key == "set" else key
            self.combo_dev_mode.addItem(t(f"deck.editor.inspector.audio_modes.{loc_k}"), key)
        self.combo_dev_mode.currentIndexChanged.connect(self._on_dev_mode_changed)

        self.combo_device = QComboBox(self)
        self.combo_device.setFixedHeight(INPUT_HEIGHT)
        self.combo_device.setCursor(Qt.PointingHandCursor)
        self.combo_device.setFocusPolicy(Qt.NoFocus)
        self.combo_device.currentIndexChanged.connect(self._emit_params)

        layout.addWidget(self.combo_category)
        layout.addWidget(self.combo_target, 1)
        layout.addWidget(self.combo_action, 1)
        layout.addWidget(self.combo_dev_mode, 1)
        layout.addWidget(self.combo_device, 1)

        self._sync_visibility()
        self.retranslate_ui()

    def set_audio_devices(self, devices: list[tuple[str, str]]) -> None:
        """DI-метод передачи списка доступных устройств [(device_id, name)]."""
        self._audio_devices = list(devices) if devices else []
        current_id = self.combo_device.currentData()
        self.combo_device.blockSignals(True)
        try:
            self.combo_device.clear()
            if not self._audio_devices:
                self.combo_device.addItem(t("deck.editor.inspector.fields.select_device"), "")
            else:
                for dev_id, dev_name in self._audio_devices:
                    self.combo_device.addItem(dev_name, dev_id)
                if current_id:
                    idx = self.combo_device.findData(current_id)
                    if idx >= 0:
                        self.combo_device.setCurrentIndex(idx)
        finally:
            self.combo_device.blockSignals(False)

    def _sync_visibility(self) -> None:
        cat = self.combo_category.currentData() or "volume"
        is_vol = cat == "volume"
        self.combo_target.setVisible(is_vol)
        self.combo_action.setVisible(is_vol)
        self.combo_dev_mode.setVisible(not is_vol)
        dev_mode = self.combo_dev_mode.currentData() or "toggle"
        self.combo_device.setVisible((not is_vol) and (dev_mode == "set"))

    def _on_category_changed(self, _index: int) -> None:
        self._sync_visibility()
        self._emit_params()

    def _on_dev_mode_changed(self, _index: int) -> None:
        self._sync_visibility()
        self._emit_params()

    def _emit_params(self) -> None:
        self.params_changed.emit(self.get_params())

    def get_params(self) -> dict[str, Any]:
        cat = self.combo_category.currentData() or "volume"
        if cat == "device":
            mode = self.combo_dev_mode.currentData() or "toggle"
            if mode == "set":
                return {
                    "target": "device",
                    "command": "set_device",
                    "mode": "set",
                    "target_device_id": self.combo_device.currentData() or None,
                }
            return {
                "target": "device",
                "command": "toggle_device",
                "mode": "toggle",
                "devices": ["Наушники", "Динамики"],
            }
        target = self.combo_target.currentData() or "master"
        cmd = self.combo_action.currentData() or "toggle_mute"
        return {
            "target": target,
            "command": cmd,
            "step_percent": 5,
        }

    def set_params(self, params: dict[str, Any]) -> None:
        raw_target = str(params.get("target") or "master")
        if raw_target == "microphone":
            raw_target = "mic"
        raw_cmd = str(params.get("command") or "toggle_mute")
        if raw_cmd == "step":
            step = int(params.get("step_percent", 5))
            raw_cmd = "volume_up" if step >= 0 else "volume_down"

        is_device = raw_target == "device" or raw_cmd in ("toggle_device", "set_device")
        cat = "device" if is_device else "volume"

        self.combo_category.blockSignals(True)
        self.combo_target.blockSignals(True)
        self.combo_action.blockSignals(True)
        self.combo_dev_mode.blockSignals(True)
        self.combo_device.blockSignals(True)
        try:
            cat_idx = self.combo_category.findData(cat)
            self.combo_category.setCurrentIndex(cat_idx if cat_idx >= 0 else 0)

            if is_device:
                dev_mode = "set" if (params.get("mode") == "set" or raw_cmd == "set_device") else "toggle"
                m_idx = self.combo_dev_mode.findData(dev_mode)
                self.combo_dev_mode.setCurrentIndex(m_idx if m_idx >= 0 else 0)
                dev_id = params.get("target_device_id")
                if dev_id:
                    d_idx = self.combo_device.findData(dev_id)
                    if d_idx >= 0:
                        self.combo_device.setCurrentIndex(d_idx)
                    else:
                        self.combo_device.addItem(str(dev_id), dev_id)
                        self.combo_device.setCurrentIndex(self.combo_device.count() - 1)
            else:
                t_idx = self.combo_target.findData(raw_target)
                self.combo_target.setCurrentIndex(t_idx if t_idx >= 0 else 1)
                a_idx = self.combo_action.findData(raw_cmd)
                self.combo_action.setCurrentIndex(a_idx if a_idx >= 0 else 0)

            self._sync_visibility()
        finally:
            self.combo_category.blockSignals(False)
            self.combo_target.blockSignals(False)
            self.combo_action.blockSignals(False)
            self.combo_dev_mode.blockSignals(False)
            self.combo_device.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.combo_category.blockSignals(True)
        self.combo_target.blockSignals(True)
        self.combo_action.blockSignals(True)
        self.combo_dev_mode.blockSignals(True)
        try:
            for i in range(self.combo_category.count()):
                k = self.combo_category.itemData(i)
                if k:
                    self.combo_category.setItemText(i, t(f"deck.editor.inspector.audio_categories.{k}"))
            for i in range(self.combo_target.count()):
                k = self.combo_target.itemData(i)
                if k:
                    loc_k = "microphone" if k == "mic" else k
                    self.combo_target.setItemText(i, t(f"deck.editor.inspector.volume_targets.{loc_k}"))
            for i in range(self.combo_action.count()):
                k = self.combo_action.itemData(i)
                if k:
                    self.combo_action.setItemText(i, t(f"deck.editor.inspector.volume_actions.{k}"))
            for i in range(self.combo_dev_mode.count()):
                k = self.combo_dev_mode.itemData(i)
                if k:
                    loc_k = "specific" if k == "set" else k
                    self.combo_dev_mode.setItemText(i, t(f"deck.editor.inspector.audio_modes.{loc_k}"))
        finally:
            self.combo_category.blockSignals(False)
            self.combo_target.blockSignals(False)
            self.combo_action.blockSignals(False)
            self.combo_dev_mode.blockSignals(False)


class MediaSubform(QWidget):
    """Подформа 3: Выбор мультимедийной команды Windows (28 px)."""

    params_changed = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.combo_cmd = QComboBox(self)
        self.combo_cmd.setFixedHeight(INPUT_HEIGHT)
        self.combo_cmd.setCursor(Qt.PointingHandCursor)
        self.combo_cmd.setFocusPolicy(Qt.NoFocus)
        for key in MEDIA_COMMAND_KEYS:
            self.combo_cmd.addItem(t(f"deck.editor.inspector.media_commands.{key}"), key)
        self.combo_cmd.currentIndexChanged.connect(self._on_cmd_changed)

        layout.addWidget(self.combo_cmd)
        self.retranslate_ui()

    def _on_cmd_changed(self, index: int) -> None:
        cmd_key = self.combo_cmd.itemData(index) or MEDIA_COMMAND_KEYS[0]
        self.params_changed.emit({"command": cmd_key})

    def get_params(self) -> dict[str, Any]:
        return {"command": self.combo_cmd.currentData() or MEDIA_COMMAND_KEYS[0]}

    def set_params(self, params: dict[str, Any]) -> None:
        cmd = params.get("command", MEDIA_COMMAND_KEYS[0])
        self.combo_cmd.blockSignals(True)
        try:
            idx = self.combo_cmd.findData(cmd)
            if idx >= 0:
                self.combo_cmd.setCurrentIndex(idx)
        finally:
            self.combo_cmd.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.combo_cmd.blockSignals(True)
        try:
            for i in range(self.combo_cmd.count()):
                key = self.combo_cmd.itemData(i)
                if key:
                    self.combo_cmd.setItemText(i, t(f"deck.editor.inspector.media_commands.{key}"))
        finally:
            self.combo_cmd.blockSignals(False)
