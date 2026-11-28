"""
Модульные и UI-тесты Единого центра настроек DuckDock (SettingsCenter).
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from core.event_bus import bus
from core.i18n import I18nManager
from core.window_theme import apply_immersive_dark_titlebar
from modules.deck.editor.styles import (
    apply_immersive_dark_titlebar as reexported_dark_titlebar,
)
from modules.settings.center.base import BaseSettingsTab
from modules.settings.center.manager import SettingsCenterManager
from modules.settings.center.window import SettingsCenterWindow
from modules.settings.config import AppConfig
from modules.settings.view import SettingsView
from ui.sidebar import SidebarDock


class _DummyDirtyTab(BaseSettingsTab):
    def __init__(self, dirty: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._dirty = dirty
        self.applied = False
        self.cleaned = False

    def is_dirty(self) -> bool:
        return self._dirty

    def apply_changes(self) -> bool:
        self.applied = True
        self._dirty = False
        self.dirty_changed.emit(False)
        return True

    def cleanup(self) -> None:
        self.cleaned = True


@pytest.fixture(autouse=True)
def _reset_center_manager():
    I18nManager().set_language("ru", emit_signal=False)
    SettingsCenterManager.reset_instance()
    yield
    SettingsCenterManager.reset_instance()
    I18nManager().set_language("ru", emit_signal=False)


@pytest.mark.unit
def test_apply_immersive_dark_titlebar_reexport():
    assert reexported_dark_titlebar is apply_immersive_dark_titlebar


@pytest.mark.gui
def test_settings_center_manager_singleton_and_parent(qapp):
    win1 = SettingsCenterManager.open_settings(tab_index=2)
    assert win1.parent() is None
    assert SettingsCenterManager.get_instance() is win1
    assert win1.active_tab_index() == 2

    win2 = SettingsCenterManager.open_settings(tab_index=4)
    assert win2 is win1
    assert win1.active_tab_index() == 4

    SettingsCenterManager.close_settings()
    assert SettingsCenterManager.get_instance() is None


@pytest.mark.gui
def test_settings_center_window_dirty_close_event(qapp):
    win = SettingsCenterWindow()
    dummy_tab = _DummyDirtyTab(dirty=True)
    win.register_tab(0, dummy_tab)

    assert win.has_unsaved_changes() is True
    assert win.btn_apply.isEnabled() is True

    # Отказ от закрытия при наличии несохраненных изменений
    with patch.object(QMessageBox, "question", return_value=QMessageBox.No) as mock_q:
        win.close()
        mock_q.assert_called_once()
        assert dummy_tab.cleaned is False

    # Подтверждение закрытия
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes) as mock_q:
        win.close()
        mock_q.assert_called_once()
        assert dummy_tab.cleaned is True


@pytest.mark.gui
def test_settings_center_window_retranslate_ui(qapp):
    win = SettingsCenterWindow()
    try:
        assert win.windowTitle() == "Центр настроек DuckDock"
        assert win.minimumSize() == win.maximumSize()
        assert win._nav_buttons[0].text() == "▶"
        assert win._nav_buttons[0].toolTip() == "Медиа и учётные записи"

        I18nManager().set_language("en", emit_signal=False)
        bus.language_changed.emit("en")

        assert win.windowTitle() == "DuckDock Settings Center"
        assert win._nav_buttons[0].toolTip() == "Media & Accounts"
    finally:
        win._skip_close_dialog = True
        win.close()


@pytest.mark.gui
def test_sidebar_and_settings_view_entry_points(qapp):
    sidebar = SidebarDock()
    try:
        assert sidebar.btn_showcase.text() == "📊"
        assert sidebar.btn_showcase.focusPolicy() == Qt.NoFocus
        assert sidebar.btn_settings.text() == "⚙"
        assert sidebar.btn_settings.focusPolicy() == Qt.NoFocus
    finally:
        sidebar.cleanup()
        sidebar.close()

    view = SettingsView(config=AppConfig())
    try:
        assert view.btn_open_center.focusPolicy() == Qt.NoFocus
        assert view.btn_open_center.text() == "Открыть полный центр настроек"
    finally:
        view.cleanup()
        view.close()


@pytest.mark.gui
def test_settings_center_reopen_after_close_preserves_apply_button(qapp):
    """После закрытия и повторного открытия SettingsCenterWindow кнопка Применить остаётся рабочей."""
    win1 = SettingsCenterManager.open_settings(tab_index=4)
    win1.close()
    qapp.processEvents()

    assert SettingsCenterManager.get_instance() is None

    win2 = SettingsCenterManager.open_settings(tab_index=4)
    try:
        assert win2 is not win1
        assert win2._is_cleaned_up is False

        gen_tab = win2._tabs[4]
        gen_tab.spn_focus_delay.setValue(gen_tab.spn_focus_delay.value() + 5)
        qapp.processEvents()

        assert win2.has_unsaved_changes() is True
        assert win2.btn_apply.isEnabled() is True

        with patch("modules.settings.center.general_tab.save_config", return_value=True) as mock_save:
            QTest.mouseClick(win2.btn_apply, Qt.LeftButton)
            qapp.processEvents()
            mock_save.assert_called_once()

        assert win2.has_unsaved_changes() is False
        assert win2.btn_apply.isEnabled() is False
    finally:
        win2._skip_close_dialog = True
        win2.close()
        qapp.processEvents()
