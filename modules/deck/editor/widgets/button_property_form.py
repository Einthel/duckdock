"""
Форма инспектора свойств кнопки (ButtonPropertyForm).
Включает шапку с категорией, кнопками тестирования ▶ и очистки 🗑️, плитку превью иконки (84x84 px),
палитру акцентных цветов ColorAccentPicker (5 неоновых свотчей), поля Title, Actions (8 примитивов)
и динамический стек из 8 чистых подформ параметров QStackedLayout + UnconfiguredSubform.
Строго соблюдает бюджет высоты INSPECTOR_HEIGHT (260 px), Qt.NoFocus и In-place Retranslate.
"""
from __future__ import annotations

import os
from typing import Any, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from core.i18n import t
from modules.deck.editor.dto import ButtonSlotDTO
from modules.deck.editor.styles import (
    FORM_LABEL_WIDTH,
    INPUT_HEIGHT,
    INSPECTOR_HEIGHT,
)
from modules.deck.editor.widgets.font_popover import FontCustomizationPopover
from modules.deck.editor.widgets.key_preview_tile import KeyPreviewTile
from modules.deck.editor.widgets.property_subforms import (
    ACCENT_COLORS,
    ACTION_PRIMITIVE_KEYS,
    AUDIO_CATEGORY_KEYS,
    AUDIO_DEVICE_MODE_KEYS,
    CLICK_SOUND_KEYS,
    HOTKEY_MODE_KEYS,
    LAUNCH_KIND_KEYS,
    MEDIA_COMMAND_KEYS,
    SCREENSHOT_TARGET_KEYS,
    STATUS_SOURCE_KEYS,
    SYSTEM_COMMAND_KEYS,
    VOLUME_ACTION_KEYS,
    VOLUME_TARGET_KEYS,
    AudioSubform,
    ColorAccentPicker,
    DeckNavSubform,
    HotkeySubform,
    LaunchSubform,
    MacroSubform,
    MediaSubform,
    MultimediaSubform,
    NoParamsSubform,
    PathUrlSubform,
    SystemSubform,
    TextMacroSubform,
    TextSubform,
    UnconfiguredSubform,
    _format_keys_list,
    _parse_keys_list,
    default_params_for_type,
    resolve_subform_route,
)


class ButtonPropertyForm(QWidget):
    """
    Форма редактирования свойств кнопки сетки DuckDeck (0..9).
    Содержит 8 чистых подформ под 8 базовых примитивов + UnconfiguredSubform (index 8).
    """

    property_changed = Signal(str, object)
    delete_requested = Signal()
    test_action_requested = Signal(int)
    save_to_library_requested = Signal()
    font_settings_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("buttonPropertyForm")
        self.setFixedHeight(INSPECTOR_HEIGHT)

        self._slot_index: int = 0
        self._current_category_raw: str = "System: Hotkey"
        self._current_font_size: int = 11
        self._current_font_color: str = "#d4d4d8"
        self._current_text_alignment: str = "bottom"
        self._current_hide_title: bool = False
        self._font_popover: Optional[Any] = None
        self._sound_override_path: Optional[str] = None
        self._is_unconfigured: bool = False

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(12, 10, 12, 14)
        root_layout.setSpacing(8)

        # 1. Шапка формы
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        self.lbl_category = QLabel(self._current_category_raw, self)
        self.lbl_category.setObjectName("lblInspectorCategory")
        self.lbl_category.setProperty("class", "InspectorCategoryLabel")

        self.btn_save_to_library = QPushButton("⭐", self)
        self.btn_save_to_library.setObjectName("btnSaveToLibrary")
        self.btn_save_to_library.setProperty("class", "InspectorSaveToLibraryButton")
        self.btn_save_to_library.setFixedSize(28, 28)
        self.btn_save_to_library.setCursor(Qt.PointingHandCursor)
        self.btn_save_to_library.setFocusPolicy(Qt.NoFocus)
        self.btn_save_to_library.clicked.connect(self.save_to_library_requested.emit)

        self.btn_test = QPushButton("▶", self)
        self.btn_test.setObjectName("btnInspectorTest")
        self.btn_test.setProperty("class", "InspectorTestButton")
        self.btn_test.setFixedSize(28, 28)
        self.btn_test.setCursor(Qt.PointingHandCursor)
        self.btn_test.setFocusPolicy(Qt.NoFocus)
        self.btn_test.clicked.connect(lambda: self.test_action_requested.emit(self._slot_index))

        self.btn_delete = QPushButton("🗑️", self)
        self.btn_delete.setObjectName("btnInspectorDelete")
        self.btn_delete.setProperty("class", "InspectorDeleteButton")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFocusPolicy(Qt.NoFocus)
        self.btn_delete.clicked.connect(self._on_delete_clicked)

        header_layout.addWidget(self.lbl_category)
        header_layout.addStretch(1)
        header_layout.addWidget(self.btn_save_to_library)
        header_layout.addWidget(self.btn_test)
        header_layout.addWidget(self.btn_delete)
        root_layout.addLayout(header_layout)

        # Разделитель HLine
        separator = QFrame(self)
        separator.setObjectName("formSeparator")
        separator.setProperty("class", "FormSeparator")
        separator.setFrameShape(QFrame.HLine)
        separator.setFrameShadow(QFrame.Plain)
        separator.setFixedHeight(1)
        root_layout.addWidget(separator)

        # 2. Содержимое формы
        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(0, 2, 0, 2)
        content_layout.setSpacing(12)

        # Левая колонка: Превью-плитка + Стрип цвета акцента
        left_preview_layout = QVBoxLayout()
        left_preview_layout.setContentsMargins(0, 0, 0, 0)
        left_preview_layout.setSpacing(6)
        left_preview_layout.setAlignment(Qt.AlignTop)

        self.preview_tile = KeyPreviewTile(self)
        self.preview_tile.tile_clicked.connect(lambda: self.property_changed.emit("icon_clicked", None))
        self.preview_tile.add_icon_clicked.connect(lambda: self.property_changed.emit("load_image", None))
        self.preview_tile.icon_menu_clicked.connect(lambda: self.property_changed.emit("icon_menu", None))
        self.preview_tile.open_library_requested.connect(self._open_icon_library_dialog)
        self.preview_tile.icon_selected.connect(self._on_icon_selected_directly)
        left_preview_layout.addWidget(self.preview_tile)

        self.accent_picker = ColorAccentPicker(self)
        self.accent_picker.color_selected.connect(self._on_color_accent_changed)
        left_preview_layout.addWidget(self.accent_picker)

        content_layout.addLayout(left_preview_layout)

        self.vertical_separator = QFrame(self)
        self.vertical_separator.setObjectName("formVerticalSeparator")
        self.vertical_separator.setFrameShape(QFrame.VLine)
        self.vertical_separator.setFrameShadow(QFrame.Plain)
        self.vertical_separator.setFixedWidth(1)
        content_layout.addWidget(self.vertical_separator)

        # Справа: сетка параметров (Title, Actions, Params Stack, Live Status & Sound)
        fields_grid = QGridLayout()
        fields_grid.setContentsMargins(0, 0, 0, 0)
        fields_grid.setVerticalSpacing(6)
        fields_grid.setHorizontalSpacing(8)
        fields_grid.setColumnMinimumWidth(0, FORM_LABEL_WIDTH)

        # Строка 0: Title
        self.lbl_title_field = QLabel(self)
        self.lbl_title_field.setObjectName("lblTitleField")
        self.lbl_title_field.setProperty("class", "InspectorFieldLabel")

        self.edit_title = QLineEdit(self)
        self.edit_title.setObjectName("editTitle")
        self.edit_title.setProperty("class", "InspectorLineEdit")
        self.edit_title.setFixedHeight(INPUT_HEIGHT)
        self.edit_title.textEdited.connect(lambda text: self.property_changed.emit("title", text))

        self.btn_font = QPushButton("T ▾", self)
        self.btn_font.setObjectName("btnFontSettings")
        self.btn_font.setProperty("class", "FontSettingButton")
        self.btn_font.setFixedSize(INPUT_HEIGHT, INPUT_HEIGHT)
        self.btn_font.setCursor(Qt.PointingHandCursor)
        self.btn_font.setFocusPolicy(Qt.NoFocus)
        self.btn_font.clicked.connect(self._show_font_popover)

        fields_grid.addWidget(self.lbl_title_field, 0, 0, Qt.AlignVCenter)
        fields_grid.addWidget(self.edit_title, 0, 1)
        fields_grid.addWidget(self.btn_font, 0, 2)

        # Строка 1: Actions (ровно 8 чистых примитивов)
        self.lbl_actions_field = QLabel(self)
        self.lbl_actions_field.setObjectName("lblActionsField")
        self.lbl_actions_field.setProperty("class", "InspectorFieldLabel")

        self.combo_actions = QComboBox(self)
        self.combo_actions.setObjectName("comboActions")
        self.combo_actions.setFixedHeight(INPUT_HEIGHT)
        self.combo_actions.setCursor(Qt.PointingHandCursor)
        self.combo_actions.setFocusPolicy(Qt.NoFocus)
        for key in ACTION_PRIMITIVE_KEYS:
            self.combo_actions.addItem(t(f"deck.editor.primitives.{key}"), key)
        self.combo_actions.currentIndexChanged.connect(self._on_action_type_changed)

        fields_grid.addWidget(self.lbl_actions_field, 1, 0, Qt.AlignVCenter)
        fields_grid.addWidget(self.combo_actions, 1, 1, 1, 2)

        # Строка 2: Params (8 подформ 0..7 + UnconfiguredSubform на индексе 8)
        self.lbl_params_field = QLabel(self)
        self.lbl_params_field.setObjectName("lblParamsField")
        self.lbl_params_field.setProperty("class", "InspectorFieldLabel")
        self.lbl_hotkey_field = self.lbl_params_field

        params_container = QWidget(self)
        params_container.setFixedHeight(INPUT_HEIGHT)
        self.params_stack = QStackedLayout(params_container)
        self.params_stack.setContentsMargins(0, 0, 0, 0)

        self.subform_hotkey = HotkeySubform(params_container)
        self.subform_launch = LaunchSubform(params_container)
        self.subform_audio = AudioSubform(params_container)
        self.subform_media = MediaSubform(params_container)
        self.subform_text = TextSubform(params_container)
        self.subform_system = SystemSubform(params_container)
        self.subform_deck_nav = DeckNavSubform(params_container)
        self.subform_macro = MacroSubform(params_container)
        self.subform_unconfigured = UnconfiguredSubform(params_container)

        self.subform_hotkey.hotkey_changed.connect(lambda hk: self.property_changed.emit("hotkey", hk))
        for sf in (
            self.subform_hotkey,
            self.subform_launch,
            self.subform_audio,
            self.subform_media,
            self.subform_text,
            self.subform_system,
            self.subform_deck_nav,
        ):
            sf.params_changed.connect(lambda p: self.property_changed.emit("action_params", p))

        for widget in (
            self.subform_hotkey,        # Index 0
            self.subform_launch,        # Index 1
            self.subform_audio,         # Index 2
            self.subform_media,         # Index 3
            self.subform_text,          # Index 4
            self.subform_system,        # Index 5
            self.subform_deck_nav,      # Index 6
            self.subform_macro,         # Index 7
            self.subform_unconfigured,  # Index 8
        ):
            self.params_stack.addWidget(widget)

        fields_grid.addWidget(self.lbl_params_field, 2, 0, Qt.AlignVCenter)
        fields_grid.addWidget(params_container, 2, 1, 1, 2)

        # Горизонтальный суб-разделитель перед строкой обратной связи
        self.feedback_separator = QFrame(self)
        self.feedback_separator.setObjectName("feedbackSeparator")
        self.feedback_separator.setFrameShape(QFrame.HLine)
        self.feedback_separator.setFrameShadow(QFrame.Plain)
        self.feedback_separator.setFixedHeight(1)
        fields_grid.addWidget(self.feedback_separator, 3, 0, 1, 3)

        # Строка 3 (row=4 в grid): Живой статус (Live Status) & Звук клика (sound_override)
        self.lbl_status_field = QLabel(self)
        self.lbl_status_field.setObjectName("lblStatusField")
        self.lbl_status_field.setProperty("class", "InspectorFieldLabel")

        row3_container = QWidget(self)
        row3_container.setFixedHeight(INPUT_HEIGHT)
        row3_layout = QHBoxLayout(row3_container)
        row3_layout.setContentsMargins(0, 0, 0, 0)
        row3_layout.setSpacing(16)

        self.status_subgroup = QWidget(row3_container)
        status_sub_layout = QHBoxLayout(self.status_subgroup)
        status_sub_layout.setContentsMargins(0, 0, 0, 0)
        status_sub_layout.setSpacing(6)

        self.combo_status_source = QComboBox(self.status_subgroup)
        self.combo_status_source.setFixedHeight(INPUT_HEIGHT)
        self.combo_status_source.setCursor(Qt.PointingHandCursor)
        self.combo_status_source.setFocusPolicy(Qt.NoFocus)
        for key in STATUS_SOURCE_KEYS:
            self.combo_status_source.addItem(t(f"deck.editor.inspector.status_sources.{key}"), key)
        self.combo_status_source.currentIndexChanged.connect(self._on_status_source_changed)
        status_sub_layout.addWidget(self.combo_status_source, 1)

        self.sound_group_container = QWidget(row3_container)
        sound_sub_layout = QHBoxLayout(self.sound_group_container)
        sound_sub_layout.setContentsMargins(0, 0, 0, 0)
        sound_sub_layout.setSpacing(6)

        self.lbl_click_sound_field = QLabel(self.sound_group_container)
        self.lbl_click_sound_field.setObjectName("lblClickSoundField")
        self.lbl_click_sound_field.setProperty("class", "InspectorFieldLabel")

        self.combo_click_sound = QComboBox(self.sound_group_container)
        self.combo_click_sound.setFixedHeight(INPUT_HEIGHT)
        self.combo_click_sound.setCursor(Qt.PointingHandCursor)
        self.combo_click_sound.setFocusPolicy(Qt.NoFocus)
        for key in CLICK_SOUND_KEYS:
            self.combo_click_sound.addItem(t(f"deck.editor.inspector.fields.click_sound_{key}"), key)
        self.combo_click_sound.currentIndexChanged.connect(self._on_click_sound_changed)

        self.btn_click_sound_browse = QPushButton("📁", self.sound_group_container)
        self.btn_click_sound_browse.setFixedSize(28, 28)
        self.btn_click_sound_browse.setCursor(Qt.PointingHandCursor)
        self.btn_click_sound_browse.setFocusPolicy(Qt.NoFocus)
        self.btn_click_sound_browse.clicked.connect(self._on_click_sound_browse_clicked)
        self.btn_click_sound_browse.setVisible(False)

        self.btn_click_sound_preview = QPushButton("▶", self.sound_group_container)
        self.btn_click_sound_preview.setProperty("class", "InspectorTestButton")
        self.btn_click_sound_preview.setFixedSize(28, 28)
        self.btn_click_sound_preview.setCursor(Qt.PointingHandCursor)
        self.btn_click_sound_preview.setFocusPolicy(Qt.NoFocus)
        self.btn_click_sound_preview.clicked.connect(self._on_click_sound_preview_clicked)
        self.btn_click_sound_preview.setVisible(False)

        sound_sub_layout.addWidget(self.lbl_click_sound_field)
        sound_sub_layout.addWidget(self.combo_click_sound, 1)
        sound_sub_layout.addWidget(self.btn_click_sound_browse)
        sound_sub_layout.addWidget(self.btn_click_sound_preview)

        row3_layout.addWidget(self.status_subgroup, 1)
        row3_layout.addWidget(self.sound_group_container, 1)

        fields_grid.addWidget(self.lbl_status_field, 4, 0, Qt.AlignVCenter)
        fields_grid.addWidget(row3_container, 4, 1, 1, 2)

        content_layout.addLayout(fields_grid)
        root_layout.addLayout(content_layout)
        root_layout.addStretch(1)

        self.btn_hotkey = self.subform_hotkey.btn_hotkey
        self.retranslate_ui()

    def set_audio_devices(self, devices: list[tuple[str, str]]) -> None:
        """DI-метод передачи списка доступных аудиоустройств в AudioSubform."""
        self.subform_audio.set_audio_devices(devices)

    def set_category(self, category: str) -> None:
        self._current_category_raw = category
        self.lbl_category.setText(category)

    def get_category(self) -> str:
        return self._current_category_raw

    @staticmethod
    def resolve_subform_route(
        action_type: str, params: Optional[dict[str, Any]] = None
    ) -> tuple[int, str, dict[str, Any]]:
        """Прямая детерминированная маршрутизация подформ инспектора."""
        return resolve_subform_route(action_type, params)

    @staticmethod
    def _default_params_for_type(action_key: Optional[str]) -> dict[str, Any]:
        """Возвращает эталонные дефолтные параметры для 8 базовых примитивов."""
        return default_params_for_type(action_key)

    def _reset_inactive_subforms(self, active_stack_idx: int) -> None:
        subforms = (
            (0, self.subform_hotkey),
            (1, self.subform_launch),
            (2, self.subform_audio),
            (3, self.subform_media),
            (4, self.subform_text),
            (5, self.subform_system),
            (6, self.subform_deck_nav),
            (7, self.subform_macro),
        )
        for idx, subform in subforms:
            if idx != active_stack_idx:
                subform.set_params({})

    def _apply_params_to_subform(
        self, stack_idx: int, params: dict[str, Any], hotkey: str = ""
    ) -> None:
        if stack_idx == 0:
            merged = dict(params)
            if not merged.get("keys") and hotkey:
                merged["keys"] = _parse_keys_list(hotkey)
            self.subform_hotkey.set_params(merged)
            if hotkey and merged.get("mode", "press") == "press":
                self.subform_hotkey.set_hotkey(hotkey)
        elif stack_idx == 1:
            self.subform_launch.set_params(params)
        elif stack_idx == 2:
            self.subform_audio.set_params(params)
        elif stack_idx == 3:
            self.subform_media.set_params(params)
        elif stack_idx == 4:
            self.subform_text.set_params(params)
        elif stack_idx == 5:
            self.subform_system.set_params(params)
        elif stack_idx == 6:
            self.subform_deck_nav.set_params(params)
        elif stack_idx == 7:
            self.subform_macro.set_params(params)

    def get_slot_index(self) -> int:
        return self._slot_index

    def load_slot_data(self, dto: ButtonSlotDTO) -> None:
        self._slot_index = dto.slot_index

        self.edit_title.blockSignals(True)
        self.combo_actions.blockSignals(True)
        self.btn_hotkey.blockSignals(True)
        try:
            is_empty = (
                not dto.title
                and (not dto.action_type or dto.action_type.lower() in ("none", "unconfigured", ""))
                and not dto.hotkey
            )
            self._is_unconfigured = is_empty
            if is_empty:
                self.set_category(t("deck.editor.inspector.unconfigured_title"))
                self.edit_title.setText("")
                self.edit_title.setPlaceholderText(t("deck.editor.inspector.unconfigured_placeholder"))
                self.preview_tile.set_icon("➕")
                self.btn_save_to_library.setEnabled(False)
                self.btn_test.setEnabled(False)
                self.btn_delete.setEnabled(False)
                self._update_subform_visibility("unconfigured")
                return

            self.btn_save_to_library.setEnabled(True)
            self.btn_test.setEnabled(True)
            self.btn_delete.setEnabled(True)

            category_text = dto.category if dto.category else "System: Hotkey"
            self.set_category(category_text)
            self.edit_title.setText(dto.title)

            self._current_font_size = dto.font_size if hasattr(dto, "font_size") else 11
            self._current_font_color = dto.font_color if hasattr(dto, "font_color") else "#d4d4d8"
            self._current_text_alignment = dto.text_alignment if hasattr(dto, "text_alignment") else "bottom"
            self._current_hide_title = bool(dto.hide_title) if hasattr(dto, "hide_title") else False

            accent_col = dto.color_accent or ACCENT_COLORS[0]
            self.accent_picker.set_color(accent_col)

            src_val = dto.status_source or "none"
            self.combo_status_source.blockSignals(True)
            try:
                idx_s = self.combo_status_source.findData(src_val)
                self.combo_status_source.setCurrentIndex(idx_s if idx_s >= 0 else 0)
            finally:
                self.combo_status_source.blockSignals(False)

            snd_val = dto.sound_override
            self.combo_click_sound.blockSignals(True)
            try:
                if snd_val == "muted":
                    target_mode = "muted"
                    self._sound_override_path = None
                    self.btn_click_sound_browse.setVisible(False)
                    self.btn_click_sound_preview.setVisible(False)
                elif snd_val and snd_val != "default":
                    target_mode = "custom"
                    self._sound_override_path = snd_val
                    self.btn_click_sound_browse.setVisible(True)
                    self.btn_click_sound_preview.setVisible(True)
                else:
                    target_mode = "default"
                    self._sound_override_path = None
                    self.btn_click_sound_browse.setVisible(False)
                    self.btn_click_sound_preview.setVisible(False)

                idx_snd = self.combo_click_sound.findData(target_mode)
                if idx_snd >= 0:
                    self.combo_click_sound.setCurrentIndex(idx_snd)
            finally:
                self.combo_click_sound.blockSignals(False)

            stack_idx, prim_type, mapped_params = self.resolve_subform_route(
                dto.action_type, dto.action_params
            )

            target_idx = self.combo_actions.findData(prim_type)
            self.combo_actions.setCurrentIndex(target_idx if target_idx >= 0 else 0)
            self.params_stack.setCurrentIndex(stack_idx)
            if stack_idx == 0:
                self.lbl_params_field.setText(t("deck.editor.inspector.fields.hotkey"))
            else:
                self.lbl_params_field.setText(t("deck.editor.inspector.fields.params"))

            self._reset_inactive_subforms(stack_idx)
            self._apply_params_to_subform(stack_idx, mapped_params, hotkey=dto.hotkey)
            self.preview_tile.set_icon(dto.icon)
        finally:
            self.edit_title.blockSignals(False)
            self.combo_actions.blockSignals(False)
            self.btn_hotkey.blockSignals(False)

    def retranslate_ui(self) -> None:
        self.btn_save_to_library.setToolTip(t("deck.editor.inspector.save_to_library_tooltip"))
        self.btn_delete.setToolTip(t("deck.editor.inspector.tooltips.delete_action"))
        self.btn_test.setToolTip(t("deck.editor.inspector.tooltips.test_action"))

        self.lbl_title_field.setText(t("deck.editor.inspector.fields.title"))
        self.lbl_actions_field.setText(t("deck.editor.inspector.fields.actions"))
        self.lbl_status_field.setText(t("deck.editor.inspector.fields.status_source"))
        self.lbl_click_sound_field.setText(t("deck.editor.inspector.fields.click_sound"))
        self.btn_font.setToolTip(t("deck.editor.font_popover.title"))
        self.btn_click_sound_browse.setToolTip(t("deck.editor.inspector.fields.sound_file"))
        self.btn_click_sound_preview.setToolTip(t("deck.editor.inspector.tooltips.test_action"))

        curr_action = self.combo_actions.currentData()
        if curr_action == "hotkey":
            self.lbl_params_field.setText(t("deck.editor.inspector.fields.hotkey"))
        else:
            self.lbl_params_field.setText(t("deck.editor.inspector.fields.params"))

        if getattr(self, "_is_unconfigured", False):
            self.lbl_category.setText(t("deck.editor.inspector.unconfigured_title"))
            self.edit_title.setPlaceholderText(t("deck.editor.inspector.unconfigured_placeholder"))

        for combo, prefix in (
            (self.combo_actions, "deck.editor.primitives."),
            (self.combo_status_source, "deck.editor.inspector.status_sources."),
            (self.combo_click_sound, "deck.editor.inspector.fields.click_sound_"),
        ):
            combo.blockSignals(True)
            try:
                for i in range(combo.count()):
                    key = combo.itemData(i)
                    if key:
                        combo.setItemText(i, t(f"{prefix}{key}"))
            finally:
                combo.blockSignals(False)

        for widget in (
            self.preview_tile,
            self.subform_hotkey,
            self.subform_launch,
            self.subform_audio,
            self.subform_media,
            self.subform_text,
            self.subform_system,
            self.subform_deck_nav,
            self.subform_macro,
            self.subform_unconfigured,
        ):
            widget.retranslate_ui()
        if self._font_popover is not None:
            self._font_popover.retranslate_ui()

    def _update_subform_visibility(self, action_key: Optional[str]) -> None:
        stack_idx, _prim, _p = self.resolve_subform_route(action_key or "unconfigured")
        self.params_stack.setCurrentIndex(stack_idx)
        if stack_idx == 0:
            self.lbl_params_field.setText(t("deck.editor.inspector.fields.hotkey"))
        else:
            self.lbl_params_field.setText(t("deck.editor.inspector.fields.params"))

    def is_unconfigured(self) -> bool:
        return getattr(self, "_is_unconfigured", False)

    def _on_delete_clicked(self) -> None:
        self._is_unconfigured = True
        self.set_category(t("deck.editor.inspector.unconfigured_title"))
        self.edit_title.setText("")
        self.edit_title.setPlaceholderText(t("deck.editor.inspector.unconfigured_placeholder"))
        self.preview_tile.set_icon("➕")
        self.btn_save_to_library.setEnabled(False)
        self.btn_test.setEnabled(False)
        self.btn_delete.setEnabled(False)
        self._update_subform_visibility("unconfigured")
        self.delete_requested.emit()

    def _show_font_popover(self) -> None:
        if self._font_popover is None:
            self._font_popover = FontCustomizationPopover(parent=self.window())
            self._font_popover.font_changed.connect(self._on_font_changed)

        self._font_popover.set_state(
            font_size=self._current_font_size,
            font_color=self._current_font_color,
            text_alignment=self._current_text_alignment,
            hide_title=self._current_hide_title,
        )
        self._font_popover.show_at_widget(self.btn_font)

    def _on_font_changed(self, data: dict) -> None:
        if "font_size" in data:
            self._current_font_size = int(data["font_size"])
            self.property_changed.emit("font_size", self._current_font_size)
        if "font_color" in data:
            self._current_font_color = str(data["font_color"])
            self.property_changed.emit("font_color", self._current_font_color)
        if "text_alignment" in data:
            self._current_text_alignment = str(data["text_alignment"])
            self.property_changed.emit("text_alignment", self._current_text_alignment)
        if "hide_title" in data:
            self._current_hide_title = bool(data["hide_title"])
            self.property_changed.emit("hide_title", self._current_hide_title)

    def _on_status_source_changed(self, index: int) -> None:
        source_key = self.combo_status_source.itemData(index) or "none"
        self.property_changed.emit("status_source", source_key)

    def _on_click_sound_changed(self, index: int) -> None:
        mode = self.combo_click_sound.itemData(index)
        if mode == "muted":
            self.btn_click_sound_browse.setVisible(False)
            self.btn_click_sound_preview.setVisible(False)
            self.property_changed.emit("sound_override", "muted")
        elif mode == "custom":
            self.btn_click_sound_browse.setVisible(True)
            self.btn_click_sound_preview.setVisible(True)
            val = self._sound_override_path if self._sound_override_path else ""
            self.property_changed.emit("sound_override", val)
        else:
            self.btn_click_sound_browse.setVisible(False)
            self.btn_click_sound_preview.setVisible(False)
            self.property_changed.emit("sound_override", None)

    def _on_click_sound_browse_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self.window(),
            t("deck.editor.inspector.fields.sound_file"),
            "",
            "Audio Files (*.wav *.mp3 *.ogg);;All Files (*.*)",
        )
        if file_path:
            self._sound_override_path = file_path
            self.property_changed.emit("sound_override", file_path)

    def _on_click_sound_preview_clicked(self) -> None:
        from modules.deck.sound_engine import DeckSoundEngine

        target = self._sound_override_path
        if target and os.path.exists(target):
            DeckSoundEngine.preview_sound(target, 1.0)
        else:
            DeckSoundEngine.play_tap()

    def _on_action_type_changed(self, index: int) -> None:
        prim_key = str(self.combo_actions.itemData(index) or ACTION_PRIMITIVE_KEYS[0])
        default_params = self._default_params_for_type(prim_key)

        self._update_subform_visibility(prim_key)
        stack_idx = self.params_stack.currentIndex()
        self._reset_inactive_subforms(stack_idx)
        self._apply_params_to_subform(stack_idx, default_params)

        if prim_key != "hotkey":
            self.subform_hotkey.set_hotkey("")
            self.property_changed.emit("hotkey", "")
        self.property_changed.emit("action_type", prim_key)
        self.property_changed.emit("action_params", default_params)

    def _on_color_accent_changed(self, hex_color: str) -> None:
        self.property_changed.emit("color_accent", hex_color)

    def _open_icon_library_dialog(self) -> None:
        from modules.deck.editor.widgets.icon_library_dialog import IconLibraryDialog

        dialog = IconLibraryDialog(parent=self.window(), current_icon=self.preview_tile.get_icon())
        if dialog.exec() == QDialog.Accepted:
            selected_icon = dialog.get_selected_icon()
            if selected_icon is not None:
                self.preview_tile.set_icon(selected_icon)
                self.property_changed.emit("icon", selected_icon)

    def _on_icon_selected_directly(self, icon_str_or_path: str) -> None:
        self.preview_tile.set_icon(icon_str_or_path)
        self.property_changed.emit("icon", icon_str_or_path)


__all__ = [
    "ACCENT_COLORS",
    "ACTION_PRIMITIVE_KEYS",
    "STATUS_SOURCE_KEYS",
    "CLICK_SOUND_KEYS",
    "HOTKEY_MODE_KEYS",
    "LAUNCH_KIND_KEYS",
    "AUDIO_CATEGORY_KEYS",
    "MEDIA_COMMAND_KEYS",
    "VOLUME_TARGET_KEYS",
    "VOLUME_ACTION_KEYS",
    "AUDIO_DEVICE_MODE_KEYS",
    "SCREENSHOT_TARGET_KEYS",
    "SYSTEM_COMMAND_KEYS",
    "_parse_keys_list",
    "_format_keys_list",
    "ColorAccentPicker",
    "HotkeySubform",
    "LaunchSubform",
    "PathUrlSubform",
    "AudioSubform",
    "MediaSubform",
    "MultimediaSubform",
    "TextSubform",
    "TextMacroSubform",
    "SystemSubform",
    "DeckNavSubform",
    "MacroSubform",
    "NoParamsSubform",
    "UnconfiguredSubform",
    "ButtonPropertyForm",
]
