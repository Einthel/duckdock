"""
Тесты Вкладки 5 (GeneralSettingsTab), Вкладки 3 (DeckSettingsTab) и горячего
применения AppConfig в MainWindow через bus.app_config_updated.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

from core.event_bus import bus
from core.i18n import I18nManager
from modules.deck.editor.settings_tab import DeckSettingsTab
from modules.settings.center.general_tab import GeneralSettingsTab
from modules.settings.center.manager import SettingsCenterManager
from modules.settings.config import (
    AppConfig,
    DimmerConfig,
    DisplayConfig,
    StealthConfig,
    TrackedAppConfig,
    load_config,
)
from ui.main_window import MainWindow


@pytest.fixture(autouse=True)
def _restore_i18n():
    I18nManager().set_language("ru", emit_signal=False)
    SettingsCenterManager.reset_instance()
    yield
    SettingsCenterManager.reset_instance()
    I18nManager().set_language("ru", emit_signal=False)


@pytest.mark.gui
def test_general_settings_tab_load_edit_apply_and_discard(qapp, tmp_path):
    cfg_path = tmp_path / "config.json"
    initial_cfg = AppConfig(
        language="ru",
        display=DisplayConfig(screen_index=1, width=1024, height=600, target_fps=60),
        stealth=StealthConfig(focus_restore_delay_ms=80, cursor_restore_delay_ms=25),
        dimmer=DimmerConfig(default_opacity=0.0, night_mode_opacity=0.5, step=0.05),
        tracked_apps=[TrackedAppConfig(name="Happ", process_name="happ.exe", tab_index=2, auto_tile=True)],
    )

    tab = GeneralSettingsTab(config=initial_cfg, config_path=cfg_path)
    received_payloads = []
    def _on_cfg(payload):
        received_payloads.append(payload)

    bus.app_config_updated.connect(_on_cfg)
    try:
        assert tab.is_dirty() is False
        assert tab.spn_width.value() == 1024
        assert tab.tbl_tracked.rowCount() == 1

        # Изменение поля переводит вкладку в dirty
        tab.spn_width.setValue(800)
        tab.spn_night_opacity.setValue(0.65)
        en_idx = tab.cmb_language.findData("en")
        tab.cmb_language.setCurrentIndex(en_idx)
        assert tab.is_dirty() is True

        # Применение сохраняет на диск и эмитирует bus.app_config_updated
        assert tab.apply_changes() is True
        assert tab.is_dirty() is False
        assert len(received_payloads) == 1
        assert received_payloads[0]["display"]["width"] == 800
        assert received_payloads[0]["language"] == "en"

        saved_cfg = load_config(cfg_path)
        assert saved_cfg.display.width == 800
        assert saved_cfg.dimmer.night_mode_opacity == 0.65
        assert saved_cfg.language == "en"

        # Повторное изменение и сброс (discard_changes)
        tab.spn_target_fps.setValue(120)
        assert tab.is_dirty() is True
        tab.discard_changes()
        assert tab.is_dirty() is False
        assert tab.spn_target_fps.value() == 60
    finally:
        try:
            bus.app_config_updated.disconnect(_on_cfg)
        except Exception:
            pass
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_retranslate_ui(qapp, tmp_path):
    tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        assert tab.btn_add_app.text() == "+ Добавить"
        I18nManager().set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert tab.btn_add_app.text() == "+ Add"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_deck_settings_tab_in_settings_center(qapp, tmp_path):
    SettingsCenterManager.register_tab_factory(
        2, lambda: DeckSettingsTab(config_path=str(tmp_path / "deck.json"))
    )
    win = SettingsCenterManager.open_settings(tab_index=2)
    assert isinstance(win._tabs[2], DeckSettingsTab)
    assert isinstance(win._tabs[4], GeneralSettingsTab)
    assert win._tabs[2].editor_widget._save_shortcut.context() == Qt.WidgetWithChildrenShortcut


@pytest.mark.gui
def test_main_window_hot_reload_on_app_config_updated(qapp):
    cfg = AppConfig()
    win = MainWindow(cfg)
    try:
        updated = AppConfig(
            stealth=StealthConfig(
                focus_restore_delay_ms=140,
                cursor_restore_delay_ms=45,
                lock_input_mode=True,
            ),
            dimmer=DimmerConfig(default_opacity=0.25, night_mode_opacity=0.70, step=0.05),
            tracked_apps=[
                TrackedAppConfig(name="Test", process_name="test.exe", tab_index=1, auto_tile=True)
            ],
        )
        bus.app_config_updated.emit(updated.model_dump())

        assert win.focus_guardian.restore_delay_ms == 140
        assert win.focus_guardian.cursor_restore_delay_ms == 45
        assert win.focus_guardian.input_lock_mode is True
        assert win.process_watcher.tracked_apps == ["test.exe"]
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


@pytest.mark.gui
def test_general_settings_tab_panel_sound_device_and_hot_reload(qapp, tmp_path):
    from modules.deck.sound_engine import DeckSoundEngine
    from modules.deck.view import DeckView

    cfg_path = tmp_path / "config.json"
    tab = GeneralSettingsTab(config=AppConfig(), config_path=cfg_path)
    deck_cfg_path = tmp_path / "deck.json"
    sound_engine = DeckSoundEngine()
    deck_view = DeckView(config_path=str(deck_cfg_path), sound_engine=sound_engine)
    try:
        assert tab.cmb_panel_sound_device.count() >= 1
        assert tab.cmb_panel_sound_device.itemData(0) is None

        tab.cmb_panel_sound_device.addItem("Test Speaker", "test-device-id-123")
        idx = tab.cmb_panel_sound_device.findData("test-device-id-123")
        tab.cmb_panel_sound_device.setCurrentIndex(idx)
        tab.sld_panel_sound_volume.setValue(45)
        tab.chk_autostart.setChecked(True)
        assert tab.is_dirty() is True

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("modules.settings.center.general_tab.set_windows_autostart", lambda _en: True)
            assert tab.apply_changes() is True
        saved_cfg = load_config(cfg_path)
        assert saved_cfg.autostart is True
        assert saved_cfg.audio.panel_sound_device_id == "test-device-id-123"
        assert saved_cfg.audio.panel_sound_volume == 45
        assert sound_engine.audio_device_id == "test-device-id-123"
        assert sound_engine.volume == pytest.approx(0.45)
    finally:
        tab.cleanup()
        tab.close()
        deck_view.cleanup()
        deck_view.close()
        sound_engine.cleanup()


@pytest.mark.gui
def test_general_settings_tab_ignores_wheel_on_inputs(qapp, tmp_path):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent

    tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        initial_width = tab.spn_width.value()
        initial_opacity = tab.spn_night_opacity.value()
        initial_lang_idx = tab.cmb_language.currentIndex()

        for widget in (tab.spn_width, tab.spn_night_opacity, tab.cmb_language):
            ev = QWheelEvent(
                QPointF(5, 5),
                QPointF(5, 5),
                QPoint(0, 0),
                QPoint(0, 120),
                Qt.NoButton,
                Qt.NoModifier,
                Qt.ScrollUpdate,
                False,
            )
            qapp.sendEvent(widget, ev)

        assert tab.spn_width.value() == initial_width
        assert tab.spn_night_opacity.value() == initial_opacity
        assert tab.cmb_language.currentIndex() == initial_lang_idx
        assert tab.is_dirty() is False
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_carplay_shell_theme_and_anti_lost_update(qapp, tmp_path):
    from core.config_schema import MediaConfig, save_config

    cfg_path = tmp_path / "config.json"
    initial_cfg = AppConfig(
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
            )
        ],
    )
    save_config(initial_cfg, cfg_path)

    tab = GeneralSettingsTab(config=initial_cfg, config_path=cfg_path)
    shell_events = []
    theme_events = []
    def _on_shell(val):
        shell_events.append(val)
    def _on_theme(val):
        theme_events.append(val)
    bus.shell_mode_changed.connect(_on_shell)
    bus.theme_changed.connect(_on_theme)
    try:
        # Имитация параллельного изменения другой секции на диске (Anti Lost-Update)
        external_cfg = load_config(cfg_path)
        external_cfg = external_cfg.model_copy(
            update={"media": MediaConfig(zoom_factor=1.5)}
        )
        save_config(external_cfg, cfg_path)

        tab.cmb_shell_mode.setCurrentIndex(tab.cmb_shell_mode.findData("carplay"))
        tab.cmb_ui_theme.setCurrentIndex(tab.cmb_ui_theme.findData("carplay"))
        assert tab.tbl_tracked.columnCount() == 6
        assert tab.tbl_tracked.item(0, 4).text() == r"C:\Apps\Spotify.exe"
        assert tab.is_dirty() is True

        assert tab.apply_changes() is True
        assert shell_events == ["carplay"]
        assert theme_events == ["carplay"]

        saved = load_config(cfg_path)
        assert saved.ui_shell_mode == "carplay"
        assert saved.ui_theme == "carplay"
        assert saved.media.zoom_factor == 1.5
        assert saved.tracked_apps[0].exe_path == r"C:\Apps\Spotify.exe"
        assert saved.tracked_apps[0].icon_path == r"C:\Apps\spotify.ico"
        assert saved.tracked_apps[0].show_on_home is True
    finally:
        try:
            bus.shell_mode_changed.disconnect(_on_shell)
            bus.theme_changed.disconnect(_on_theme)
        except Exception:
            pass
        tab.cleanup()
        tab.close()
