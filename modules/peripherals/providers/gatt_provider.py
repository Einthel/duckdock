"""Провайдер опроса Bluetooth LE GATT Battery Service (UUID 0x180F / 0x2A19)."""
import asyncio
import logging
import sys
import time
from typing import Callable, List, Optional

from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.providers.base import BatteryProvider, infer_device_category

logger = logging.getLogger(__name__)

BATTERY_SERVICE_UUID = "0000180f-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL_CHAR_UUID = "00002a19-0000-1000-8000-00805f9b34fb"


class GattBatteryProvider(BatteryProvider):
    """
    Провайдер чтения заряда через Bluetooth LE GATT Battery Service.
    При отсутствии BLE-библиотеки (bleak) или Bluetooth-адаптера безопасно возвращает [].
    """

    name = "gatt"

    def __init__(self, reader_fn: Optional[Callable[[], List[PeripheralBatteryInfo]]] = None) -> None:
        self._reader_fn = reader_fn

    def is_supported(self) -> bool:
        if self._reader_fn is not None:
            return True
        if sys.platform != "win32":
            return False
        try:
            import bleak  # noqa: F401
            return True
        except ImportError:
            return False

    def poll(self) -> List[PeripheralBatteryInfo]:
        if self._reader_fn is not None:
            try:
                return self._reader_fn()
            except Exception as exc:
                logger.debug("GattBatteryProvider: custom reader error: %s", exc)
                return []

        if not self.is_supported():
            return []

        try:
            return asyncio.run(self._poll_bleak())
        except Exception as exc:
            logger.debug("GattBatteryProvider: BLE poll skipped: %s", exc)
            return []

    async def _poll_bleak(self) -> List[PeripheralBatteryInfo]:
        from bleak import BleakClient, BleakScanner

        now = time.time()
        results: List[PeripheralBatteryInfo] = []
        devices = await BleakScanner.discover(timeout=2.0)
        for dev in devices:
            uuids = [u.lower() for u in (getattr(dev, "metadata", {}) or {}).get("uuids", [])]
            if BATTERY_SERVICE_UUID not in uuids:
                continue
            try:
                async with BleakClient(dev.address, timeout=2.5) as client:
                    raw = await client.read_gatt_char(BATTERY_LEVEL_CHAR_UUID)
                    if not raw:
                        continue
                    level = max(0, min(100, int(raw[0])))
                    name = dev.name or dev.address
                    results.append(
                        PeripheralBatteryInfo(
                            device_id=f"gatt:{dev.address}",
                            name=name,
                            category=infer_device_category(name),
                            battery_percent=level,
                            is_charging=False,
                            is_connected=True,
                            source="gatt",
                            last_seen_ts=now,
                        )
                    )
            except Exception:
                continue
        return results
