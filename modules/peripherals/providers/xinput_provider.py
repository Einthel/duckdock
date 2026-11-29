"""Провайдер опроса заряда геймпадов через WinAPI XInputGetBatteryInformation."""
import ctypes
import logging
import sys
import time
from typing import List

from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.providers.base import BatteryProvider

logger = logging.getLogger(__name__)

ERROR_SUCCESS = 0
BATTERY_DEVTYPE_GAMEPAD = 0x00

BATTERY_TYPE_DISCONNECTED = 0x00
BATTERY_TYPE_WIRED = 0x01
BATTERY_TYPE_ALKALINE = 0x02
BATTERY_TYPE_NIMH = 0x03

BATTERY_LEVEL_TO_PERCENT = {
    0: 5,   # BATTERY_LEVEL_EMPTY
    1: 25,  # BATTERY_LEVEL_LOW
    2: 60,  # BATTERY_LEVEL_MEDIUM
    3: 95,  # BATTERY_LEVEL_FULL
}


class XINPUT_BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BatteryType", ctypes.c_ubyte),
        ("BatteryLevel", ctypes.c_ubyte),
    ]


class XInputBatteryProvider(BatteryProvider):
    """Опрос уровня заряда беспроводных геймпадов через XInput."""

    name = "xinput"

    def __init__(self, xinput_lib=None) -> None:
        self._xinput = xinput_lib

    def _get_xinput(self):
        if self._xinput is not None:
            return self._xinput
        if sys.platform != "win32":
            return None
        for dll_name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                lib = ctypes.WinDLL(dll_name)
                if hasattr(lib, "XInputGetBatteryInformation"):
                    lib.XInputGetBatteryInformation.argtypes = [
                        ctypes.c_uint32,
                        ctypes.c_ubyte,
                        ctypes.POINTER(XINPUT_BATTERY_INFORMATION),
                    ]
                    lib.XInputGetBatteryInformation.restype = ctypes.c_uint32
                    self._xinput = lib
                    return lib
            except OSError:
                continue
        return None

    def is_supported(self) -> bool:
        return self._get_xinput() is not None

    def poll(self) -> List[PeripheralBatteryInfo]:
        lib = self._get_xinput()
        if lib is None:
            return []

        now = time.time()
        results: List[PeripheralBatteryInfo] = []
        for user_idx in range(4):
            info = XINPUT_BATTERY_INFORMATION()
            try:
                res = lib.XInputGetBatteryInformation(user_idx, BATTERY_DEVTYPE_GAMEPAD, ctypes.byref(info))
            except Exception as exc:
                logger.debug("XInputBatteryProvider: slot %s error: %s", user_idx, exc)
                continue

            if res != ERROR_SUCCESS or info.BatteryType == BATTERY_TYPE_DISCONNECTED:
                continue

            is_wired = info.BatteryType == BATTERY_TYPE_WIRED
            percent = 100 if is_wired else BATTERY_LEVEL_TO_PERCENT.get(int(info.BatteryLevel), 50)
            results.append(
                PeripheralBatteryInfo(
                    device_id=f"xinput:{user_idx}",
                    name=f"Xbox Controller #{user_idx + 1}",
                    category="gamepad",
                    battery_percent=percent,
                    is_charging=is_wired,
                    is_connected=True,
                    source="xinput",
                    last_seen_ts=now,
                )
            )
        return results
