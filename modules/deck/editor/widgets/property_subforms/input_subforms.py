"""
Подформы инспектора для ввода хоткеев, запуска приложений/ссылок и текстовых шаблонов.
"""
from __future__ import annotations

import os
from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from core.i18n import t
from modules.deck.editor.styles import INPUT_HEIGHT
from modules.deck.editor.widgets.hotkey_capture import HotkeyCaptureButton
from modules.deck.editor.widgets.property_subforms.constants import (
    HOTKEY_MODE_KEYS,
    LAUNCH_KIND_KEYS,
    _format_keys_list,
    _parse_keys_list,
)


class HotkeySubform(QWidget):
    """Подформа 0: Одиночный хоткей или двухпозиционный тумблер (28 px)."""

    params_changed = Signal(dict)
    hotkey_changed = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.combo_mode = QComboBox(self)
        self.combo_mode.setFixedHeight(INPUT_HEIGHT)
        self.combo_mode.setFixedWidth(104)
        self.combo_mode.setCursor(Qt.PointingHandCursor)
        self.combo_mode.setFocusPolicy(Qt.NoFocus)
        for key in HOTKEY_MODE_KEYS:
            self.combo_mode.addItem(t(f"deck.editor.inspector.hotkey_modes.{key}"), key)
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)

        self.btn_hotkey = HotkeyCaptureButton(self)
        self.btn_hotkey.setFocusPolicy(Qt.NoFocus)
        self.btn_hotkey.hotkey_changed.connect(self._on_primary_hotkey_changed)

        self.lbl_arrow = QLabel("⇄", self)
        self.lbl_arrow.setProperty("class", "InspectorFieldLabel")
        self.lbl_arrow.setAlignment(Qt.AlignCenter)
        self.lbl_arrow.setVisible(False)

        self.btn_toggle_hotkey = HotkeyCaptureButton(self)
        self.btn_toggle_hotkey.setFocusPolicy(Qt.NoFocus)
        self.btn_toggle_hotkey.hotkey_changed.connect(self._on_toggle_hotkey_changed)
        self.btn_toggle_hotkey.setVisible(False)

        layout.addWidget(self.combo_mode)
        layout.addWidget(self.btn_hotkey, 1)
        layout.addWidget(self.lbl_arrow)
        layout.addWidget(self.btn_toggle_hotkey, 1)

        self.retranslate_ui()

    def _on_mode_changed(self, _index: int) -> None:
        mode = self.combo_mode.currentData() or "press"
        is_toggle = mode == "toggle"
        self.lbl_arrow.setVisible(is_toggle)
        self.btn_toggle_hotkey.setVisible(is_toggle)
        self._emit_params()

    def _on_primary_hotkey_changed(self, hk: str) -> None:
        self.hotkey_changed.emit(hk)
        self._emit_params()

    def _on_toggle_hotkey_changed(self, _hk: str) -> None:
        self._emit_params()

    def _emit_params(self) -> None:
        self.params_changed.emit(self.get_params())

    def get_hotkey(self) -> str:
        return self.btn_hotkey.get_hotkey()

    def set_hotkey(self, hotkey: str) -> None:
        self.btn_hotkey.blockSignals(True)
        try:
            self.btn_hotkey.set_hotkey(hotkey)
        finally:
            self.btn_hotkey.blockSignals(False)

    def get_params(self) -> dict[str, Any]:
        mode = self.combo_mode.currentData() or "press"
        keys = _parse_keys_list(self.btn_hotkey.get_hotkey())
        toggle_keys = _parse_keys_list(self.btn_toggle_hotkey.get_hotkey()) if mode == "toggle" else []
        return {
            "mode": mode,
            "keys": keys,
            "toggle_keys": toggle_keys,
        }

    def set_params(self, params: dict[str, Any]) -> None:
        mode = str(params.get("mode", "press"))
        if mode not in HOTKEY_MODE_KEYS:
            mode = "press"
        keys = params.get("keys", [])
        toggle_keys = params.get("toggle_keys", [])

        self.combo_mode.blockSignals(True)
        self.btn_hotkey.blockSignals(True)
        self.btn_toggle_hotkey.blockSignals(True)
        try:
            idx = self.combo_mode.findData(mode)
            self.combo_mode.setCurrentIndex(idx if idx >= 0 else 0)
            is_toggle = mode == "toggle"
            self.lbl_arrow.setVisible(is_toggle)
            self.btn_toggle_hotkey.setVisible(is_toggle)
            self.btn_hotkey.set_hotkey(_format_keys_list(keys))
            self.btn_toggle_hotkey.set_hotkey(_format_keys_list(toggle_keys))
        finally:
            self.combo_mode.blockSignals(False)
            self.btn_hotkey.blockSignals(False)
            self.btn_toggle_hotkey.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.combo_mode.blockSignals(True)
        try:
            for i in range(self.combo_mode.count()):
                key = self.combo_mode.itemData(i)
                if key:
                    self.combo_mode.setItemText(i, t(f"deck.editor.inspector.hotkey_modes.{key}"))
        finally:
            self.combo_mode.blockSignals(False)
        self.btn_hotkey.retranslate_ui()
        self.btn_toggle_hotkey.retranslate_ui()


class LaunchSubform(QWidget):
    """Подформа 1: Запуск приложения, файла/папки или веб-ссылки (28 px)."""

    params_changed = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.combo_kind = QComboBox(self)
        self.combo_kind.setFixedHeight(INPUT_HEIGHT)
        self.combo_kind.setFixedWidth(120)
        self.combo_kind.setCursor(Qt.PointingHandCursor)
        self.combo_kind.setFocusPolicy(Qt.NoFocus)
        for key in LAUNCH_KIND_KEYS:
            self.combo_kind.addItem(t(f"deck.editor.inspector.launch_kinds.{key}"), key)
        self.combo_kind.currentIndexChanged.connect(self._on_kind_changed)

        self.edit_target = QLineEdit(self)
        self.edit_target.setProperty("class", "InspectorLineEdit")
        self.edit_target.setFixedHeight(INPUT_HEIGHT)
        self.edit_target.textEdited.connect(self._emit_params)
        self.edit_input = self.edit_target
        self.edit_path = self.edit_target

        self.btn_browse = QPushButton(self)
        self.btn_browse.setProperty("class", "InspectorBrowseButton")
        self.btn_browse.setFixedSize(INPUT_HEIGHT, INPUT_HEIGHT)
        self.btn_browse.setCursor(Qt.PointingHandCursor)
        self.btn_browse.setFocusPolicy(Qt.NoFocus)
        self.btn_browse.clicked.connect(self._on_browse_clicked)

        layout.addWidget(self.combo_kind)
        layout.addWidget(self.edit_target, 1)
        layout.addWidget(self.btn_browse)

        self._sync_kind_ui("app")
        self.retranslate_ui()

    def _sync_kind_ui(self, kind: str) -> None:
        if kind == "url":
            self.edit_target.setPlaceholderText("https://...")
            self.btn_browse.setVisible(False)
        elif kind == "file":
            self.edit_target.setPlaceholderText("C:\\Folder\\Document.pdf")
            self.btn_browse.setVisible(True)
        else:
            self.edit_target.setPlaceholderText("C:\\Program Files\\...")
            self.btn_browse.setVisible(True)

    def _on_kind_changed(self, _index: int) -> None:
        kind = self.combo_kind.currentData() or "app"
        self._sync_kind_ui(kind)
        self._emit_params()

    def _emit_params(self) -> None:
        self.params_changed.emit(self.get_params())

    def _on_browse_clicked(self) -> None:
        kind = self.combo_kind.currentData() or "app"
        if kind == "app":
            file_path, _ = QFileDialog.getOpenFileName(
                self.window(),
                t("deck.editor.inspector.fields.executable"),
                os.path.expandvars("%ProgramFiles%"),
                "Executable (*.exe *.bat *.cmd);;All Files (*.*)",
            )
        else:
            file_path, _ = QFileDialog.getOpenFileName(
                self.window(),
                t("deck.editor.inspector.fields.path"),
                os.path.expanduser("~"),
                "All Files (*.*)",
            )
        if file_path:
            self.edit_target.setText(file_path)
            self._emit_params()

    def get_params(self) -> dict[str, Any]:
        kind = self.combo_kind.currentData() or "app"
        return {
            "kind": kind,
            "target": self.edit_target.text().strip(),
        }

    def set_params(self, params: dict[str, Any]) -> None:
        kind = str(params.get("kind") or "app")
        target_val = str(
            params.get("target")
            or params.get("url")
            or params.get("path")
            or params.get("executable")
            or ""
        )
        if kind not in LAUNCH_KIND_KEYS:
            kind = "url" if target_val.startswith(("http://", "https://")) else "app"

        self.combo_kind.blockSignals(True)
        self.edit_target.blockSignals(True)
        try:
            idx = self.combo_kind.findData(kind)
            self.combo_kind.setCurrentIndex(idx if idx >= 0 else 0)
            self._sync_kind_ui(kind)
            self.edit_target.setText(target_val)
        finally:
            self.combo_kind.blockSignals(False)
            self.edit_target.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.combo_kind.blockSignals(True)
        try:
            for i in range(self.combo_kind.count()):
                key = self.combo_kind.itemData(i)
                if key:
                    self.combo_kind.setItemText(i, t(f"deck.editor.inspector.launch_kinds.{key}"))
        finally:
            self.combo_kind.blockSignals(False)
        self.btn_browse.setText(t("deck.editor.inspector.fields.browse"))


class TextSubform(QWidget):
    """Подформа 4: Поле ввода текстового шаблона + чекбокс Enter (28 px)."""

    params_changed = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.edit_text = QLineEdit(self)
        self.edit_text.setProperty("class", "InspectorLineEdit")
        self.edit_text.setFixedHeight(INPUT_HEIGHT)
        self.edit_text.textEdited.connect(self._emit_params)

        self.chk_enter = QCheckBox(self)
        self.chk_enter.setCursor(Qt.PointingHandCursor)
        self.chk_enter.setFocusPolicy(Qt.NoFocus)
        self.chk_enter.stateChanged.connect(self._emit_params)

        layout.addWidget(self.edit_text, 1)
        layout.addWidget(self.chk_enter)

        self.retranslate_ui()

    def _emit_params(self) -> None:
        self.params_changed.emit(self.get_params())

    def get_params(self) -> dict[str, Any]:
        return {
            "text": self.edit_text.text(),
            "send_enter": self.chk_enter.isChecked(),
        }

    def set_params(self, params: dict[str, Any]) -> None:
        self.edit_text.blockSignals(True)
        self.chk_enter.blockSignals(True)
        try:
            self.edit_text.setText(str(params.get("text", "")))
            self.chk_enter.setChecked(bool(params.get("send_enter", False)))
        finally:
            self.edit_text.blockSignals(False)
            self.chk_enter.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.chk_enter.setText(t("deck.editor.inspector.fields.send_enter"))
