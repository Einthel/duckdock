"""
Тесты Вкладки 5 (GeneralSettingsTab), Вкладки 3 (DeckSettingsTab) и горячего
применения AppConfig в MainWindow через bus.app_config_updated.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent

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
        assert not hasattr(tab, "spn_target_fps")
        assert tab.spn_width.value() == 1024

        # Изменение поля переводит вкладку в dirty
        tab.spn_width.setValue(800)
        tab.sld_night_opacity.setValue(65)
        assert tab.lbl_night_opacity_val.text() == "65%"
        tab.sld_default_opacity.setValue(15)
        assert tab.lbl_default_opacity_val.text() == "15%"
        tab.spn_dimmer_step.setValue(10)
        tab.chk_mouse_barrier.setChecked(False)
        tab.cmb_shell_mode.setCurrentIndex(tab.cmb_shell_mode.findData("duckmain"))
        tab.cmb_ui_theme.setCurrentIndex(tab.cmb_ui_theme.findData("duckmain"))
        en_idx = tab.cmb_language.findData("en")
        tab.cmb_language.setCurrentIndex(en_idx)
        assert tab.is_dirty() is True

        # Применение сохраняет на диск и эмитирует bus.app_config_updated
        shell_events: list[str] = []
        theme_events: list[str] = []
        def _on_shell(val: str) -> None:
            shell_events.append(val)
        def _on_theme(val: str) -> None:
            theme_events.append(val)
        bus.shell_mode_changed.connect(_on_shell)
        bus.theme_changed.connect(_on_theme)
        try:
            assert tab.apply_changes() is True
        finally:
            for sig, slot in (
                (bus.shell_mode_changed, _on_shell),
                (bus.theme_changed, _on_theme),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

        assert tab.is_dirty() is False
        assert len(received_payloads) == 1
        assert received_payloads[0]["display"]["width"] == 800
        assert received_payloads[0]["language"] == "en"
        assert received_payloads[0]["stealth"]["mouse_barrier_enabled"] is False
        assert shell_events == ["duckmain"]
        assert theme_events == ["duckmain"]

        saved_cfg = load_config(cfg_path)
        assert saved_cfg.display.width == 800
        assert saved_cfg.display.target_fps == 60
        assert saved_cfg.dimmer.default_opacity == 0.15
        assert saved_cfg.dimmer.night_mode_opacity == 0.65
        assert saved_cfg.dimmer.step == 0.10
        assert saved_cfg.stealth.mouse_barrier_enabled is False
        assert saved_cfg.ui_shell_mode == "duckmain"
        assert saved_cfg.ui_theme == "duckmain"
        assert saved_cfg.language == "en"

        # Повторное изменение и сброс (discard_changes)
        tab.spn_height.setValue(720)
        assert tab.is_dirty() is True
        tab.discard_changes()
        assert tab.is_dirty() is False
        assert tab.spn_height.value() == 600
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
        assert "Windows" in tab.chk_autostart.text()
        assert tab.spn_focus_delay.suffix() == " мс"
        assert tab.spn_cursor_delay.suffix() == " мс"
        assert tab.btn_reset_defaults.text() == "Сбросить настройки"

        I18nManager().set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert "Launch on Windows startup" in tab.chk_autostart.text()
        assert tab.spn_focus_delay.suffix() == " ms"
        assert tab.spn_cursor_delay.suffix() == " ms"
        assert tab.btn_reset_defaults.text() == "Reset Defaults"
        assert tab.btn_preset_stealth.text() == "Games / IDE (Stealth)"
        assert tab.btn_open_config_folder.text() == "Open Folder"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_deck_settings_tab_in_settings_center(qapp, tmp_path):
    SettingsCenterManager.register_tab_factory(
        "deck", lambda: DeckSettingsTab(config_path=str(tmp_path / "deck.json"))
    )
    win = SettingsCenterManager.open_settings(tab_index="deck")
    deck_tab = win.get_tab("deck")
    assert isinstance(deck_tab, DeckSettingsTab)
    assert isinstance(win.get_tab("general"), GeneralSettingsTab)
    assert win._tabs[0] is win.get_tab("general")
    assert deck_tab.editor_widget._save_shortcut.context() == Qt.WidgetWithChildrenShortcut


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
                mouse_barrier_enabled=False,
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
        assert win.mouse_barrier.enabled is False
        assert win.process_watcher.tracked_apps == ["test.exe"]

        bus.dimmer_preview_requested.emit(0.42)
        assert win.dimmer.target_opacity == pytest.approx(0.42)
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


@pytest.mark.gui
def test_audio_settings_tab_panel_sound_device_and_hot_reload(qapp, tmp_path):
    from modules.audio.settings_tab import AudioSettingsTab
    from modules.deck.sound_engine import DeckSoundEngine
    from modules.deck.view import DeckView

    class _FakeAudioMgr:
        def get_playback_devices(self):
            return []

        def get_default_playback_device_id(self):
            return None

        def get_capture_devices(self):
            return []

        def get_default_capture_device_id(self):
            return None

        def get_mic_volume(self):
            return 1.0

        def is_mic_muted(self):
            return False

    cfg_path = tmp_path / "config.json"
    tab = AudioSettingsTab(audio_manager=_FakeAudioMgr(), config=AppConfig(), config_path=cfg_path)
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
        assert tab.is_dirty() is True

        assert tab.apply_changes() is True
        saved_cfg = load_config(cfg_path)
        assert saved_cfg.audio.panel_sound_device_id == "test-device-id-123"
        assert saved_cfg.audio.panel_sound_volume == 45
        assert sound_engine.audio_device_id == "test-device-id-123"
        assert sound_engine.volume == pytest.approx(0.45)

        # Проверяем, что Микрофон и Звук панели расположены рядом с равной шириной (50/50)
        tab.resize(1000, 700)
        tab.show()
        qapp.processEvents()
        assert tab.grp_mic.y() == tab.grp_panel_sound.y()
        assert abs(tab.grp_mic.width() - tab.grp_panel_sound.width()) <= 2

        # Проверяем кнопку "Проверить" и заглушку шестерёнки
        assert tab.btn_test_panel_sound.text() == "Проверить"
        assert tab.btn_panel_sound_settings.text() == "⚙"
        assert tab.btn_panel_sound_settings.property("class") == "center-icon-btn"

        with pytest.MonkeyPatch.context() as mp:
            played = []
            mp.setattr("modules.audio.settings_tab.QSoundEffect.play", lambda self: played.append(self.volume()))
            tab.btn_test_panel_sound.click()
            assert len(played) == 1
            assert played[0] == pytest.approx(0.45)
    finally:
        tab.cleanup()
        tab.close()
        deck_view.cleanup()
        deck_view.close()
        sound_engine.cleanup()


@pytest.mark.gui
def test_general_settings_tab_ignores_wheel_on_inputs(qapp, tmp_path):
    tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        initial_width = tab.spn_width.value()
        initial_opacity = tab.sld_night_opacity.value()
        initial_lang_idx = tab.cmb_language.currentIndex()

        for widget in (tab.spn_width, tab.sld_night_opacity, tab.cmb_language):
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
        assert tab.sld_night_opacity.value() == initial_opacity
        assert tab.cmb_language.currentIndex() == initial_lang_idx
        assert tab.is_dirty() is False
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_preserves_duckmain_and_media_anti_lost_update(qapp, tmp_path):
    from core.config_schema import DuckMainConfig, MediaConfig, save_config

    cfg_path = tmp_path / "config.json"
    initial_cfg = AppConfig(
        language="ru",
        ui_shell_mode="duckmain",
        ui_theme="duckmain",
        duckmain=DuckMainConfig(dock_size_preset="compact", default_start_view="dashboard"),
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
    try:
        # Имитация параллельного изменения другой секции на диске (Anti Lost-Update)
        external_cfg = load_config(cfg_path)
        external_cfg = external_cfg.model_copy(
            update={"media": MediaConfig(zoom_factor=1.5)}
        )
        save_config(external_cfg, cfg_path)

        tab.spn_focus_delay.setValue(110)
        assert tab.is_dirty() is True
        assert tab.apply_changes() is True

        saved = load_config(cfg_path)
        assert saved.stealth.focus_restore_delay_ms == 110
        assert saved.ui_shell_mode == "duckmain"
        assert saved.ui_theme == "duckmain"
        assert saved.duckmain.dock_size_preset == "compact"
        assert saved.duckmain.default_start_view == "dashboard"
        assert saved.media.zoom_factor == 1.5
        assert len(saved.tracked_apps) == 1
        assert saved.tracked_apps[0].process_name == "Spotify.exe"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_screen_test_overlay_and_cleanup(qapp, tmp_path):
    tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        assert tab.btn_test_screen.text() == "Тест экрана"
        tab.cmb_screen_index.setCurrentIndex(0)
        tab._on_test_screen()
        assert tab._screen_test_overlay is not None
        assert tab._screen_test_overlay.isVisible() is True
        assert tab._screen_test_timer.isActive() is True

        tab.cleanup()
        assert tab._screen_test_overlay is None
        assert tab._screen_test_timer.isActive() is False
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_legacy_target_fps_backward_compatibility(qapp, tmp_path):
    cfg_path = tmp_path / "legacy_config.json"
    legacy_payload = {
        "language": "ru",
        "display": {
            "screen_index": 0,
            "width": 1024,
            "height": 600,
            "target_fps": 144,
        },
        "stealth": {
            "enable_stealth_focus": True,
            "anti_cursor_warp": True,
        },
    }
    cfg_path.write_text(json.dumps(legacy_payload), encoding="utf-8")

    tab = GeneralSettingsTab(config_path=cfg_path)
    try:
        assert not hasattr(tab, "spn_target_fps")
        assert tab.chk_mouse_barrier.isChecked() is True
        tab.spn_width.setValue(1280)
        assert tab.apply_changes() is True

        saved = load_config(cfg_path)
        assert saved.display.width == 1280
        assert saved.display.target_fps == 144
        assert saved.stealth.mouse_barrier_enabled is True
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_display_topology_preview_screens_negative_coords_click_and_cleanup(qapp, tmp_path):
    from modules.settings.widgets.display_topology import _DisplayTopologyPreview

    class _FakeScreen:
        def __init__(self, rect: QRect, dpr: float = 1.0) -> None:
            self._rect = rect
            self._dpr = dpr

        def geometry(self) -> QRect:
            return self._rect

        def devicePixelRatio(self) -> float:  # noqa: N802
            return self._dpr

    # 1. Пустой список экранов
    preview = _DisplayTopologyPreview()
    preview.resize(520, 140)
    try:
        with patch("modules.settings.widgets.display_topology.QGuiApplication.screens", return_value=[]):
            assert preview._compute_screen_rects() == []
            assert preview.grab() is not None

        # 2. Один экран
        single = [_FakeScreen(QRect(0, 0, 1920, 1080), 1.25)]
        with patch("modules.settings.widgets.display_topology.QGuiApplication.screens", return_value=single), \
             patch("modules.settings.widgets.display_topology.QGuiApplication.primaryScreen", return_value=single[0]):
            rects = preview._compute_screen_rects()
            assert len(rects) == 1
            assert rects[0][0] == 0
            assert preview.grab() is not None

        # 3. Два экрана с отрицательными координатами и выбор кликом внутри GeneralSettingsTab
        left_neg = _FakeScreen(QRect(-1024, 240, 1024, 600), 1.0)
        main_scr = _FakeScreen(QRect(0, 0, 2560, 1440), 1.5)
        with patch("modules.settings.widgets.display_topology.QGuiApplication.screens", return_value=[left_neg, main_scr]), \
             patch("modules.settings.widgets.display_topology.QGuiApplication.primaryScreen", return_value=main_scr), \
             patch("modules.settings.center.general_tab.QGuiApplication.screens", return_value=[left_neg, main_scr]), \
             patch("modules.settings.center.general_tab.QGuiApplication.primaryScreen", return_value=main_scr):
            tab = GeneralSettingsTab(
                config=AppConfig(display=DisplayConfig(screen_index=1)),
                config_path=tmp_path / "cfg.json",
            )
            try:
                tab.display_topology.resize(560, 144)
                rects = tab.display_topology._compute_screen_rects()
                assert len(rects) == 2
                for _idx, rect, _scr in rects:
                    assert rect.left() >= 0
                    assert rect.top() >= 0
                    assert rect.right() <= tab.display_topology.width()
                    assert rect.bottom() <= tab.display_topology.height()
                assert tab.display_topology.grab() is not None
                assert len(tab.display_topology._screen_rects) == 2

                target_center = tab.display_topology._screen_rects[0][1].center()
                ev = QMouseEvent(
                    QMouseEvent.Type.MouseButtonPress,
                    target_center,
                    target_center,
                    Qt.LeftButton,
                    Qt.LeftButton,
                    Qt.NoModifier,
                )
                tab.display_topology.mousePressEvent(ev)
                assert tab.display_topology.selected_index() == 0
                assert tab.cmb_screen_index.currentData() == 0
                assert tab.is_dirty() is True
            finally:
                tab.cleanup()
                assert tab.display_topology._signals_connected is False
                tab.close()
    finally:
        preview.cleanup()
        preview.close()


@pytest.mark.gui
def test_general_settings_tab_stealth_presets_and_fallback_spoiler(qapp, tmp_path):
    tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        # Спойлер fallback_geometry по умолчанию свёрнут
        assert tab.btn_fallback_spoiler.isChecked() is False
        assert tab.fallback_container.isHidden() is True
        assert tab.btn_fallback_spoiler.arrowType() == Qt.RightArrow

        tab.btn_fallback_spoiler.click()
        assert tab.btn_fallback_spoiler.isChecked() is True
        assert tab.fallback_container.isHidden() is False
        assert tab.btn_fallback_spoiler.arrowType() == Qt.DownArrow

        # Пресет "Ввод текста"
        tab.btn_preset_typing.click()
        assert tab.chk_lock_input.isChecked() is True
        assert tab.btn_preset_typing.property("active") == "true"
        assert tab.btn_preset_stealth.property("active") == "false"

        # Пресет "Игры / IDE (Stealth)"
        tab.btn_preset_stealth.click()
        assert tab.chk_stealth_focus.isChecked() is True
        assert tab.chk_anti_warp.isChecked() is True
        assert tab.chk_mouse_barrier.isChecked() is True
        assert tab.chk_lock_input.isChecked() is False
        assert tab.spn_focus_delay.value() == 80
        assert tab.spn_cursor_delay.value() == 25
        assert tab.btn_preset_stealth.property("active") == "true"
        assert tab.btn_preset_typing.property("active") == "false"

        # Ручное изменение задержки снимает подсветку пресета
        tab.spn_focus_delay.setValue(120)
        assert tab.btn_preset_stealth.property("active") == "false"
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_dimmer_preview_and_cleanup(qapp, tmp_path):
    tab = GeneralSettingsTab(
        config=AppConfig(dimmer=DimmerConfig(default_opacity=0.10, night_mode_opacity=0.75)),
        config_path=tmp_path / "cfg.json",
    )
    levels: list[float] = []
    def _on_dimmer_preview(val: float) -> None:
        levels.append(val)
    bus.dimmer_preview_requested.connect(_on_dimmer_preview)
    try:
        tab.btn_test_dimmer.click()
        assert levels == [pytest.approx(0.75)]
        assert tab._dimmer_preview_active is True
        assert tab._dimmer_preview_timer.isActive() is True
        assert tab.btn_test_dimmer.isEnabled() is False

        tab._on_dimmer_preview_timeout()
        assert levels[-1] == pytest.approx(0.10)
        assert tab._dimmer_preview_active is False
        assert tab.btn_test_dimmer.isEnabled() is True

        # Повторный запуск и гарантированный сброс в cleanup()
        tab.btn_test_dimmer.click()
        assert tab._dimmer_preview_timer.isActive() is True
        tab.cleanup()
        assert tab._dimmer_preview_timer.isActive() is False
        assert tab._dimmer_preview_active is False
        assert levels[-1] == pytest.approx(0.10)
    finally:
        try:
            bus.dimmer_preview_requested.disconnect(_on_dimmer_preview)
        except Exception:
            pass
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_diagnostics_reset_and_prod_none_path(qapp, tmp_path, monkeypatch):
    prod_cfg = tmp_path / "prod_config.json"
    monkeypatch.setattr("core.config_schema._resolve_config_path", lambda _p=None: prod_cfg)
    monkeypatch.setattr("modules.settings.center.general_tab.resolve_config_path", lambda _p=None: prod_cfg)
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--use-angle=d3d11")

    tab = GeneralSettingsTab(config_path=None)
    try:
        # Диагностические метки заполнены
        assert tab.lbl_diag_version_val.text() != ""
        assert tab.lbl_diag_dpi_val.text() != ""
        assert tab.lbl_diag_igpu_val.text() != ""
        assert "--use-angle=d3d11" in tab.lbl_diag_igpu_val.toolTip()
        assert tab.lbl_diag_screen_val.text() != ""
        assert tab.lbl_diag_config_path_val.text() == str(prod_cfg)

        # Кнопка "Открыть папку"
        with patch("modules.settings.center.general_tab.QDesktopServices.openUrl", return_value=True) as mock_open:
            tab.btn_open_config_folder.click()
            mock_open.assert_called_once()
            opened_url = mock_open.call_args[0][0]
            assert Path(opened_url.toLocalFile()) == prod_cfg.parent

        # Изменяем поля и сохраняем с _config_path=None
        tab.spn_width.setValue(1280)
        tab.chk_mouse_barrier.setChecked(False)
        assert tab.apply_changes() is True
        assert prod_cfg.exists()
        saved = load_config(prod_cfg)
        assert saved.display.width == 1280
        assert saved.stealth.mouse_barrier_enabled is False

        # Отмена сброса не меняет значения и не ставит dirty
        monkeypatch.setattr(tab, "_confirm_reset_defaults", lambda: False)
        tab.btn_reset_defaults.click()
        assert tab.spn_width.value() == 1280
        assert tab.is_dirty() is False

        # Подтверждение сброса восстанавливает AppConfig() и помечает dirty
        monkeypatch.setattr(tab, "_confirm_reset_defaults", lambda: True)
        tab.btn_reset_defaults.click()
        defaults = AppConfig()
        assert tab.spn_width.value() == defaults.display.width
        assert tab.chk_mouse_barrier.isChecked() is defaults.stealth.mouse_barrier_enabled
        assert tab.is_dirty() is True
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.gui
def test_general_settings_tab_display_and_stealth_side_by_side(qapp, tmp_path):
    tab = GeneralSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
    try:
        tab.resize(1120, 800)
        tab.show()
        qapp.processEvents()

        # "Целевой дисплей" и "Stealth Focus и защита ввода" на одной строке с равной шириной (50/50)
        assert tab.grp_display.y() == tab.grp_stealth.y()
        assert abs(tab.grp_display.width() - tab.grp_stealth.width()) <= 2

        # "Тест экрана" в одной строке с "Индекс экрана", а "Заполнить из экрана" — со спойлером
        cmb_cy = tab.cmb_screen_index.y() + tab.cmb_screen_index.height() / 2
        test_cy = tab.btn_test_screen.y() + tab.btn_test_screen.height() / 2
        assert abs(cmb_cy - test_cy) <= 4

        spoiler_cy = tab.btn_fallback_spoiler.y() + tab.btn_fallback_spoiler.height() / 2
        fill_cy = tab.btn_fill_from_screen.y() + tab.btn_fill_from_screen.height() / 2
        assert abs(spoiler_cy - fill_cy) <= 4
        assert tab.btn_fill_from_screen.x() > tab.btn_fallback_spoiler.x()
    finally:
        tab.cleanup()
        tab.close()
