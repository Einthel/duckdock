"""
Unit-тесты для TelemetrySettingsTab, TelemetryWorker.set_interval и SensorsView.apply_telemetry_config (Этап 5).
"""
from PySide6.QtCore import Qt
import pytest

from core.event_bus import bus
from core.i18n import I18nManager
from modules.settings.config import AppConfig, TelemetryCardConfig, TelemetryConfig, load_config
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.settings_tab import TelemetrySettingsTab
from modules.telemetry.view import SensorsView
from modules.telemetry.worker import TelemetryWorker


@pytest.mark.unit
def test_telemetry_worker_set_interval():
    """Проверка клампинга интервала в TelemetryWorker.set_interval()."""
    worker = TelemetryWorker(interval_ms=1000)
    worker.set_interval(100)
    assert worker.interval_ms == 250
    worker.set_interval(20000)
    assert worker.interval_ms == 10000
    worker.set_interval(500)
    assert worker.interval_ms == 500


@pytest.mark.unit
def test_sensors_view_apply_telemetry_config_preserves_cards(qapp):
    """
    Проверка перестройки пресетов (hero_only / compact_6 / noc_2_4), °C/°F и порогов
    в SensorsView без пересоздания виджетов карточек.
    """
    view = SensorsView(auto_start=False)
    try:
        cpu_card_ref = view._cards_by_id["cpu"]
        ram_card_ref = view._cards_by_id["ram"]

        # 1. hero_only + Fahrenheit + custom warn_temp
        cfg_hero = TelemetryConfig(
            preset="hero_only",
            poll_interval_ms=500,
            temp_unit="F",
            cards=[
                TelemetryCardConfig(id="cpu", visible=True, order=0, warn_temp=50, crit_temp=80),
                TelemetryCardConfig(id="gpu", visible=True, order=1),
                TelemetryCardConfig(id="ram", visible=True, order=2),
                TelemetryCardConfig(id="network", visible=True, order=3),
                TelemetryCardConfig(id="nvme", visible=True, order=4),
                TelemetryCardConfig(id="chassis", visible=True, order=5),
            ],
        )
        view.apply_telemetry_config(cfg_hero.model_dump())
        assert view._cards_by_id["cpu"] is cpu_card_ref
        assert view._cards_by_id["ram"] is ram_card_ref
        assert view._cards_by_id["ram"].isHidden() is not False
        assert view._hero_layout.count() == 2
        assert view._grid_layout.count() == 0

        snap = TelemetrySnapshot(cpu_temp=55.0, gpu_temp=45.0, storage_temp=40.0)
        view.update_snapshot(snap)
        assert "°F" in view.lbl_cpu_temp.text()
        assert "#f59e0b" in view.lbl_cpu_temp.styleSheet()

        # 2. compact_6
        cfg_compact = TelemetryConfig(preset="compact_6", temp_unit="C")
        view.apply_telemetry_config(cfg_compact.model_dump())
        assert view._hero_layout.count() == 3
        assert view._grid_layout.count() == 3
        assert "°C" in view.lbl_cpu_temp.text()
    finally:
        view.cleanup()
        view.deleteLater()


@pytest.mark.unit
def test_telemetry_settings_tab_apply_discard_and_reorder(qapp, tmp_path):
    """Проверка TelemetrySettingsTab: порядок карточек, apply_changes(), discard_changes() и i18n."""
    cfg_file = tmp_path / "config.json"
    cfg = AppConfig()
    tab = TelemetrySettingsTab(config=cfg, config_path=cfg_file)
    received = []
    def _on_cfg(payload):
        received.append(payload)

    bus.telemetry_config_updated.connect(_on_cfg)

    try:
        assert tab.is_dirty() is False

        # Перемещаем 2-ю строку (gpu) вверх
        tab.tbl_cards.setCurrentCell(1, 0)
        tab.btn_move_up.click()
        assert tab.tbl_cards.item(0, 0).data(Qt.UserRole) == "gpu"
        assert tab.is_dirty() is True

        tab.spn_interval.setValue(500)
        idx_f = tab.cmb_temp_unit.findData("F")
        tab.cmb_temp_unit.setCurrentIndex(idx_f)

        tab.apply_changes()
        assert tab.is_dirty() is False
        assert len(received) == 1
        assert received[0]["poll_interval_ms"] == 500
        assert received[0]["temp_unit"] == "F"
        assert received[0]["cards"][0]["id"] == "gpu"

        reloaded = load_config(cfg_file)
        assert reloaded.telemetry.poll_interval_ms == 500
        assert reloaded.telemetry.temp_unit == "F"

        tab.spn_interval.setValue(2000)
        assert tab.is_dirty() is True
        tab.discard_changes()
        assert tab.is_dirty() is False
        assert tab.spn_interval.value() == 500

        mgr = I18nManager()
        mgr.set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert "HardwareMonitor" in tab.grp_general.title()
        mgr.set_language("ru", emit_signal=False)
        tab.retranslate_ui()
    finally:
        try:
            bus.telemetry_config_updated.disconnect(_on_cfg)
        except Exception:
            pass
        tab.deleteLater()
