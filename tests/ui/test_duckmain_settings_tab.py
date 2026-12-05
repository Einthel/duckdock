"""
Тесты 7-й вкладки настроек DuckMainSettingsTab, её интеграции с SettingsCenter,
Anti Lost-Update с GeneralSettingsTab и применения DuckMainConfig в MainWindow.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt

from core.config_schema import AppConfig, DuckMainConfig, TrackedAppConfig, load_config, save_config
from core.event_bus import bus
from core.i18n import I18nManager
from core.module_registry import HOME_MODULES, SETTINGS_TAB_ORDER
from modules.settings.center.duckmain_tab import DuckMainSettingsTab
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
def test_duckmain_tab_registered_as_seventh_tab(qapp):
    assert "duckmain" in SETTINGS_TAB_ORDER
    assert len(SETTINGS_TAB_ORDER) >= 7
    win = SettingsCenterManager.open_settings(tab_index="duckmain")
    try:
        idx = SETTINGS_TAB_ORDER.index("duckmain")
        assert win.active_tab_index() == idx
        assert isinstance(win._tabs[idx], DuckMainSettingsTab)
    finally:
        win._skip_close_dialog = True
        win.close()


@pytest.mark.gui
def test_duckmain_settings_tab_load_edit_file_dialogs_and_anti_lost_update(qapp, tmp_path):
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

    dock_tab = DuckMainSettingsTab(config=initial_cfg, config_path=cfg_path)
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
        assert dock_tab.tbl_tracked.columnCount() == 4
        assert dock_tab.tbl_tracked.rowCount() == 1
        assert dock_tab.txt_detail_exe.text() == r"C:\Apps\Spotify.exe"
        assert dock_tab.txt_detail_icon.text() == r"C:\Apps\spotify.ico"

        # Изменение в GeneralSettingsTab на диске (Anti Lost-Update)
        gen_tab.spn_focus_delay.setValue(135)
        gen_tab.cmb_shell_mode.setCurrentIndex(gen_tab.cmb_shell_mode.findData("duckmain"))
        gen_tab.cmb_ui_theme.setCurrentIndex(gen_tab.cmb_ui_theme.findData("duckmain"))
        assert gen_tab.apply_changes() is True

        # Редактирование в DuckMainSettingsTab
        assert not hasattr(dock_tab, "cmb_shell_mode")
        assert not hasattr(dock_tab, "cmb_ui_theme")
        dock_tab.cmb_dock_size.setCurrentIndex(dock_tab.cmb_dock_size.findData("compact"))
        dock_tab.cmb_start_view.setCurrentIndex(dock_tab.cmb_start_view.findData("dashboard"))
        dock_tab._pinned_app_checks["music"].setChecked(True)
        dock_tab._pinned_app_checks["deck"].setChecked(True)
        dock_tab.chk_auto_hide_inactive.setChecked(False)
        dock_tab.chk_strip_decorations.setChecked(False)

        # Проверка QFileDialog для .exe и иконки на новой строке
        dock_tab._add_tracked_app_row()
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(r"D:\Tools\happ.exe", "")):
            dock_tab._browse_exe_for_selected_row()
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(r"D:\Tools\happ.png", "")):
            dock_tab._browse_icon_for_selected_row()

        dock_tab.tbl_tracked.item(1, 3).setCheckState(Qt.Checked)
        dock_tab.chk_detail_launch_on_click.setChecked(False)
        assert dock_tab.is_dirty() is True
        assert dock_tab.apply_changes() is True
        assert dock_tab.is_dirty() is False
        assert shell_events == ["duckmain"]
        assert theme_events == ["duckmain"]

        saved = load_config(cfg_path)
        # Изменение из GeneralSettingsTab не потеряно!
        assert saved.stealth.focus_restore_delay_ms == 135
        # Настройки DuckMain сохранены
        assert saved.ui_shell_mode == "duckmain"
        assert saved.ui_theme == "duckmain"
        assert saved.layout.sidebar_width == 80
        assert saved.layout.workspace_width == 944
        assert saved.duckmain.dock_size_preset == "compact"
        assert saved.duckmain.default_start_view == "dashboard"
        assert saved.duckmain.pinned_dock_apps == ["deck", "music"]
        assert saved.duckmain.auto_hide_inactive_windows is False
        assert saved.duckmain.strip_window_decorations is False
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
def test_duckmain_settings_tab_production_default_path_save(qapp, tmp_path, monkeypatch):
    prod_cfg = tmp_path / "prod_config.json"
    monkeypatch.setattr("core.config_schema._resolve_config_path", lambda _p=None: prod_cfg)

    tab = DuckMainSettingsTab(config_path=None)
    try:
        tab.cmb_dock_size.setCurrentIndex(tab.cmb_dock_size.findData("compact"))
        assert tab.apply_changes() is True
        assert prod_cfg.exists()
        saved = load_config(prod_cfg)
        assert saved.duckmain.dock_size_preset == "compact"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_duckmain_settings_tab_retranslate_ui(qapp, tmp_path):
    tab = DuckMainSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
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
def test_main_window_applies_duckmain_config(qapp):
    cfg = AppConfig(
        ui_shell_mode="duckmain",
        duckmain=DuckMainConfig(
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
        assert win.duckmain_dock.width() == 80
        assert win.duckmain_dock._workspace_mode == "dashboard"
        assert win.workspace_host.currentWidget() is win.page_dashboard
        assert "media" in win.duckmain_dock._pinned_apps
        assert "app:nolaunch.exe" in win.duckmain_dock._pinned_apps

        # При launch_on_click=False Popen не вызывается
        with patch("subprocess.Popen") as mock_popen:
            win._on_open_app_requested("app:nolaunch.exe")
            mock_popen.assert_not_called()
    finally:
        win.close()


@pytest.mark.gui
def test_duckmain_settings_tab_home_modules_checkboxes_and_retranslate(qapp, tmp_path):
    cfg_path = tmp_path / "config.json"
    cfg = AppConfig()
    cfg.duckmain.hidden_home_modules = ["audio"]
    save_config(cfg, cfg_path)

    tab = DuckMainSettingsTab(config=cfg, config_path=cfg_path)
    try:
        assert set(tab._home_module_checks.keys()) == {m.module_id for m in HOME_MODULES}
        assert tab._home_module_checks["audio"].isChecked() is False
        assert tab._home_module_checks["music"].isChecked() is True
        assert tab._home_module_checks["general"].isChecked() is True

        # Скрываем telemetry и возвращаем audio
        tab._home_module_checks["audio"].setChecked(True)
        tab._home_module_checks["telemetry"].setChecked(False)
        assert tab.is_dirty() is True
        assert tab.apply_changes() is True

        saved = load_config(cfg_path)
        assert saved.duckmain.hidden_home_modules == ["telemetry"]

        # Проверка retranslate_ui для grp_home_modules и grp_wallpaper
        I18nManager().set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert tab._home_module_checks["music"].text() == "Music"
        assert tab._home_module_checks["general"].text() == "Settings"
        assert tab.btn_browse_wallpaper.text() == "Browse…"
        assert tab.btn_reset_wallpaper.text() == "Reset"

        I18nManager().set_language("ru", emit_signal=False)
        tab.retranslate_ui()
        assert tab._home_module_checks["music"].text() == "Музыка"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_duckmain_settings_tab_wallpaper_deferred_copy_samefile_and_reset(qapp, tmp_path):
    import hashlib

    cfg_path = tmp_path / "config.json"
    save_config(AppConfig(), cfg_path)
    src_img = tmp_path / "outside" / "MyBg.PNG"
    src_img.parent.mkdir()
    src_img.write_bytes(b"fake-png-content-12345")
    digest = hashlib.sha256(src_img.read_bytes()).hexdigest()[:8]
    expected_name = f"MyBg_{digest}.png"

    tab = DuckMainSettingsTab(config=AppConfig(), config_path=cfg_path)
    try:
        # 1. Выбор обоев + discard_changes(): копирование не происходит
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(src_img), "")):
            tab._browse_wallpaper()
        assert tab.is_dirty() is True
        assert tab._pending_wallpaper_source == src_img
        tab.discard_changes()
        assert not (tmp_path / "wallpapers").exists()
        assert tab._pending_wallpaper_source is None

        # 2. Выбор обоев + apply_changes(): копирование в <config_dir>/wallpapers/<stem>_<hash8><ext>
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(src_img), "")):
            tab._browse_wallpaper()
        assert tab.apply_changes() is True
        copied_path = tmp_path / "wallpapers" / expected_name
        assert copied_path.is_file()
        assert tab.txt_wallpaper.text() == f"wallpapers/{expected_name}"
        saved = load_config(cfg_path)
        assert saved.duckmain.wallpaper_path == f"wallpapers/{expected_name}"

        # 3. Повторный выбор файла уже из wallpapers/ не падает с SameFileError
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName", return_value=(str(copied_path), "")):
            tab._browse_wallpaper()
        assert tab.apply_changes() is True
        saved_wp = load_config(cfg_path).duckmain.wallpaper_path
        assert saved_wp is not None and (tmp_path / saved_wp).is_file()

        # 4. Сброс обоев -> wallpaper_path = None
        tab._reset_wallpaper()
        assert tab.is_dirty() is True
        assert tab.apply_changes() is True
        assert tab.txt_wallpaper.text() == ""
        assert load_config(cfg_path).duckmain.wallpaper_path is None
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_duckmain_settings_tab_pick_running_window_and_preview(qapp, tmp_path):
    from PySide6.QtWidgets import QDialog
    from core.window_manager import VisibleWindowInfo

    cfg_path = tmp_path / "config.json"
    tab = DuckMainSettingsTab(config=AppConfig(), config_path=cfg_path)
    fake_win = VisibleWindowInfo(
        hwnd=4242,
        title="Code Editor",
        process_name="Code.exe",
        exe_path=r"C:\Apps\Code.exe",
    )
    try:
        assert tab.lbl_wallpaper_preview.text() == "Нет обоев"
        with patch("core.window_manager.WindowManager.list_visible_windows", return_value=[fake_win]), \
             patch("modules.settings.center.duckmain_tab._RunningWindowsPickerDialog") as mock_dlg_cls:
            mock_dlg = mock_dlg_cls.return_value
            mock_dlg.exec.return_value = QDialog.Accepted
            mock_dlg.selected_window = fake_win
            tab._pick_from_running_windows()

        assert tab.tbl_tracked.rowCount() == 1
        assert tab.tbl_tracked.item(0, 0).text() == "Code"
        assert tab.tbl_tracked.item(0, 1).text() == "Code.exe"
        assert tab.txt_detail_exe.text() == r"C:\Apps\Code.exe"
        assert "app:Code.exe" in tab._pinned_app_checks
        assert tab.is_dirty() is True
    finally:
        tab.cleanup()
        tab.close()
