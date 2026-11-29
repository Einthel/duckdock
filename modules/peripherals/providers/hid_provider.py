"""Провайдер опроса заряда 2.4 ГГц беспроводной периферии через нативный Windows HID API."""
import ctypes
import ctypes.wintypes as wintypes
import logging
import sys
import time
from typing import Callable, List, Optional, Tuple

from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.providers.base import BatteryProvider

logger = logging.getLogger(__name__)

DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ_WRITE = 0x00000003
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("InterfaceClassGuid", _GUID),
        ("Flags", ctypes.c_uint32),
        ("Reserved", ctypes.c_void_p),
    ]


# Таблица поддерживаемых 2.4 ГГц HID-устройств: (vid_pid_substr, name, category, protocol)
KNOWN_HID_DEVICES: Tuple[Tuple[str, str, str, str], ...] = (
    ("vid_3151&pid_5007&mi_02", "Ajazz AJ159 Apex", "mouse", "compx_f7"),
)


def parse_compx_f7_report(raw: bytes | bytearray | list[int]) -> Optional[Tuple[int, bool]]:
    """
    Разбирает 65-байтный Feature Report протокола Compx/Ajazz (0xF7).
    Возвращает (battery_percent, is_charging) или None, если устройство не в сети.
    """
    if not raw or len(raw) < 5:
        return None
    pct = int(raw[3])
    if pct <= 0 or pct > 100:
        return None
    # Байты статуса: 0x01 = онлайн (разряд), 0x02 / >= 0x02 иногда используется для зарядки;
    # если raw[4] == 2 (или бит зарядки), помечаем как зарядку.
    is_charging = int(raw[4]) == 2
    return pct, is_charging


class HidVendorBatteryProvider(BatteryProvider):
    """Опрос уровня заряда 2.4 ГГц USB-донглов через WinAPI hid.dll."""

    name = "hid"

    def __init__(self, reader_fn: Optional[Callable[[], List[PeripheralBatteryInfo]]] = None) -> None:
        self._reader_fn = reader_fn
        self._libs: Optional[tuple] = None

    def _get_libs(self):
        if self._libs is not None:
            return self._libs
        if sys.platform != "win32":
            return None
        try:
            setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
            hid = ctypes.WinDLL("hid", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
            hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
            hid.HidD_GetFeature.restype = wintypes.BOOL
            hid.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
            hid.HidD_SetFeature.restype = wintypes.BOOL

            setupapi.SetupDiGetClassDevsW.argtypes = [
                ctypes.POINTER(_GUID),
                wintypes.LPCWSTR,
                wintypes.HWND,
                wintypes.DWORD,
            ]
            setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
            setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.POINTER(_GUID),
                wintypes.DWORD,
                ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
            ]
            setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
            setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.c_void_p,
            ]
            setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
            setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
            setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

            kernel32.CreateFileW.argtypes = [
                wintypes.LPCWSTR,
                wintypes.DWORD,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
                wintypes.DWORD,
                wintypes.HANDLE,
            ]
            kernel32.CreateFileW.restype = wintypes.HANDLE
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL

            self._libs = (setupapi, hid, kernel32)
            return self._libs
        except Exception as exc:
            logger.debug("HidVendorBatteryProvider: WinAPI init failed: %s", exc)
            return None

    def is_supported(self) -> bool:
        if self._reader_fn is not None:
            return True
        return self._get_libs() is not None

    def _enumerate_hid_paths(self, setupapi, hid) -> List[str]:
        hid_guid = _GUID()
        hid.HidD_GetHidGuid(ctypes.byref(hid_guid))
        hdev = setupapi.SetupDiGetClassDevsW(
            ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
        )
        if not hdev or hdev == INVALID_HANDLE_VALUE:
            return []

        paths: List[str] = []
        try:
            idx = 0
            detail_cb = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            while True:
                if_data = _SP_DEVICE_INTERFACE_DATA()
                if_data.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)
                if not setupapi.SetupDiEnumDeviceInterfaces(
                    hdev, None, ctypes.byref(hid_guid), idx, ctypes.byref(if_data)
                ):
                    break
                idx += 1
                req = wintypes.DWORD(0)
                setupapi.SetupDiGetDeviceInterfaceDetailW(
                    hdev, ctypes.byref(if_data), None, 0, ctypes.byref(req), None
                )
                if req.value <= 4:
                    continue
                buf = ctypes.create_string_buffer(req.value)
                ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint32)).contents.value = detail_cb
                if setupapi.SetupDiGetDeviceInterfaceDetailW(
                    hdev, ctypes.byref(if_data), buf, req.value, None, None
                ):
                    paths.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
        finally:
            setupapi.SetupDiDestroyDeviceInfoList(hdev)
        return paths

    def _query_compx_f7(self, hid, kernel32, path: str) -> Optional[Tuple[int, bool]]:
        handle = kernel32.CreateFileW(
            path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ_WRITE, None, OPEN_EXISTING, 0, None
        )
        if not handle or handle == INVALID_HANDLE_VALUE:
            return None
        try:
            out_buf = (ctypes.c_ubyte * 65)()
            out_buf[0] = 0x00
            out_buf[1] = 0xF7
            if not hid.HidD_SetFeature(handle, out_buf, 65):
                return None
            time.sleep(0.04)
            in_buf = (ctypes.c_ubyte * 65)()
            in_buf[0] = 0x00
            if not hid.HidD_GetFeature(handle, in_buf, 65):
                return None
            return parse_compx_f7_report(bytes(in_buf))
        finally:
            kernel32.CloseHandle(handle)

    def poll(self) -> List[PeripheralBatteryInfo]:
        if self._reader_fn is not None:
            try:
                return self._reader_fn()
            except Exception as exc:
                logger.debug("HidVendorBatteryProvider: custom reader failed: %s", exc)
                return []

        libs = self._get_libs()
        if libs is None:
            return []
        setupapi, hid, kernel32 = libs

        now = time.time()
        results: List[PeripheralBatteryInfo] = []
        seen: set[str] = set()
        for path in self._enumerate_hid_paths(setupapi, hid):
            low = path.lower()
            for substr, dev_name, category, proto in KNOWN_HID_DEVICES:
                if substr not in low or substr in seen:
                    continue
                seen.add(substr)
                if proto == "compx_f7":
                    parsed = self._query_compx_f7(hid, kernel32, path)
                    if parsed is not None:
                        pct, is_charging = parsed
                        results.append(
                            PeripheralBatteryInfo(
                                device_id=f"hid:{substr}",
                                name=dev_name,
                                category=category,  # type: ignore[arg-type]
                                battery_percent=pct,
                                is_charging=is_charging,
                                is_connected=True,
                                source="hid",
                                last_seen_ts=now,
                            )
                        )
        return results
