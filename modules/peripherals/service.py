"""Сервис опроса заряда беспроводной периферии (PeripheralsService)."""
import logging
import threading
import time
from typing import Dict, List, Optional, Sequence

from PySide6.QtCore import QObject, QThread, Signal

from core.event_bus import bus
from core.i18n import t
from modules.peripherals.models import PeripheralBatteryInfo, PeripheralsConfig
from modules.peripherals.providers import (
    BatteryProvider,
    GattBatteryProvider,
    HidVendorBatteryProvider,
    PnPBatteryProvider,
    XInputBatteryProvider,
)

logger = logging.getLogger(__name__)


class _PeripheralsPollThread(QThread):
    """Фоновый поток периодического опроса провайдеров без блокировки GUI."""

    polled = Signal(list)

    def __init__(self, providers: Sequence[BatteryProvider], interval_sec: int = 45, parent=None) -> None:
        super().__init__(parent)
        self._providers = list(providers)
        self._interval_sec = max(15, int(interval_sec))
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()

    def set_interval(self, interval_sec: int) -> None:
        self._interval_sec = max(15, min(300, int(interval_sec)))
        self._wake_event.set()

    def request_refresh(self) -> None:
        self._wake_event.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            collected: List[PeripheralBatteryInfo] = []
            for provider in self._providers:
                if self._stop_event.is_set():
                    break
                try:
                    if provider.is_supported():
                        collected.extend(provider.poll())
                except Exception as exc:
                    logger.debug("PeripheralsPollThread: provider %s failed: %s", provider.name, exc)

            if not self._stop_event.is_set():
                self.polled.emit(collected)

            self._wake_event.wait(timeout=self._interval_sec)
            self._wake_event.clear()


class PeripheralsService(QObject):
    """
    Координатор мониторинга беспроводной периферии:
    - Неблокирующий фоновый опрос PnP / XInput / GATT;
    - Кэширование спящих/отключенных устройств (is_connected=False);
    - Применение алиасов, категорий и скрытия из PeripheralsConfig;
    - Однократное оповещение при падении заряда <= порога.
    """

    def __init__(
        self,
        config: Optional[PeripheralsConfig] = None,
        providers: Optional[Sequence[BatteryProvider]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._config = config if config is not None else PeripheralsConfig()
        self._providers: List[BatteryProvider] = (
            list(providers)
            if providers is not None
            else [
                PnPBatteryProvider(),
                XInputBatteryProvider(),
                GattBatteryProvider(),
                HidVendorBatteryProvider(),
            ]
        )
        self._known_devices: Dict[str, PeripheralBatteryInfo] = {}
        self._alerted_devices: set[str] = set()
        self._thread: Optional[_PeripheralsPollThread] = None
        self._connected_bus = False

        bus.peripherals_refresh_requested.connect(self.refresh_now)
        bus.peripherals_snapshot_requested.connect(self.emit_cached_snapshot)
        bus.peripherals_config_updated.connect(self._on_config_updated)
        self._connected_bus = True

    @property
    def config(self) -> PeripheralsConfig:
        return self._config

    def start(self) -> None:
        """Запускает фоновый поток опроса, если модуль включен."""
        if not self._config.enabled:
            return
        if self._thread is not None and self._thread.isRunning():
            return
        self._thread = _PeripheralsPollThread(
            self._providers,
            interval_sec=self._config.poll_interval_sec,
            parent=self,
        )
        self._thread.polled.connect(self._process_polled_devices)
        self._thread.start()

    def stop(self) -> None:
        """Останавливает фоновый поток опроса."""
        if self._thread is not None:
            self._thread.stop()
            if self._thread.wait(2000):
                self._thread = None
            else:
                logger.warning("PeripheralsService: poll thread did not stop within 2000ms")

    def cleanup(self) -> None:
        """Освобождает ресурсы и отписывается от EventBus."""
        self.stop()
        if self._connected_bus:
            try:
                bus.peripherals_refresh_requested.disconnect(self.refresh_now)
                bus.peripherals_snapshot_requested.disconnect(self.emit_cached_snapshot)
                bus.peripherals_config_updated.disconnect(self._on_config_updated)
            except Exception:
                pass
            self._connected_bus = False

    def get_cached_devices(self, include_hidden: bool = False) -> List[PeripheralBatteryInfo]:
        """Возвращает текущий кэш известных устройств без запуска нового опроса."""
        if not include_hidden:
            return self._build_visible_list()
        result: List[PeripheralBatteryInfo] = []
        for dev_id, dev in self._known_devices.items():
            alias = self._config.aliases.get(dev_id, dev.alias)
            category = self._config.categories.get(dev_id, dev.category)
            result.append(dev.model_copy(update={"alias": alias, "category": category}))
        result.sort(key=lambda d: (not d.is_connected, d.display_name.lower()))
        return result

    def emit_cached_snapshot(self) -> None:
        """Мгновенно публикует текущий кэш устройств в EventBus."""
        self._emit_snapshot(self.get_cached_devices(include_hidden=False))

    def refresh_now(self) -> None:
        """Запрашивает внеочередной опрос в фоновом потоке (без блокировки GUI)."""
        if not self._config.enabled:
            return
        if self._thread is not None and self._thread.isRunning():
            self._thread.request_refresh()
        else:
            self.start()

    def _on_config_updated(self, raw_config: dict) -> None:
        try:
            self._config = PeripheralsConfig.model_validate(raw_config)
        except Exception as exc:
            logger.warning("PeripheralsService: invalid config update: %s", exc)
            return

        if not self._config.enabled:
            self.stop()
            self._emit_snapshot([])
            return

        if self._thread is not None and self._thread.isRunning():
            self._thread.set_interval(self._config.poll_interval_sec)
        else:
            self.start()

        # Повторно применяем алиасы/скрытие к текущему кэшу
        self._emit_snapshot(self._build_visible_list())

    def poll_once(self) -> List[PeripheralBatteryInfo]:
        """Синхронный однократный опрос всех провайдеров (удобно для тестов и ручного вызова)."""
        if not self._config.enabled:
            return []
        collected: List[PeripheralBatteryInfo] = []
        for provider in self._providers:
            try:
                if provider.is_supported():
                    collected.extend(provider.poll())
            except Exception as exc:
                logger.debug("PeripheralsService: provider %s failed: %s", provider.name, exc)
        return self._process_polled_devices(collected)

    def _process_polled_devices(self, polled: List[PeripheralBatteryInfo]) -> List[PeripheralBatteryInfo]:
        now = time.time()
        seen_ids: set[str] = set()

        for item in polled:
            seen_ids.add(item.device_id)
            ts = item.last_seen_ts if item.last_seen_ts > 0 else now
            self._known_devices[item.device_id] = item.model_copy(
                update={"is_connected": True, "last_seen_ts": ts}
            )

        # Отмечаем ранее виденные, но отсутствующие сейчас устройства как спящие/отключенные
        for dev_id, cached in list(self._known_devices.items()):
            if dev_id not in seen_ids:
                self._known_devices[dev_id] = cached.model_copy(update={"is_connected": False})

        visible = self._build_visible_list()
        self._check_low_battery_alerts(visible)
        self._emit_snapshot(visible)
        return visible

    def _build_visible_list(self) -> List[PeripheralBatteryInfo]:
        hidden = set(self._config.hidden_devices)
        result: List[PeripheralBatteryInfo] = []
        for dev_id, dev in self._known_devices.items():
            if dev_id in hidden:
                continue
            alias = self._config.aliases.get(dev_id, dev.alias)
            category = self._config.categories.get(dev_id, dev.category)
            result.append(dev.model_copy(update={"alias": alias, "category": category}))
        result.sort(key=lambda d: (not d.is_connected, d.display_name.lower()))
        return result

    def _check_low_battery_alerts(self, devices: List[PeripheralBatteryInfo]) -> None:
        threshold = self._config.low_battery_threshold
        for dev in devices:
            if not dev.is_connected or dev.battery_percent is None:
                continue
            if dev.is_charging or dev.battery_percent > threshold:
                self._alerted_devices.discard(dev.device_id)
                continue
            if dev.device_id not in self._alerted_devices:
                self._alerted_devices.add(dev.device_id)
                msg = t(
                    "peripherals.alert.low_battery",
                    name=dev.display_name,
                    percent=dev.battery_percent,
                )
                bus.deck_notification.emit(msg)
                if self._config.alert_sound_enabled:
                    bus.peripherals_alert_sound_requested.emit()

    @staticmethod
    def _emit_snapshot(devices: List[PeripheralBatteryInfo]) -> None:
        bus.peripherals_updated.emit([d.model_dump() for d in devices])
