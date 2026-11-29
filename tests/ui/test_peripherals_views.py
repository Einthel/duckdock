"""UI-тесты виджетов беспроводной периферии в ShowcaseView и SensorsView."""
import time

import pytest
from PySide6.QtCore import Qt

from core.event_bus import bus
from core.i18n import I18nManager, t
from core.ui_base import TouchModuleView
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.widgets import PeripheralsSensorsWidget, PeripheralsShowcaseCard
from modules.telemetry.view import SensorsView
from ui.showcase_view import ShowcaseView


@pytest.fixture(autouse=True)
def reset_i18n():
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)
    yield
    mgr.set_language("ru", emit_signal=False)


def test_showcase_peripherals_card_filters_disconnected_and_retranslates(qapp):
    view = ShowcaseView()
    try:
        card = view.peripherals_card
        assert isinstance(card, TouchModuleView)
        assert card.focusPolicy() == Qt.NoFocus

        active_mouse = PeripheralBatteryInfo(
            device_id="pnp:m1",
            name="Superlight",
            category="mouse",
            battery_percent=85,
            is_connected=True,
            source="pnp",
            last_seen_ts=time.time(),
        )
        sleeping_hs = PeripheralBatteryInfo(
            device_id="gatt:h1",
            name="Sleeping Headset",
            category="headset",
            battery_percent=40,
            is_connected=False,
            source="gatt",
            last_seen_ts=time.time(),
        )

        bus.peripherals_updated.emit([active_mouse.model_dump(), sleeping_hs.model_dump()])
        assert card.lbl_empty.isHidden()
        assert card.items_layout.count() >= 2  # pill + stretch

        # Если остались только спящие устройства -> показывается пустое состояние
        bus.peripherals_updated.emit([sleeping_hs.model_dump()])
        assert not card.lbl_empty.isHidden()

        bus.language_changed.emit("en")
        assert card.lbl_title.text() == t("peripherals.title")
        assert card.lbl_empty.text() == t("peripherals.empty_active")
    finally:
        view.cleanup()
        view.deleteLater()


def test_sensors_peripherals_panel_shows_sleeping_and_triggers_refresh(qapp):
    panel = PeripheralsSensorsWidget()
    sensors = SensorsView(auto_start=False, peripherals_widget=panel)
    refreshes: list[bool] = []

    def _on_refresh():
        refreshes.append(True)

    bus.peripherals_refresh_requested.connect(_on_refresh)
    try:
        assert isinstance(panel, TouchModuleView)
        assert panel.focusPolicy() == Qt.NoFocus
        assert panel.btn_refresh.focusPolicy() == Qt.NoFocus

        sleeping_gp = PeripheralBatteryInfo(
            device_id="xinput:0",
            name="Xbox Pad",
            category="gamepad",
            battery_percent=25,
            is_connected=False,
            source="xinput",
            last_seen_ts=time.time(),
        )
        bus.peripherals_updated.emit([sleeping_gp.model_dump()])
        assert panel.lbl_empty.isHidden()
        assert panel.devices_layout.count() == 1

        panel.btn_refresh.click()
        assert len(refreshes) == 1

        bus.language_changed.emit("en")
        assert panel.btn_refresh.text() == t("peripherals.refresh_btn")
    finally:
        bus.peripherals_refresh_requested.disconnect(_on_refresh)
        sensors.cleanup()
        sensors.deleteLater()
