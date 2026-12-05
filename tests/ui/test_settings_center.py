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
from ui.sidebar import SidebarDock


class _DummyDirtyTab(BaseSettingsTab):
    def __init__(self, dirty: bool = True, apply_ok: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._dirty = dirty
        self._apply_ok = apply_ok
        self.applied = False
        self.discarded = False
        self.cleaned = False

    def is_dirty(self) -> bool:
        return self._dirty

    def apply_changes(self) -> bool:
        self.applied = True
        if not self._apply_ok:
            return False
        self._dirty = False
        self.dirty_changed.emit(False)
        return True

    def discard_changes(self) -> None:
        self.discarded = True
        self._dirty = False
        self.dirty_changed.emit(False)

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
    assert win.btn_discard.isEnabled() is True
    assert win._nav_buttons[0].property("dirty") == "true"

    # Отмена закрытия при наличии несохраненных изменений
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel) as mock_q:
        win.close()
        mock_q.assert_called_once()
        assert dummy_tab.cleaned is False
        assert dummy_tab.applied is False

    # Закрытие с сохранением, если apply_all возвращает False -> окно не закрывается
    dummy_tab._apply_ok = False
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Save) as mock_q:
        win.close()
        mock_q.assert_called_once()
        assert dummy_tab.applied is True
        assert dummy_tab.cleaned is False

    # Закрытие без сохранения (Discard)
    dummy_tab.applied = False
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard) as mock_q:
        win.close()
        mock_q.assert_called_once()
        assert dummy_tab.applied is False
        assert dummy_tab.cleaned is True

    # Закрытие с сохранением (Save -> apply_all() == True)
    win2 = SettingsCenterWindow()
    dummy_tab2 = _DummyDirtyTab(dirty=True, apply_ok=True)
    win2.register_tab(0, dummy_tab2)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Save) as mock_q:
        win2.close()
        mock_q.assert_called_once()
        assert dummy_tab2.applied is True
        assert dummy_tab2.cleaned is True


@pytest.mark.gui
def test_settings_center_window_discard_all(qapp):
    win = SettingsCenterWindow()
    try:
        dummy_tab = _DummyDirtyTab(dirty=True)
        win.register_tab(0, dummy_tab)

        assert win.has_unsaved_changes() is True
        assert win.btn_discard.isEnabled() is True
        assert win._nav_buttons[0].property("dirty") == "true"

        QTest.mouseClick(win.btn_discard, Qt.LeftButton)
        qapp.processEvents()

        assert dummy_tab.discarded is True
        assert win.has_unsaved_changes() is False
        assert win.btn_discard.isEnabled() is False
        assert win.btn_apply.isEnabled() is False
        assert win._nav_buttons[0].property("dirty") == "false"
    finally:
        win._skip_close_dialog = True
        win.close()


@pytest.mark.gui
def test_settings_center_window_retranslate_ui(qapp):
    win = SettingsCenterWindow()
    try:
        assert win.windowTitle() == "Центр настроек DuckDock"
        assert win.minimumWidth() == 1040
        assert win.minimumHeight() == 720
        assert win.minimumSize() != win.maximumSize()
        assert win._nav_icon_labels[0].text() == "⚙"
        assert win._nav_title_labels[0].text() == "Общие"
        assert win._nav_buttons[0].toolTip() == "Общие настройки"
        assert win.btn_discard.text() == "Сбросить"

        I18nManager().set_language("en", emit_signal=False)
        bus.language_changed.emit("en")

        assert win.windowTitle() == "DuckDock Settings Center"
        assert win._nav_title_labels[0].text() == "General"
        assert win._nav_buttons[0].toolTip() == "General Settings"
        assert win.btn_discard.text() == "Reset"
    finally:
        win._skip_close_dialog = True
        win.close()


@pytest.mark.gui
def test_general_and_duckmain_discard_reloads_from_disk(qapp, tmp_path):
    from core.config_schema import save_config
    from modules.settings.center.duckmain_tab import DuckMainSettingsTab
    from modules.settings.center.general_tab import GeneralSettingsTab

    cfg_path = tmp_path / "config.json"
    cfg = AppConfig()
    cfg.stealth.focus_restore_delay_ms = 120
    cfg.duckmain.auto_hide_inactive_windows = False
    save_config(cfg, cfg_path)

    gen_tab = GeneralSettingsTab(config_path=cfg_path)
    dm_tab = DuckMainSettingsTab(config_path=cfg_path)
    try:
        gen_tab.spn_focus_delay.setValue(250)
        dm_tab.chk_auto_hide_inactive.setChecked(True)
        assert gen_tab.is_dirty() is True
        assert dm_tab.is_dirty() is True

        # Имитируем внешнее обновление файла на диске
        updated = AppConfig()
        updated.stealth.focus_restore_delay_ms = 180
        updated.duckmain.auto_hide_inactive_windows = True
        save_config(updated, cfg_path)

        gen_tab.discard_changes()
        dm_tab.discard_changes()

        assert gen_tab.is_dirty() is False
        assert gen_tab.spn_focus_delay.value() == 180
        assert dm_tab.is_dirty() is False
        assert dm_tab.chk_auto_hide_inactive.isChecked() is True
    finally:
        gen_tab.cleanup()
        dm_tab.cleanup()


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


@pytest.mark.gui
def test_settings_center_reopen_after_close_preserves_apply_button(qapp):
    """После закрытия и повторного открытия SettingsCenterWindow кнопка Применить остаётся рабочей."""
    win1 = SettingsCenterManager.open_settings(tab_index="general")
    win1.close()
    qapp.processEvents()

    assert SettingsCenterManager.get_instance() is None

    win2 = SettingsCenterManager.open_settings(tab_index="general")
    try:
        assert win2 is not win1
        assert win2._is_cleaned_up is False

        gen_tab = win2.get_tab("general")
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


@pytest.mark.gui
def test_settings_center_quick_search_switches_tab_and_highlights_group(qapp, tmp_path):
    from modules.settings.center.general_tab import GeneralSettingsTab
    from modules.settings.center.duckmain_tab import DuckMainSettingsTab

    win = SettingsCenterWindow()
    try:
        gen_tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
        dm_tab = DuckMainSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
        win.register_tab("general", gen_tab)
        win.register_tab("duckmain", dm_tab)
        win.set_active_tab("general")

        win.txt_search.setText("Обои")
        qapp.processEvents()

        assert win.active_tab_index() == 6
        assert dm_tab.grp_wallpaper.property("search_match") == "true"
        assert win._nav_buttons[6].property("search_match") == "true"

        win.txt_search.clear()
        qapp.processEvents()
        assert dm_tab.grp_wallpaper.property("search_match") == "false"
    finally:
        win._skip_close_dialog = True
        win.close()


@pytest.mark.unit
def test_export_and_import_profile_zip_uses_resolve_config_path(tmp_path, monkeypatch):
    import json
    import zipfile
    from core.config_schema import load_config, save_config
    from modules.settings.center.window import export_profile_zip, import_profile_zip

    prod_cfg = tmp_path / "prod" / "config.json"
    prod_deck = tmp_path / "prod" / "config" / "deck_config.json"
    prod_deck.parent.mkdir(parents=True, exist_ok=True)
    prod_deck.write_text(json.dumps({"active_profile": "default", "pages": []}), encoding="utf-8")

    monkeypatch.setattr("modules.settings.center.window._resolve_config_path", lambda _p=None: prod_cfg)
    monkeypatch.setattr("core.config_schema._resolve_config_path", lambda _p=None: prod_cfg)

    cfg = AppConfig(language="en")
    cfg.stealth.focus_restore_delay_ms = 145
    save_config(cfg, prod_cfg)

    zip_file = tmp_path / "backup.zip"
    assert export_profile_zip(zip_file) is True
    assert zip_file.is_file()

    with zipfile.ZipFile(zip_file, "r") as zf:
        assert "config.json" in zf.namelist()
        assert "deck_config.json" in zf.namelist()

    # Перезаписываем конфиг и импортируем обратно
    save_config(AppConfig(language="ru"), prod_cfg)
    imported = import_profile_zip(zip_file)
    assert imported is not None
    assert imported.language == "en"
    assert imported.stealth.focus_restore_delay_ms == 145
    assert load_config(prod_cfg).language == "en"

    # Невалидный архив отклоняется без повреждения config.json
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("config.json", "{not-valid-json")
    assert import_profile_zip(bad_zip) is None
    assert load_config(prod_cfg).language == "en"
