"""
Тесты 7-й вкладки настроек DockPlaySettingsTab, её интеграции с SettingsCenter,
Anti Lost-Update с GeneralSettingsTab и применения DockPlayConfig в MainWindow.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt

from core.config_schema import AppConfig, DockPlayConfig, TrackedAppConfig, load_config, save_config
from core.event_bus import bus
from core.i18n import I18nManager
from core.module_registry import SETTINGS_TAB_ORDER
from modules.settings.center.dockplay_tab import DockPlaySettingsTab
from modules.settings.center.general_tab import GeneralSettingsTab
from modules.settings.center.manager import SettingsCenterManager
from ui.main_window import MainWindow


@pytest.fixture(autouse=True)
def _restore_state():
    I18nManager().set_language("ru", emit_signal=False)
    SettingsCenterManager.reset_instance()
    yield
    SettingsCenterManager.reset_instance()
    I18nManager().set_language("ru", emit_signal=False)


@pytest.mark.gui
def test_dockplay_tab_registered_as_seventh_tab(qapp):
    assert "dockplay" in SETTINGS_TAB_ORDER
    assert len(SETTINGS_TAB_ORDER) >= 7
    win = SettingsCenterManager.open_settings(tab_index="dockplay")
    try:
        idx = SETTINGS_TAB_ORDER.index("dockplay")
        assert win.active_tab_index() == idx
        assert isinstance(win._tabs[idx], DockPlaySettingsTab)
    finally:
        win._skip_close_dialog = True
        win.close()


@pytest.mark.gui
def test_dockplay_settings_tab_load_edit_file_dialogs_and_anti_lost_update(qapp, tmp_path):
    cfg_path = tmp_path / "config.json"
    initial_cfg = AppConfig(
        language="ru",
        ui_shell_mode="classic",
        ui_theme="obsidian",
        tracked_apps=[
            TrackedAppConfig(
                name="Spotify",
                process_name="Spotify.exe",
                tab_index=5,
                auto_tile=True,
                exe_path=r"C:\Apps\Spotify.exe",
                icon_path=r"C:\Apps\spotify.ico",
                show_on_home=True,
                pin_to_dock=False,
                launch_on_click=True,
            )
        ],
    )
    save_config(initial_cfg, cfg_path)

    dock_tab = DockPlaySettingsTab(config=initial_cfg, config_path=cfg_path)
    gen_tab = GeneralSettingsTab(config=initial_cfg, config_path=cfg_path)
    shell_events = []
    theme_events = []
    def _on_shell(val: str) -> None:
        shell_events.append(val)
    def _on_theme(val: str) -> None:
        theme_events.append(val)
    bus.shell_mode_changed.connect(_on_shell)
    bus.theme_changed.connect(_on_theme)

    try:
        assert dock_tab.is_dirty() is False
        assert dock_tab.tbl_tracked.columnCount() == 8
        assert dock_tab.tbl_tracked.rowCount() == 1

        # Изменение в GeneralSettingsTab на диске (Anti Lost-Update)
        gen_tab.spn_focus_delay.setValue(135)
        assert gen_tab.apply_changes() is True

        # Редактирование в DockPlaySettingsTab
        dock_tab.cmb_shell_mode.setCurrentIndex(dock_tab.cmb_shell_mode.findData("carplay"))
        dock_tab.cmb_ui_theme.setCurrentIndex(dock_tab.cmb_ui_theme.findData("carplay"))
        dock_tab.cmb_dock_size.setCurrentIndex(dock_tab.cmb_dock_size.findData("compact"))
        dock_tab.cmb_start_view.setCurrentIndex(dock_tab.cmb_start_view.findData("dashboard"))
        dock_tab.txt_pinned_apps.setText("media, deck")
        dock_tab.chk_auto_hide_inactive.setChecked(False)
        dock_tab.chk_strip_decorations.setChecked(False)

        # Проверка QFileDialog для .exe и иконки на новой строке
        dock_tab._add_tracked_app_row()
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(r"D:\Tools\happ.exe", "")):
            dock_tab._browse_exe_for_selected_row()
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(r"D:\Tools\happ.png", "")):
            dock_tab._browse_icon_for_selected_row()

        dock_tab.tbl_tracked.item(1, 6).setCheckState(Qt.Checked)
        dock_tab.tbl_tracked.item(1, 7).setCheckState(Qt.Unchecked)
        assert dock_tab.is_dirty() is True
        assert dock_tab.apply_changes() is True
        assert dock_tab.is_dirty() is False
        assert shell_events == ["carplay"]
        assert theme_events == ["carplay"]

        saved = load_config(cfg_path)
        # Изменение из GeneralSettingsTab не потеряно!
        assert saved.stealth.focus_restore_delay_ms == 135
        # Настройки DockPlay сохранены
        assert saved.ui_shell_mode == "carplay"
        assert saved.ui_theme == "carplay"
        assert saved.layout.sidebar_width == 80
        assert saved.layout.workspace_width == 944
        assert saved.dockplay.dock_size_preset == "compact"
        assert saved.dockplay.default_start_view == "dashboard"
        assert saved.dockplay.pinned_dock_apps == ["media", "deck"]
        assert saved.dockplay.auto_hide_inactive_windows is False
        assert saved.dockplay.strip_window_decorations is False
        assert len(saved.tracked_apps) == 2
        assert saved.tracked_apps[1].process_name == "happ.exe"
        assert saved.tracked_apps[1].exe_path == r"D:\Tools\happ.exe"
        assert saved.tracked_apps[1].icon_path == r"D:\Tools\happ.png"
        assert saved.tracked_apps[1].pin_to_dock is True
        assert saved.tracked_apps[1].launch_on_click is False

        # Проверка discard_changes
        dock_tab.chk_auto_hide_inactive.setChecked(True)
        assert dock_tab.is_dirty() is True
        dock_tab.discard_changes()
        assert dock_tab.is_dirty() is False
        assert dock_tab.chk_auto_hide_inactive.isChecked() is False
    finally:
        try:
            bus.shell_mode_changed.disconnect(_on_shell)
            bus.theme_changed.disconnect(_on_theme)
        except Exception:
            pass
        dock_tab.cleanup()
        dock_tab.close()
        gen_tab.cleanup()
        gen_tab.close()


@pytest.mark.gui
def test_dockplay_settings_tab_production_default_path_save(qapp, tmp_path, monkeypatch):
    prod_cfg = tmp_path / "prod_config.json"
    monkeypatch.setattr("core.config_schema._resolve_config_path", lambda _p=None: prod_cfg)

    tab = DockPlaySettingsTab(config_path=None)
    try:
        tab.cmb_dock_size.setCurrentIndex(tab.cmb_dock_size.findData("compact"))
        assert tab.apply_changes() is True
        assert prod_cfg.exists()
        saved = load_config(prod_cfg)
        assert saved.dockplay.dock_size_preset == "compact"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_dockplay_settings_tab_retranslate_ui(qapp, tmp_path):
    tab = DockPlaySettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        assert tab.btn_add_app.text() == "+ Добавить"
        assert tab.btn_browse_exe.text() == "Выбрать .exe…"
        I18nManager().set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert tab.btn_add_app.text() == "+ Add"
        assert tab.btn_browse_exe.text() == "Browse .exe…"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_main_window_applies_dockplay_config(qapp):
    cfg = AppConfig(
        ui_shell_mode="carplay",
        dockplay=DockPlayConfig(
            dock_size_preset="compact",
            default_start_view="dashboard",
            pinned_dock_apps=["media", "deck"],
            auto_hide_inactive_windows=False,
            strip_window_decorations=False,
        ),
        tracked_apps=[
            TrackedAppConfig(
                name="NoLaunchApp",
                process_name="nolaunch.exe",
                tab_index=5,
                auto_tile=True,
                exe_path=r"C:\Apps\nolaunch.exe",
                pin_to_dock=True,
                launch_on_click=False,
            )
        ],
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(cfg)

    try:
        assert win.left_dock_stack.width() == 80
        assert win.carplay_dock.width() == 80
        assert win.carplay_dock._workspace_mode == "dashboard"
        assert win.workspace_host.currentWidget() is win.page_dashboard
        assert "media" in win.carplay_dock._pinned_apps
        assert "app:nolaunch.exe" in win.carplay_dock._pinned_apps

        # При launch_on_click=False Popen не вызывается
        with patch("subprocess.Popen") as mock_popen:
            win._on_open_app_requested("app:nolaunch.exe")
            mock_popen.assert_not_called()
    finally:
        win.close()
