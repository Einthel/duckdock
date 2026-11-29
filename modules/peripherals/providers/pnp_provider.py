"""Провайдер чтения заряда батареи через Windows SetupAPI PnP (DEVPKEY_Device_BatteryLevel)."""
import ctypes
import ctypes.wintypes as wintypes
import logging
import sys
import time
from typing import List, Optional

from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.providers.base import BatteryProvider, infer_device_category

logger = logging.getLogger(__name__)

DIGCF_PRESENT = 0x00000002
DIGCF_ALLCLASSES = 0x00000004
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
DEVPROP_TYPE_BYTE = 0x00000003
DEVPROP_TYPE_STRING = 0x00000012


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class DEVPROPKEY(ctypes.Structure):
    _fields_ = [
        ("fmtid", GUID),
        ("pid", ctypes.c_uint32),
    ]


class SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("ClassGuid", GUID),
        ("DevInst", ctypes.c_uint32),
        ("Reserved", ctypes.c_void_p),
    ]


# DEVPKEY_Device_BatteryLevel: {104EA319-6EE2-4701-BD47-8DDBF425BBE5}, pid=2
DEVPKEY_DEVICE_BATTERY_LEVEL = DEVPROPKEY(
    GUID(0x104EA319, 0x6EE2, 0x4701, (ctypes.c_ubyte * 8)(0xBD, 0x47, 0x8D, 0xDB, 0xF4, 0x25, 0xBB, 0xE5)),
    2,
)
# DEVPKEY_Device_FriendlyName: {A45C254E-DF1C-4EFD-8020-67D146A850E0}, pid=14
DEVPKEY_DEVICE_FRIENDLY_NAME = DEVPROPKEY(
    GUID(0xA45C254E, 0xDF1C, 0x4EFD, (ctypes.c_ubyte * 8)(0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0)),
    14,
)
# DEVPKEY_Device_DeviceDesc: {A45C254E-DF1C-4EFD-8020-67D146A850E0}, pid=2
DEVPKEY_DEVICE_DESC = DEVPROPKEY(
    GUID(0xA45C254E, 0xDF1C, 0x4EFD, (ctypes.c_ubyte * 8)(0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0)),
    2,
)


class PnPBatteryProvider(BatteryProvider):
    """Чтение уровня заряда Bluetooth/HID устройств через SetupAPI PnP свойства."""

    name = "pnp"

    def __init__(self, setupapi=None) -> None:
        self._setupapi = setupapi

    def _get_setupapi(self):
        if self._setupapi is not None:
            return self._setupapi
        if sys.platform != "win32":
            return None
        try:
            lib = ctypes.WinDLL("setupapi", use_last_error=True)
            lib.SetupDiGetClassDevsW.argtypes = [
                ctypes.POINTER(GUID),
                wintypes.LPCWSTR,
                wintypes.HWND,
                wintypes.DWORD,
            ]
            lib.SetupDiGetClassDevsW.restype = ctypes.c_void_p

            lib.SetupDiEnumDeviceInfo.argtypes = [
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(SP_DEVINFO_DATA),
            ]
            lib.SetupDiEnumDeviceInfo.restype = wintypes.BOOL

            lib.SetupDiGetDevicePropertyW.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(SP_DEVINFO_DATA),
                ctypes.POINTER(DEVPROPKEY),
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                wintypes.DWORD,
            ]
            lib.SetupDiGetDevicePropertyW.restype = wintypes.BOOL

            lib.SetupDiGetDeviceInstanceIdW.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(SP_DEVINFO_DATA),
                wintypes.LPWSTR,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
            ]
            lib.SetupDiGetDeviceInstanceIdW.restype = wintypes.BOOL

            lib.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
            lib.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
            self._setupapi = lib
            return lib
        except Exception as exc:
            logger.debug("PnPBatteryProvider: setupapi unavailable: %s", exc)
            return None

    def is_supported(self) -> bool:
        return self._get_setupapi() is not None

    @staticmethod
    def _read_byte_property(lib, hdev: int, dev_info: SP_DEVINFO_DATA, key: DEVPROPKEY) -> Optional[int]:
        prop_type = ctypes.c_uint32(0)
        buf = ctypes.c_ubyte(0)
        req_size = wintypes.DWORD(0)
        ok = lib.SetupDiGetDevicePropertyW(
            hdev,
            ctypes.byref(dev_info),
            ctypes.byref(key),
            ctypes.byref(prop_type),
            ctypes.byref(buf),
            ctypes.sizeof(buf),
            ctypes.byref(req_size),
            0,
        )
        if not ok or prop_type.value != DEVPROP_TYPE_BYTE:
            return None
        val = int(buf.value)
        return val if 0 <= val <= 100 else None

    @staticmethod
    def _read_string_property(lib, hdev: int, dev_info: SP_DEVINFO_DATA, key: DEVPROPKEY) -> Optional[str]:
        prop_type = ctypes.c_uint32(0)
        buf = ctypes.create_unicode_buffer(256)
        req_size = wintypes.DWORD(0)
        ok = lib.SetupDiGetDevicePropertyW(
            hdev,
            ctypes.byref(dev_info),
            ctypes.byref(key),
            ctypes.byref(prop_type),
            ctypes.byref(buf),
            ctypes.sizeof(buf),
            ctypes.byref(req_size),
            0,
        )
        if not ok or prop_type.value != DEVPROP_TYPE_STRING:
            return None
        text = buf.value.strip()
        return text or None

    @staticmethod
    def _read_instance_id(lib, hdev: int, dev_info: SP_DEVINFO_DATA) -> Optional[str]:
        buf = ctypes.create_unicode_buffer(512)
        req_size = wintypes.DWORD(0)
        ok = lib.SetupDiGetDeviceInstanceIdW(
            hdev,
            ctypes.byref(dev_info),
            buf,
            len(buf),
            ctypes.byref(req_size),
        )
        if not ok:
            return None
        text = buf.value.strip()
        return text or None

    def poll(self) -> List[PeripheralBatteryInfo]:
        lib = self._get_setupapi()
        if lib is None:
            return []

        hdev = lib.SetupDiGetClassDevsW(None, None, None, DIGCF_PRESENT | DIGCF_ALLCLASSES)
        if not hdev or hdev == INVALID_HANDLE_VALUE:
            return []

        now = time.time()
        results: List[PeripheralBatteryInfo] = []
        seen_ids: set[str] = set()
        try:
            idx = 0
            while True:
                dev_info = SP_DEVINFO_DATA()
                dev_info.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
                if not lib.SetupDiEnumDeviceInfo(hdev, idx, ctypes.byref(dev_info)):
                    break
                idx += 1

                battery = self._read_byte_property(lib, hdev, dev_info, DEVPKEY_DEVICE_BATTERY_LEVEL)
                if battery is None:
                    continue

                instance_id = self._read_instance_id(lib, hdev, dev_info) or f"pnp:{idx}"
                if instance_id in seen_ids:
                    continue
                seen_ids.add(instance_id)

                name = (
                    self._read_string_property(lib, hdev, dev_info, DEVPKEY_DEVICE_FRIENDLY_NAME)
                    or self._read_string_property(lib, hdev, dev_info, DEVPKEY_DEVICE_DESC)
                    or instance_id
                )
                results.append(
                    PeripheralBatteryInfo(
                        device_id=f"pnp:{instance_id}",
                        name=name,
                        category=infer_device_category(name),
                        battery_percent=battery,
                        is_charging=False,
                        is_connected=True,
                        source="pnp",
                        last_seen_ts=now,
                    )
                )
        except Exception as exc:
            logger.debug("PnPBatteryProvider: poll error: %s", exc)
        finally:
            lib.SetupDiDestroyDeviceInfoList(hdev)

        return results
