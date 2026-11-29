"""Unit-тесты сервиса мониторинга периферии (PeripheralsService)."""
from typing import List

from core.event_bus import bus
from modules.peripherals.models import PeripheralBatteryInfo, PeripheralsConfig
from modules.peripherals.providers.base import BatteryProvider
from modules.peripherals.service import PeripheralsService
from modules.settings.config import AppConfig


class _StubProvider(BatteryProvider):
    name = "stub"

    def __init__(self, batches: List[List[PeripheralBatteryInfo]]) -> None:
        self._batches = list(batches)
        self._idx = 0

    def is_supported(self) -> bool:
        return True

    def poll(self) -> List[PeripheralBatteryInfo]:
        if self._idx < len(self._batches):
            res = self._batches[self._idx]
            self._idx += 1
            return res
        return self._batches[-1] if self._batches else []


def test_app_config_includes_peripherals_defaults():
    cfg = AppConfig.model_validate({})
    assert cfg.peripherals.enabled is True
    assert cfg.peripherals.poll_interval_sec == 45
    assert cfg.peripherals.low_battery_threshold == 15


def test_service_caches_sleeping_device_and_applies_aliases_and_hidden():
    mouse = PeripheralBatteryInfo(
        device_id="pnp:mouse1",
        name="HID Mouse",
        category="other",
        battery_percent=72,
        source="pnp",
    )
    dongle = PeripheralBatteryInfo(
        device_id="pnp:hidden1",
        name="Hidden Dongle",
        category="other",
        battery_percent=50,
        source="pnp",
    )
    provider = _StubProvider([[mouse, dongle], []])
    config = PeripheralsConfig(
        aliases={"pnp:mouse1": "G Pro Superlight"},
        categories={"pnp:mouse1": "mouse"},
        hidden_devices=["pnp:hidden1"],
    )

    emitted: list = []
    def _on_updated(items):
        emitted.append(items)

    bus.peripherals_updated.connect(_on_updated)
    service = PeripheralsService(config=config, providers=[provider])
    try:
        first = service.poll_once()
        assert len(first) == 1
        assert first[0].display_name == "G Pro Superlight"
        assert first[0].category == "mouse"
        assert first[0].is_connected is True
        assert len(emitted) == 1

        # Второй опрос: мышь уснула (пропала из ответа провайдера), но осталась в кэше с is_connected=False
        second = service.poll_once()
        assert len(second) == 1
        assert second[0].is_connected is False
        assert second[0].battery_percent == 72
        assert len(emitted) == 2
    finally:
        service.cleanup()
        bus.peripherals_updated.disconnect(_on_updated)


def test_service_low_battery_alert_deduplication():
    low_headset = PeripheralBatteryInfo(
        device_id="gatt:hs1",
        name="Arctis Nova",
        category="headset",
        battery_percent=12,
        is_charging=False,
        source="gatt",
    )
    charging_headset = low_headset.model_copy(update={"battery_percent": 14, "is_charging": True})
    provider = _StubProvider([[low_headset], [low_headset], [charging_headset], [low_headset]])
    config = PeripheralsConfig(low_battery_threshold=15, alert_sound_enabled=True)

    notifications: list[str] = []
    sound_calls: list[bool] = []
    def _on_notif(msg):
        notifications.append(msg)

    def _on_sound():
        sound_calls.append(True)

    bus.deck_notification.connect(_on_notif)
    bus.peripherals_alert_sound_requested.connect(_on_sound)

    service = PeripheralsService(config=config, providers=[provider])
    try:
        # 1. Падение ниже порога -> 1 уведомление + 1 звук
        service.poll_once()
        assert len(notifications) == 1
        assert len(sound_calls) == 1

        # 2. Повторный опрос с тем же низким зарядом -> без спама
        service.poll_once()
        assert len(notifications) == 1
        assert len(sound_calls) == 1

        # 3. Поставили на зарядку -> сброс флага алерта
        service.poll_once()
        assert len(notifications) == 1

        # 4. Сняли с зарядки при низком заряде -> снова однократный алерт
        service.poll_once()
        assert len(notifications) == 2
        assert len(sound_calls) == 2
    finally:
        service.cleanup()
        bus.deck_notification.disconnect(_on_notif)
        bus.peripherals_alert_sound_requested.disconnect(_on_sound)
