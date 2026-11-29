"""
Подформы инспектора для системных команд, навигации DuckDeck, макросов и неконфигурированных слотов.
"""
from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QWidget

from core.i18n import t
from modules.deck.editor.styles import INPUT_HEIGHT
from modules.deck.editor.widgets.property_subforms.constants import SCREENSHOT_TARGET_KEYS, SYSTEM_COMMAND_KEYS


class SystemSubform(QWidget):
    """Подформа 5: Все 5 системных команд + опции скриншота при command='screenshot' (28 px)."""

    params_changed = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.combo_cmd = QComboBox(self)
        self.combo_cmd.setFixedHeight(INPUT_HEIGHT)
        self.combo_cmd.setCursor(Qt.PointingHandCursor)
        self.combo_cmd.setFocusPolicy(Qt.NoFocus)
        for key in SYSTEM_COMMAND_KEYS:
            self.combo_cmd.addItem(t(f"deck.editor.inspector.system_commands.{key}"), key)
        self.combo_cmd.currentIndexChanged.connect(self._on_cmd_changed)

        self.combo_screenshot_target = QComboBox(self)
        self.combo_screenshot_target.setFixedHeight(INPUT_HEIGHT)
        self.combo_screenshot_target.setCursor(Qt.PointingHandCursor)
        self.combo_screenshot_target.setFocusPolicy(Qt.NoFocus)
        for key in SCREENSHOT_TARGET_KEYS:
            loc_k = "primary_screen" if key == "primary" else key
            self.combo_screenshot_target.addItem(t(f"deck.editor.inspector.screenshot_targets.{loc_k}"), key)
        self.combo_screenshot_target.currentIndexChanged.connect(self._emit_params)

        self.chk_clipboard = QCheckBox(self)
        self.chk_clipboard.setCursor(Qt.PointingHandCursor)
        self.chk_clipboard.setFocusPolicy(Qt.NoFocus)
        self.chk_clipboard.setChecked(True)
        self.chk_clipboard.stateChanged.connect(self._emit_params)

        layout.addWidget(self.combo_cmd, 1)
        layout.addWidget(self.combo_screenshot_target, 1)
        layout.addWidget(self.chk_clipboard)

        self._sync_screenshot_visibility("toggle_dimmer")
        self.retranslate_ui()

    def _sync_screenshot_visibility(self, cmd: str) -> None:
        is_shot = cmd == "screenshot"
        self.combo_screenshot_target.setVisible(is_shot)
        self.chk_clipboard.setVisible(is_shot)

    def _on_cmd_changed(self, index: int) -> None:
        cmd_key = self.combo_cmd.itemData(index) or SYSTEM_COMMAND_KEYS[0]
        self._sync_screenshot_visibility(cmd_key)
        self._emit_params()

    def _emit_params(self) -> None:
        self.params_changed.emit(self.get_params())

    def get_params(self) -> dict[str, Any]:
        cmd = self.combo_cmd.currentData() or SYSTEM_COMMAND_KEYS[0]
        if cmd == "screenshot":
            return {
                "command": "screenshot",
                "screenshot_target": self.combo_screenshot_target.currentData() or "primary",
                "clipboard": self.chk_clipboard.isChecked(),
            }
        return {"command": cmd}

    def set_params(self, params: dict[str, Any]) -> None:
        cmd = str(params.get("command") or SYSTEM_COMMAND_KEYS[0])
        cmd_aliases = {
            "dimmer": "toggle_dimmer",
            "lock_pc": "lock_workstation",
        }
        cmd = cmd_aliases.get(cmd, cmd)
        if cmd not in SYSTEM_COMMAND_KEYS:
            cmd = SYSTEM_COMMAND_KEYS[0]

        shot_target = str(params.get("screenshot_target") or params.get("target") or "primary")
        if shot_target == "primary_screen":
            shot_target = "primary"
        if shot_target not in SCREENSHOT_TARGET_KEYS:
            shot_target = "primary"
        clipboard = bool(params.get("clipboard", True))

        self.combo_cmd.blockSignals(True)
        self.combo_screenshot_target.blockSignals(True)
        self.chk_clipboard.blockSignals(True)
        try:
            c_idx = self.combo_cmd.findData(cmd)
            self.combo_cmd.setCurrentIndex(c_idx if c_idx >= 0 else 0)
            s_idx = self.combo_screenshot_target.findData(shot_target)
            self.combo_screenshot_target.setCurrentIndex(s_idx if s_idx >= 0 else 0)
            self.chk_clipboard.setChecked(clipboard)
            self._sync_screenshot_visibility(cmd)
        finally:
            self.combo_cmd.blockSignals(False)
            self.combo_screenshot_target.blockSignals(False)
            self.chk_clipboard.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.combo_cmd.blockSignals(True)
        self.combo_screenshot_target.blockSignals(True)
        try:
            for i in range(self.combo_cmd.count()):
                key = self.combo_cmd.itemData(i)
                if key:
                    self.combo_cmd.setItemText(i, t(f"deck.editor.inspector.system_commands.{key}"))
            for i in range(self.combo_screenshot_target.count()):
                key = self.combo_screenshot_target.itemData(i)
                if key:
                    loc_k = "primary_screen" if key == "primary" else key
                    self.combo_screenshot_target.setItemText(i, t(f"deck.editor.inspector.screenshot_targets.{loc_k}"))
        finally:
            self.combo_cmd.blockSignals(False)
            self.combo_screenshot_target.blockSignals(False)
        self.chk_clipboard.setText(t("deck.editor.inspector.fields.copy_to_clipboard"))


class DeckNavSubform(QWidget):
    """Подформа 6: Навигация DuckDeck (28 px)."""

    params_changed = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)
        self.setFocusPolicy(Qt.NoFocus)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.combo_target = QComboBox(self)
        self.combo_target.setFixedHeight(INPUT_HEIGHT)
        self.combo_target.setCursor(Qt.PointingHandCursor)
        self.combo_target.setFocusPolicy(Qt.NoFocus)

        self.NAV_COMMANDS = [
            ("next_page", "deck.editor.inspector.nav_commands.next_page"),
            ("prev_page", "deck.editor.inspector.nav_commands.prev_page"),
            ("goto_page", "deck.editor.inspector.nav_commands.goto_page"),
            ("folder_back", "deck.editor.inspector.nav_commands.folder_back"),
            ("switch_profile", "deck.editor.inspector.nav_commands.switch_profile"),
        ]

        model = self.combo_target.model()
        for idx, (cmd, loc_key) in enumerate(self.NAV_COMMANDS):
            self.combo_target.addItem(t(loc_key), cmd)
            if cmd == "switch_profile" and hasattr(model, "item"):
                item = model.item(idx)
                if item is not None:
                    item.setEnabled(False)

        self.combo_target.currentIndexChanged.connect(self._on_cmd_changed)

        self.edit_page = QLineEdit(self)
        self.edit_page.setProperty("class", "InspectorLineEdit")
        self.edit_page.setFixedHeight(INPUT_HEIGHT)
        self.edit_page.setPlaceholderText(t("deck.editor.inspector.fields.page_id"))
        self.edit_page.textEdited.connect(self._emit_params)
        self.edit_page.setVisible(False)

        layout.addWidget(self.combo_target, 1)
        layout.addWidget(self.edit_page, 1)

    def _on_cmd_changed(self, index: int) -> None:
        cmd = self.combo_target.itemData(index) or "next_page"
        self.edit_page.setVisible(cmd == "goto_page")
        self._emit_params()

    def _emit_params(self) -> None:
        self.params_changed.emit(self.get_params())

    def set_params(self, params: dict[str, Any]) -> None:
        target = params.get("target", "next_page")
        page_id = params.get("page_id") or ""
        self.combo_target.blockSignals(True)
        self.edit_page.blockSignals(True)
        try:
            idx = self.combo_target.findData(target)
            if idx >= 0:
                self.combo_target.setCurrentIndex(idx)
            self.edit_page.setText(str(page_id))
            self.edit_page.setVisible(target == "goto_page")
        finally:
            self.combo_target.blockSignals(False)
            self.edit_page.blockSignals(False)

    def get_params(self) -> dict[str, Any]:
        cmd = self.combo_target.currentData() or "next_page"
        res: dict[str, Any] = {"target": cmd}
        if cmd == "goto_page":
            res["page_id"] = self.edit_page.text().strip()
        return res

    def retranslate_ui(self) -> None:
        self.combo_target.blockSignals(True)
        try:
            for i, (_cmd, loc_key) in enumerate(self.NAV_COMMANDS):
                self.combo_target.setItemText(i, t(loc_key))
        finally:
            self.combo_target.blockSignals(False)
        self.edit_page.setPlaceholderText(t("deck.editor.inspector.fields.page_id"))


class MacroSubform(QWidget):
    """Подформа 7: Заготовка-заглушка будущего редактора макро-цепочек (28 px)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.banner = QFrame(self)
        self.banner.setObjectName("inspectorNoParamsBanner")
        self.banner.setProperty("class", "InspectorNoParamsBanner")

        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(8, 2, 8, 2)
        banner_layout.setSpacing(6)

        self.lbl_icon = QLabel("🔀", self.banner)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        banner_layout.addWidget(self.lbl_icon)

        self.lbl_hint = QLabel(self.banner)
        self.lbl_hint.setObjectName("lblInspectorNoParamsHint")
        self.lbl_hint.setProperty("class", "InspectorFieldHint")
        banner_layout.addWidget(self.lbl_hint, 1)

        layout.addWidget(self.banner)
        self.retranslate_ui()

    def set_params(self, _params: dict[str, Any]) -> None:
        pass

    def retranslate_ui(self) -> None:
        self.lbl_hint.setText(t("deck.editor.inspector.hints.macro_wip"))


class UnconfiguredSubform(QWidget):
    """Подформа 8: Нейтральное состояние неконфигурированного слота (28 px)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(INPUT_HEIGHT)
        self.setFocusPolicy(Qt.NoFocus)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.lbl_hint = QLabel(self)
        self.lbl_hint.setObjectName("lblUnconfiguredHint")
        self.lbl_hint.setStyleSheet("color: #64748b; font-size: 11px; font-style: italic;")
        self.lbl_hint.setText(t("deck.editor.inspector.unconfigured_hint"))
        self.lbl_hint.setFocusPolicy(Qt.NoFocus)

        layout.addWidget(self.lbl_hint, 1)

    def retranslate_ui(self) -> None:
        self.lbl_hint.setText(t("deck.editor.inspector.unconfigured_hint"))
