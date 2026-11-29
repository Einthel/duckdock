"""Тесты вкладки настроек периферии (PeripheralsSettingsTab)."""
import pytest

from core.event_bus import bus
from core.i18n import I18nManager, t
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.settings_tab import PeripheralsSettingsTab
from modules.settings.center.window import SettingsCenterWindow
from modules.settings.config import load_config


@pytest.fixture(autouse=True)
def reset_i18n():
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)
    yield
    mgr.set_language("ru", emit_signal=False)


def test_peripherals_settings_tab_apply_discard_and_devices(qapp, tmp_path):
    cfg_path = tmp_path / "config.json"
    tab = PeripheralsSettingsTab(config_path=cfg_path)
    received: list[dict] = []

    def _on_cfg(payload: dict):
        received.append(payload)

    bus.peripherals_config_updated.connect(_on_cfg)
    try:
        assert tab.is_dirty() is False
        assert tab.tbl_devices.isHidden()

        dev = PeripheralBatteryInfo(
            device_id="pnp:m1",
            name="HID Mouse",
            category="other",
            battery_percent=70,
            source="pnp",
        )
        bus.peripherals_updated.emit([dev.model_dump()])
        assert not tab.tbl_devices.isHidden()
        assert tab.tbl_devices.rowCount() == 1

        # Меняем настройки и алиас
        tab.spin_poll_interval.setValue(60)
        tab.spin_low_threshold.setValue(20)
        alias_edit, cat_combo, hide_chk = tab._row_controls["pnp:m1"]
        alias_edit.setText("Superlight")
        cat_combo.setCurrentIndex(cat_combo.findData("mouse"))
        hide_chk.setChecked(True)
        assert tab.is_dirty() is True

        # Применяем
        assert tab.apply_changes() is True
        assert tab.is_dirty() is False
        assert len(received) == 1
        assert received[0]["poll_interval_sec"] == 60
        assert received[0]["low_battery_threshold"] == 20
        assert received[0]["aliases"]["pnp:m1"] == "Superlight"
        assert received[0]["categories"]["pnp:m1"] == "mouse"
        assert "pnp:m1" in received[0]["hidden_devices"]

        saved = load_config(cfg_path)
        assert saved.peripherals.poll_interval_sec == 60

        # Отмена изменений
        tab.spin_poll_interval.setValue(120)
        assert tab.is_dirty() is True
        tab.discard_changes()
        assert tab.is_dirty() is False
        assert tab.spin_poll_interval.value() == 60

        # Локализация
        I18nManager().set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert tab.grp_general.title() == t("peripherals.settings.group_general")
    finally:
        bus.peripherals_config_updated.disconnect(_on_cfg)
        tab.cleanup()
        tab.deleteLater()


def test_settings_center_window_registers_peripherals_tab(qapp):
    win = SettingsCenterWindow()
    try:
        assert len(win._tabs) == 6
        assert len(win._nav_buttons) == 6
        win.register_tab(5, PeripheralsSettingsTab())
        assert isinstance(win._tabs[5], PeripheralsSettingsTab)
    finally:
        win._skip_close_dialog = True
        win.close()
        win.deleteLater()
