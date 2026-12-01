"""
Тестирование загрузки и валидации конфигурации.
"""
import pytest
from pathlib import Path
from pydantic import ValidationError
from core.config import (
    load_config,
    AppConfig,
    MediaServiceConfig,
    MediaConfig,
    TelemetryCardConfig,
    TelemetryConfig,
    AudioConfig,
)
from core.event_bus import bus


@pytest.mark.unit
def test_default_config_values():
    config = AppConfig()
    assert config.display.width == 1024
    assert config.display.height == 600
    assert config.layout.sidebar_width == 104
    assert config.layout.workspace_width == 920
    assert config.stealth.enable_stealth_focus is True
    assert config.dimmer.night_mode_opacity == 0.50

    # Дефолтные значения новых секций
    assert isinstance(config.media, MediaConfig)
    assert config.media.adblock_enabled is True
    assert config.media.zoom_factor == 1.0
    assert config.media.user_agent_mode == "chrome"
    assert [s.id for s in config.media.services] == ["youtube_music", "youtube", "twitch"]
    assert all(isinstance(s, MediaServiceConfig) and s.enabled for s in config.media.services)

    assert isinstance(config.telemetry, TelemetryConfig)
    assert config.telemetry.preset == "noc_2_4"
    assert config.telemetry.poll_interval_ms == 1000
    assert config.telemetry.temp_unit == "C"
    assert config.telemetry.source_priority == "lhm"
    assert [c.id for c in config.telemetry.cards] == [
        "cpu", "gpu", "ram", "network", "nvme", "chassis"
    ]
    assert all(isinstance(c, TelemetryCardConfig) and c.visible for c in config.telemetry.cards)

    assert isinstance(config.audio, AudioConfig)
    assert config.audio.hidden_device_ids == []
    assert config.audio.quick_toggle_device_ids == []
    assert config.audio.preferred_mic_id is None
    assert config.audio.hidden_process_names == []


@pytest.mark.unit
def test_load_config_from_file(tmp_path):
    test_json = tmp_path / "test_config.json"
    test_json.write_text("""{
        "display": {"width": 1024, "height": 768},
        "layout": {"sidebar_width": 100}
    }""", encoding="utf-8")

    cfg = load_config(test_json)
    assert cfg.display.width == 1024
    assert cfg.display.height == 768
    assert cfg.layout.sidebar_width == 100
    # Проверка дефолтных значений для неуказанных полей (обратная совместимость)
    assert cfg.stealth.enable_stealth_focus is True
    assert cfg.media.zoom_factor == 1.0
    assert len(cfg.media.services) == 3
    assert cfg.telemetry.preset == "noc_2_4"
    assert len(cfg.telemetry.cards) == 6
    assert cfg.audio.preferred_mic_id is None


@pytest.mark.unit
def test_load_partial_new_sections(tmp_path):
    test_json = tmp_path / "partial_config.json"
    test_json.write_text("""{
        "media": {"zoom_factor": 1.25, "adblock_enabled": false},
        "telemetry": {"temp_unit": "F", "poll_interval_ms": 2000},
        "audio": {"preferred_mic_id": "mic-1", "hidden_process_names": ["Discord.exe"]}
    }""", encoding="utf-8")

    cfg = load_config(test_json)
    assert cfg.media.zoom_factor == 1.25
    assert cfg.media.adblock_enabled is False
    assert cfg.media.user_agent_mode == "chrome"
    assert len(cfg.media.services) == 3

    assert cfg.telemetry.temp_unit == "F"
    assert cfg.telemetry.poll_interval_ms == 2000
    assert cfg.telemetry.preset == "noc_2_4"
    assert len(cfg.telemetry.cards) == 6

    assert cfg.audio.preferred_mic_id == "mic-1"
    assert cfg.audio.hidden_process_names == ["Discord.exe"]
    assert cfg.audio.hidden_device_ids == []


@pytest.mark.unit
@pytest.mark.parametrize("zoom", [0.49, 2.01])
def test_media_zoom_factor_bounds(zoom):
    with pytest.raises(ValidationError):
        MediaConfig(zoom_factor=zoom)


@pytest.mark.unit
@pytest.mark.parametrize("interval", [249, 10001])
def test_telemetry_poll_interval_bounds(interval):
    with pytest.raises(ValidationError):
        TelemetryConfig(poll_interval_ms=interval)


@pytest.mark.unit
def test_event_bus_settings_signals_exist():
    for sig_name in (
        "app_config_updated",
        "media_config_updated",
        "telemetry_config_updated",
        "audio_config_updated",
    ):
        assert hasattr(bus, sig_name)


@pytest.mark.unit
def test_load_nonexistent_config():
    cfg = load_config(Path("/nonexistent/path/config.json"))
    assert cfg.display.width == 1024


@pytest.mark.unit
def test_duckmain_shell_config_and_tracked_app_defaults():
    from core.config_schema import TrackedAppConfig
    from core.module_registry import HOME_MODULES, MODULES_BY_ID

    cfg = AppConfig()
    assert cfg.ui_shell_mode == "classic"
    assert cfg.ui_theme == "obsidian"

    legacy_app = TrackedAppConfig(name="Spotify", process_name="Spotify.exe", tab_index=5)
    assert legacy_app.exe_path is None
    assert legacy_app.icon_path is None
    assert legacy_app.show_on_home is True

    assert MODULES_BY_ID["general"].show_on_home is False
    assert MODULES_BY_ID["peripherals"].show_on_home is False
    assert MODULES_BY_ID["media"].show_on_home is True
    assert len(MODULES_BY_ID["media"].icon_bg_gradient) == 2
    assert all(m.show_on_home for m in HOME_MODULES)

    for sig_name in (
        "shell_mode_changed",
        "theme_changed",
        "open_app_requested",
        "home_requested",
        "dashboard_toggle_requested",
    ):
        assert hasattr(bus, sig_name)


@pytest.mark.unit
def test_legacy_carplay_dockplay_config_migration(tmp_path):
    legacy_path = tmp_path / "legacy_config.json"
    legacy_path.write_text(
        """{
  "ui_shell_mode": "carplay",
  "ui_theme": "carplay",
  "dockplay": {
    "dock_size_preset": "compact",
    "default_start_view": "dashboard",
    "pinned_dock_apps": ["media", "deck"],
    "auto_hide_inactive_windows": false,
    "strip_window_decorations": false
  }
}""",
        encoding="utf-8",
    )

    cfg = load_config(legacy_path)
    assert cfg.ui_shell_mode == "duckmain"
    assert cfg.ui_theme == "duckmain"
    assert cfg.duckmain.dock_size_preset == "compact"
    assert cfg.duckmain.default_start_view == "dashboard"
    assert cfg.duckmain.pinned_dock_apps == ["media", "deck"]
    assert cfg.duckmain.auto_hide_inactive_windows is False
    assert cfg.duckmain.strip_window_decorations is False
