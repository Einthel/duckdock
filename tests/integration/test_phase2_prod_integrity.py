"""
Интеграционные тесты Фазы 2:
- Production-ветка сохранения config.json (_config_path=None) без lost-update гонки;
- Защита _resolve_config_path() от sys._MEIPASS при sys.frozen=True;
- Сквозные сценарии Peripherals (кэш -> таблица настроек, alert_sound -> DeckSoundEngine);
- Регрессии Фазы 1/2 (AudioExecutor, MediaHubView, FocusGuardian DPI 150%).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QObject, Signal
import pytest

from core.focus_guardian import FocusGuardian
from core.i18n import I18nManager
from modules.audio.settings_tab import AudioSettingsTab
from modules.deck.executors import AudioExecutor
from modules.deck.models import AudioActionParams
from modules.deck.view import DeckView
from modules.media.settings_tab import MediaSettingsTab
from modules.media.view import MediaHubView
from modules.peripherals.models import PeripheralBatteryInfo, PeripheralsConfig as PeripheralsModuleConfig
from modules.peripherals.providers.base import BatteryProvider
from modules.peripherals.service import PeripheralsService
from core import config_schema as cfg_mod
from core.config_schema import AppConfig, MediaServiceConfig, PeripheralsConfig, load_config, save_config
from modules.peripherals.settings_tab import PeripheralsSettingsTab
from modules.settings.center.general_tab import GeneralSettingsTab
from modules.settings.center.window import SettingsCenterWindow
from modules.telemetry.settings_tab import TelemetrySettingsTab
from ui.showcase_view import ShowcaseView


class _DummyProvider(BatteryProvider):
    name = "dummy"

    def __init__(self, devices: list[PeripheralBatteryInfo]) -> None:
        self._devices = devices

    def is_supported(self) -> bool:
        return True

    def poll(self) -> list[PeripheralBatteryInfo]:
        return list(self._devices)


class _DummyAudioManager:
    def __init__(self) -> None:
        self.outputs = [
            SimpleNamespace(id="dev-out-1", name="Speakers"),
            SimpleNamespace(id="dev-out-2", name="Headphones"),
        ]
        self.captures = [SimpleNamespace(id="dev-mic-1", name="Mic")]

    def get_playback_devices(self):
        return list(self.outputs)

    def get_capture_devices(self):
        return list(self.captures)

    def get_default_playback_device_id(self):
        return "dev-out-1"

    def get_default_capture_device_id(self):
        return "dev-mic-1"

    def get_mic_volume(self) -> float:
        return 0.75

    def is_mic_muted(self) -> bool:
        return False

    def set_default_playback_device(self, _dev_id: str) -> bool:
        return True

    def set_default_capture_device(self, _dev_id: str) -> bool:
        return True


def _patch_prod_config_path(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    """Перенаправляет _resolve_config_path(None) на тестовый файл, имитируя _config_path=None."""
    monkeypatch.setattr(cfg_mod, "_resolve_config_path", lambda p=None: Path(p) if p is not None else target)


@pytest.mark.integration
def test_prod_branch_no_lost_update_across_all_tabs(qapp, monkeypatch, tmp_path: Path):
    """
    Все вкладки с _config_path=None перечитывают актуальный config.json с диска
    и не затирают секции друг друга (в т.ч. peripherals, media, telemetry, audio).
    """
    prod_cfg_path = tmp_path / "config.json"
    initial = AppConfig(
        language="ru",
        peripherals=PeripheralsConfig(
            enabled=True,
            poll_interval_sec=60,
            low_battery_threshold=18,
            alert_sound_enabled=False,
            aliases={"dev-1": "MyMouse"},
        ),
    )
    assert save_config(initial, prod_cfg_path) is True
    _patch_prod_config_path(monkeypatch, prod_cfg_path)

    fake_audio_mgr = _DummyAudioManager()

    general_tab = GeneralSettingsTab(config_path=None)
    media_tab = MediaSettingsTab(config_path=None)
    telemetry_tab = TelemetrySettingsTab(config_path=None)
    audio_tab = AudioSettingsTab(audio_manager=fake_audio_mgr, config_path=None)
    peripherals_tab = PeripheralsSettingsTab(config_path=None)

    try:
        # 1. Меняем настройки на каждой вкладке (имитация одновременного редактирования в SettingsCenter)
        peripherals_tab.spin_low_threshold.setValue(25)
        assert peripherals_tab.apply_changes() is True

        media_tab.sld_zoom.setValue(125)
        assert media_tab.apply_changes() is True

        telemetry_tab.spn_interval.setValue(2000)
        assert telemetry_tab.apply_changes() is True

        general_tab.spn_default_opacity.setValue(0.65)
        general_tab.sld_panel_sound_volume.setValue(55)
        assert general_tab.apply_changes() is True

        audio_tab.lst_hidden_processes.addItem("discord.exe")
        assert audio_tab.apply_changes() is True

        # Проверяем итоговый config.json на диске
        final_cfg = load_config(prod_cfg_path)
        assert final_cfg.peripherals.low_battery_threshold == 25
        assert final_cfg.peripherals.aliases == {"dev-1": "MyMouse"}
        assert final_cfg.media.zoom_factor == 1.25
        assert final_cfg.telemetry.poll_interval_ms == 2000
        assert final_cfg.dimmer.default_opacity == 0.65
        assert final_cfg.audio.panel_sound_volume == 55
        assert "discord.exe" in final_cfg.audio.hidden_process_names
    finally:
        for tab in (general_tab, media_tab, telemetry_tab, audio_tab, peripherals_tab):
            tab.cleanup()
        I18nManager().set_language("ru", emit_signal=False)


@pytest.mark.integration
def test_settings_center_apply_all_preserves_all_sections(qapp, monkeypatch, tmp_path: Path):
    """SettingsCenterWindow.apply_all() с _config_path=None сохраняет все изменённые вкладки без потерь."""
    prod_cfg_path = tmp_path / "config.json"
    assert save_config(AppConfig(), prod_cfg_path) is True
    _patch_prod_config_path(monkeypatch, prod_cfg_path)

    fake_audio_mgr = _DummyAudioManager()
    win = SettingsCenterWindow()
    win.register_tab(0, MediaSettingsTab(config_path=None))
    win.register_tab(1, TelemetrySettingsTab(config_path=None))
    win.register_tab(3, AudioSettingsTab(audio_manager=fake_audio_mgr, config_path=None))
    win.register_tab(4, GeneralSettingsTab(config_path=None))
    win.register_tab(5, PeripheralsSettingsTab(config_path=None))
    try:
        win._tabs[0].sld_zoom.setValue(110)
        win._tabs[1].spn_interval.setValue(1500)
        win._tabs[4].spn_night_opacity.setValue(0.85)
        win._tabs[5].spin_poll_interval.setValue(90)

        assert win.apply_all() is True

        saved = load_config(prod_cfg_path)
        assert saved.media.zoom_factor == 1.1
        assert saved.telemetry.poll_interval_ms == 1500
        assert saved.dimmer.night_mode_opacity == 0.85
        assert saved.peripherals.poll_interval_sec == 90
    finally:
        win.cleanup()


@pytest.mark.integration
def test_showcase_language_switch_preserves_config_sections(qapp, monkeypatch, tmp_path: Path):
    """ShowcaseView._on_language_selected() перечитывает актуальный config.json и не затирает peripherals."""
    prod_cfg_path = tmp_path / "config.json"
    stale_cfg = AppConfig(language="ru")
    disk_cfg = AppConfig(
        language="ru",
        peripherals=PeripheralsConfig(low_battery_threshold=33, aliases={"id1": "Headset"}),
    )
    assert save_config(disk_cfg, prod_cfg_path) is True
    _patch_prod_config_path(monkeypatch, prod_cfg_path)

    I18nManager().set_language("ru", emit_signal=False)
    view = ShowcaseView(config=stale_cfg)
    try:
        view._on_language_selected("en")
        reloaded = load_config(prod_cfg_path)
        assert reloaded.language == "en"
        assert reloaded.peripherals.low_battery_threshold == 33
        assert reloaded.peripherals.aliases == {"id1": "Headset"}
    finally:
        I18nManager().set_language("ru", emit_signal=False)
        view.cleanup()


@pytest.mark.integration
def test_media_and_telemetry_apply_return_false_when_save_fails(qapp, monkeypatch, tmp_path: Path):
    """Вкладки Media и Telemetry возвращают False при ошибке save_config."""
    prod_cfg_path = tmp_path / "config.json"
    assert save_config(AppConfig(), prod_cfg_path) is True
    _patch_prod_config_path(monkeypatch, prod_cfg_path)

    media_tab = MediaSettingsTab(config_path=None)
    telemetry_tab = TelemetrySettingsTab(config_path=None)
    try:
        monkeypatch.setattr("modules.media.settings_tab.save_config", lambda *_a, **_kw: False)
        monkeypatch.setattr("modules.telemetry.settings_tab.save_config", lambda *_a, **_kw: False)

        assert media_tab.apply_changes() is False
        assert telemetry_tab.apply_changes() is False
    finally:
        media_tab.cleanup()
        telemetry_tab.cleanup()


@pytest.mark.unit
def test_resolve_config_path_never_uses_meipass(monkeypatch, tmp_path: Path):
    """В frozen-режиме _resolve_config_path() не пишет и не читает из sys._MEIPASS."""
    meipass_dir = tmp_path / "meipass_bundle"
    meipass_dir.mkdir()
    (meipass_dir / "config.json").write_text("{}", encoding="utf-8")

    exe_dir = tmp_path / "app_dir"
    exe_dir.mkdir()
    fake_exe = exe_dir / "DuckDock.exe"
    fake_exe.write_text("", encoding="utf-8")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass_dir), raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))

    # 1. Когда exe_dir доступен для записи — выбирается exe_dir/config.json
    resolved = cfg_mod._resolve_config_path(None)
    assert resolved == exe_dir / "config.json"
    assert meipass_dir not in resolved.parents

    # 2. Когда exe_dir недоступен для записи и config.json там нет — fallback в %APPDATA%/DuckDock/config.json
    appdata_dir = tmp_path / "appdata"
    monkeypatch.setenv("APPDATA", str(appdata_dir))
    monkeypatch.setattr(os, "access", lambda *_a, **_kw: False)
    resolved_fallback = cfg_mod._resolve_config_path(None)
    assert resolved_fallback == appdata_dir / "DuckDock" / "config.json"
    assert meipass_dir not in resolved_fallback.parents


@pytest.mark.integration
def test_peripherals_cache_populates_tab_immediately_and_alert_triggers_sound(qapp, tmp_path: Path):
    """
    1) PeripheralsSettingsTab мгновенно заполняется из кэша PeripheralsService при открытии.
    2) Низкий заряд вызывает bus.peripherals_alert_sound_requested -> DeckView.sound_engine.play_error().
    """
    low_dev = PeripheralBatteryInfo(
        device_id="hid-mouse-1",
        name="Logitech G Pro",
        category="mouse",
        battery_percent=10,
        is_connected=True,
        is_charging=False,
        provider="hid",
    )
    service = PeripheralsService(
        config=PeripheralsModuleConfig(enabled=True, low_battery_threshold=20, alert_sound_enabled=True),
        providers=[_DummyProvider([low_dev])],
    )

    mock_sound_engine = MagicMock()
    deck_cfg_path = tmp_path / "deck_config.json"
    deck_view = DeckView(config_path=str(deck_cfg_path), sound_engine=mock_sound_engine)
    tab = None
    try:
        # Опрос фиксирует устройство в кэше и триггерит alert sound
        service.poll_once()
        mock_sound_engine.play_error.assert_called_once()

        # Открытие вкладки настроек должно мгновенно заполнить таблицу из кэша
        cfg_file = tmp_path / "cfg.json"
        save_config(AppConfig(), cfg_file)
        tab = PeripheralsSettingsTab(config_path=cfg_file)
        assert tab.tbl_devices.rowCount() == 1
        assert tab.tbl_devices.item(0, 0).text() == "Logitech G Pro"
    finally:
        if tab is not None:
            tab.cleanup()
        deck_view.cleanup()
        service.cleanup()


@pytest.mark.unit
def test_audio_executor_negative_scenarios_no_fake_success():
    """AudioExecutor при ошибках возвращает (False, ...) без фейкового успеха."""
    bad_params = AudioActionParams(target="device", command="set_device", target_device_id="")
    ok, _msg = AudioExecutor.execute(bad_params, audio_manager=_DummyAudioManager())
    assert ok is False

    # Ошибка COM / исключение в focus_app должно вернуть False
    broken_mgr = MagicMock()
    broken_mgr.get_sessions.side_effect = RuntimeError("COM failure")
    broken_mgr.toggle_master_mute.side_effect = RuntimeError("COM failure")
    focus_params = AudioActionParams(target="focus_app", command="toggle_mute")
    with patch("modules.deck.executors._get_foreground_pid", return_value=1234):
        ok_focus, _msg_focus = AudioExecutor.execute(focus_params, audio_manager=broken_mgr)
    assert ok_focus is False


class _FakeSmtcBridge(QObject):
    state_updated = Signal(object)
    sessions_updated = Signal(list)

    def start(self) -> None:
        pass

    def select_session(self, _session_id: str) -> None:
        pass

    def send_action(self, _action: str) -> None:
        pass

    def cleanup(self) -> None:
        pass


@pytest.mark.integration
def test_media_hub_rebuild_buttons_and_retranslate_no_dangling_cpp(qapp):
    """MediaHubView._rebuild_service_buttons() + retranslate_ui() не обращается к удалённым кнопкам."""
    with patch("modules.media.view.HAS_WEBENGINE", False):
        view = MediaHubView(smtc_bridge=_FakeSmtcBridge())
        try:
            view._rebuild_service_buttons([
                MediaServiceConfig(id="ytm", label="YT Music", url="https://music.youtube.com"),
            ])
            I18nManager().set_language("en", emit_signal=True)
            view.retranslate_ui()
            assert view.btn_yt is None
            assert view.btn_twitch is None
        finally:
            I18nManager().set_language("ru", emit_signal=False)
            view.cleanup()


@pytest.mark.unit
def test_focus_guardian_hidpi_150_physical_coordinates():
    """FocusGuardian при 150% DPI корректно определяет границы физического 7" экрана."""
    # Основной монитор 2560x1440 (150% scale), 7" экран справа: x=2560..3584, y=840..1440
    fg = FocusGuardian(subscreen_rect=(2560, 840, 1024, 600))
    fg.update_primary_cursor(1800, 900)
    assert fg.last_primary_cursor_pos == (1800, 900)

    # Координата на физическом 7" экране не перезаписывает курсор основного экрана
    fg.update_primary_cursor(3000, 1000)
    assert fg.last_primary_cursor_pos == (1800, 900)
