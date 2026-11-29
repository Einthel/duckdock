"""UI-тесты интеграции модуля периферии в DuckDeck (кнопки, панель, редактор)."""
import time

import pytest
from PySide6.QtCore import Qt

from core.event_bus import bus
from core.i18n import I18nManager
from core.ui_base import TouchModuleView
from modules.deck.executors import SystemExecutor
from modules.deck.editor.widgets.touchbar_property_forms import TouchbarTelemetryForm
from modules.deck.editor.widgets.touchbar_section import TouchbarSectionWidget
from modules.deck.models import DeckActionConfig, DeckButtonConfig, SystemActionParams
from modules.deck.presets import ActionPresetsRegistry
from modules.deck.widgets.deck_button import DeckButtonWidget
from modules.deck.widgets.interactive_panel import DeckInteractivePanel
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.widgets.battery_badge_strip import BatteryBadgeStrip


@pytest.fixture(autouse=True)
def reset_i18n():
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)
    yield
    mgr.set_language("ru", emit_signal=False)


def test_deck_button_battery_status_sources(qapp):
    mouse = PeripheralBatteryInfo(
        device_id="pnp:m1",
        name="Superlight",
        category="mouse",
        battery_percent=82,
        is_connected=True,
        source="pnp",
        last_seen_ts=time.time(),
    ).model_dump()
    headset = PeripheralBatteryInfo(
        device_id="gatt:h1",
        name="Arctis",
        category="headset",
        battery_percent=14,
        is_charging=True,
        is_connected=True,
        source="gatt",
        last_seen_ts=time.time(),
    ).model_dump()
    offline_pad = PeripheralBatteryInfo(
        device_id="xinput:0",
        name="Xbox Pad",
        category="gamepad",
        battery_percent=50,
        is_connected=False,
        source="xinput",
        last_seen_ts=time.time(),
    ).model_dump()

    base_action = DeckActionConfig(action_type="system", params={"command": "peripherals_refresh"})
    btn_lowest = DeckButtonWidget(
        DeckButtonConfig(id="b1", slot_index=0, title="Lowest", action=base_action, status_source="battery:lowest")
    )
    btn_lowest.apply_peripherals_snapshot([mouse, headset, offline_pad])
    assert "14%" in btn_lowest.lbl_status.text()
    assert "⚡" in btn_lowest.lbl_status.text()

    btn_cat = DeckButtonWidget(
        DeckButtonConfig(id="b2", slot_index=1, title="Mouse", action=base_action, status_source="battery:category:mouse")
    )
    btn_cat.apply_peripherals_snapshot([mouse, headset])
    assert btn_cat.lbl_status.text() == "82%"

    btn_offline = DeckButtonWidget(
        DeckButtonConfig(id="b3", slot_index=2, title="Pad", action=base_action, status_source="battery:xinput:0")
    )
    btn_offline.apply_peripherals_snapshot([offline_pad])
    assert btn_offline.lbl_status.text() == "--%"

    btn_lowest.deleteLater()
    btn_cat.deleteLater()
    btn_offline.deleteLater()


def test_peripherals_refresh_preset_and_executor(qapp):
    preset = ActionPresetsRegistry.get_preset_by_id("peripherals_refresh")
    assert preset is not None
    assert preset.status_source == "battery:lowest"

    refreshes: list[bool] = []
    def _on_refresh():
        refreshes.append(True)

    bus.peripherals_refresh_requested.connect(_on_refresh)
    executor = SystemExecutor()
    try:
        action = DeckActionConfig(action_type="system", params={"command": "peripherals_refresh"})
        assert action.params["command"] == "peripherals_refresh"
        ok, _msg = executor.execute(SystemActionParams(**action.params))
        assert ok is True
        assert len(refreshes) == 1
    finally:
        bus.peripherals_refresh_requested.disconnect(_on_refresh)


def test_interactive_panel_embeds_battery_badge_strip(qapp):
    strip = BatteryBadgeStrip()
    panel = DeckInteractivePanel(battery_strip=strip)
    try:
        assert isinstance(strip, TouchModuleView)
        assert strip.focusPolicy() == Qt.NoFocus
        assert strip.isHidden()

        active = PeripheralBatteryInfo(
            device_id="pnp:m1",
            name="Mouse",
            category="mouse",
            battery_percent=75,
            is_connected=True,
            source="pnp",
        ).model_dump()
        sleeping = PeripheralBatteryInfo(
            device_id="gatt:h1",
            name="Headset",
            category="headset",
            battery_percent=30,
            is_connected=False,
            source="gatt",
        ).model_dump()

        bus.peripherals_updated.emit([active, sleeping])
        assert not strip.isHidden()
        assert strip._layout.count() == 2  # 1 badge + stretch
    finally:
        panel.cleanup()
        panel.deleteLater()


def test_touchbar_editor_supports_peripherals_section_and_toggle(qapp):
    sec = TouchbarSectionWidget("peripherals", "deck.editor.canvas.touchbar.peripherals_title")
    form = TouchbarTelemetryForm()
    try:
        assert sec.focusPolicy() == Qt.NoFocus
        assert sec.findChild(object, "lblTouchbarPeripheralsMouse") is not None

        toggled: list[tuple[str, str, object]] = []
        form.section_property_changed.connect(lambda s, p, v: toggled.append((s, p, v)))
        form.chk_peripherals.setChecked(False)
        assert ("telemetry", "show_peripherals", False) in toggled
    finally:
        sec.deleteLater()
        form.deleteLater()
