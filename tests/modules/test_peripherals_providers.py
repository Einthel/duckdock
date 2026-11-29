"""Unit-тесты провайдеров сбора заряда беспроводной периферии."""
import ctypes
from unittest.mock import MagicMock

from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.providers import (
    GattBatteryProvider,
    HidVendorBatteryProvider,
    PnPBatteryProvider,
    XInputBatteryProvider,
    infer_device_category,
)
from modules.peripherals.providers.hid_provider import parse_compx_f7_report
from modules.peripherals.providers.pnp_provider import (
    DEVPROP_TYPE_BYTE,
    DEVPROP_TYPE_STRING,
    DEVPKEY_DEVICE_BATTERY_LEVEL,
    DEVPKEY_DEVICE_FRIENDLY_NAME,
    INVALID_HANDLE_VALUE,
)
from modules.peripherals.providers.xinput_provider import (
    BATTERY_TYPE_ALKALINE,
    BATTERY_TYPE_DISCONNECTED,
    BATTERY_TYPE_WIRED,
    ERROR_SUCCESS,
)


def test_infer_device_category():
    assert infer_device_category("Logitech G Pro X Superlight Mouse") == "mouse"
    assert infer_device_category("Keychron K2 Keyboard") == "keyboard"
    assert infer_device_category("HyperX Cloud II Wireless Headset") == "headset"
    assert infer_device_category("Xbox Wireless Controller") == "gamepad"
    assert infer_device_category("Unknown USB Dongle") == "other"


def test_pnp_provider_reads_battery_and_destroys_handle():
    mock_lib = MagicMock()
    mock_lib.SetupDiGetClassDevsW.return_value = 12345

    def enum_side_effect(hdev, idx, dev_info_ptr):
        return idx < 2

    def get_prop_side_effect(hdev, dev_info_ptr, key_ptr, prop_type_ptr, buf_ptr, buf_size, req_size_ptr, flags):
        key = ctypes.cast(key_ptr, ctypes.POINTER(type(DEVPKEY_DEVICE_BATTERY_LEVEL))).contents
        # Определяем по pid (2 = BatteryLevel или DeviceDesc, 14 = FriendlyName)
        if key.pid == DEVPKEY_DEVICE_BATTERY_LEVEL.pid and key.fmtid.Data1 == DEVPKEY_DEVICE_BATTERY_LEVEL.fmtid.Data1:
            ctypes.cast(prop_type_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = DEVPROP_TYPE_BYTE
            ctypes.cast(buf_ptr, ctypes.POINTER(ctypes.c_ubyte)).contents.value = 78
            return True
        if key.pid == DEVPKEY_DEVICE_FRIENDLY_NAME.pid:
            ctypes.cast(prop_type_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = DEVPROP_TYPE_STRING
            text = "Logitech Superlight Mouse"
            arr = (ctypes.c_wchar * len(text))(*text)
            ctypes.memmove(buf_ptr, arr, ctypes.sizeof(arr))
            return True
        return False

    def get_id_side_effect(hdev, dev_info_ptr, buf, buf_len, req_size_ptr):
        val = "BTHLE\\DEV_AA_BB_CC"
        for i, ch in enumerate(val):
            buf[i] = ch
        buf[len(val)] = "\0"
        return True

    mock_lib.SetupDiEnumDeviceInfo.side_effect = enum_side_effect
    mock_lib.SetupDiGetDevicePropertyW.side_effect = get_prop_side_effect
    mock_lib.SetupDiGetDeviceInstanceIdW.side_effect = get_id_side_effect

    provider = PnPBatteryProvider(setupapi=mock_lib)
    assert provider.is_supported() is True

    devices = provider.poll()
    assert len(devices) == 1  # Второй дубликат с тем же instance_id отфильтрован
    assert devices[0].device_id == "pnp:BTHLE\\DEV_AA_BB_CC"
    assert devices[0].name == "Logitech Superlight Mouse"
    assert devices[0].category == "mouse"
    assert devices[0].battery_percent == 78
    assert devices[0].source == "pnp"
    mock_lib.SetupDiDestroyDeviceInfoList.assert_called_once_with(12345)


def test_pnp_provider_destroys_handle_on_exception():
    mock_lib = MagicMock()
    mock_lib.SetupDiGetClassDevsW.return_value = 999
    mock_lib.SetupDiEnumDeviceInfo.side_effect = RuntimeError("WinAPI boom")

    provider = PnPBatteryProvider(setupapi=mock_lib)
    devices = provider.poll()
    assert devices == []
    mock_lib.SetupDiDestroyDeviceInfoList.assert_called_once_with(999)


def test_pnp_provider_invalid_handle_returns_empty():
    mock_lib = MagicMock()
    mock_lib.SetupDiGetClassDevsW.return_value = INVALID_HANDLE_VALUE

    provider = PnPBatteryProvider(setupapi=mock_lib)
    assert provider.poll() == []
    mock_lib.SetupDiDestroyDeviceInfoList.assert_not_called()


def test_xinput_provider_reads_wired_and_wireless_slots():
    mock_xinput = MagicMock()

    def get_battery(user_idx, dev_type, info_ptr):
        info = ctypes.cast(info_ptr, ctypes.POINTER(ctypes.c_ubyte * 2)).contents
        if user_idx == 0:
            info[0] = BATTERY_TYPE_ALKALINE
            info[1] = 2  # MEDIUM -> 60%
            return ERROR_SUCCESS
        if user_idx == 1:
            info[0] = BATTERY_TYPE_WIRED
            info[1] = 0
            return ERROR_SUCCESS
        info[0] = BATTERY_TYPE_DISCONNECTED
        info[1] = 0
        return ERROR_SUCCESS

    mock_xinput.XInputGetBatteryInformation.side_effect = get_battery
    provider = XInputBatteryProvider(xinput_lib=mock_xinput)
    assert provider.is_supported() is True

    devices = provider.poll()
    assert len(devices) == 2
    assert devices[0].device_id == "xinput:0"
    assert devices[0].battery_percent == 60
    assert devices[0].is_charging is False
    assert devices[0].category == "gamepad"

    assert devices[1].device_id == "xinput:1"
    assert devices[1].battery_percent == 100
    assert devices[1].is_charging is True


def test_gatt_provider_graceful_degradation():
    def failing_reader():
        raise OSError("No BLE adapter")

    provider = GattBatteryProvider(reader_fn=failing_reader)
    assert provider.is_supported() is True
    assert provider.poll() == []

    sample = PeripheralBatteryInfo(
        device_id="gatt:11:22:33",
        name="Sony WH-1000XM5",
        category="headset",
        battery_percent=85,
        source="gatt",
    )
    ok_provider = GattBatteryProvider(reader_fn=lambda: [sample])
    assert ok_provider.poll() == [sample]


def test_hid_vendor_provider_compx_f7_parsing():
    # 0x56 = 86%, status 1 (не заряжается)
    raw = bytes([0x00, 0x00, 0x00, 0x56, 0x01] + [0x00] * 60)
    assert parse_compx_f7_report(raw) == (86, False)

    # status 2 = заряжается
    raw_chg = bytes([0x00, 0x00, 0x00, 0x40, 0x02] + [0x00] * 60)
    assert parse_compx_f7_report(raw_chg) == (64, True)

    # 0 или > 100 -> None (устройство не в сети)
    assert parse_compx_f7_report(bytes([0x00, 0x00, 0x00, 0x00, 0x00] + [0x00] * 60)) is None
    assert parse_compx_f7_report(bytes([0x00, 0x00, 0x00, 0xFF, 0x00] + [0x00] * 60)) is None

    sample = PeripheralBatteryInfo(
        device_id="hid:vid_3151&pid_5007&mi_02",
        name="Ajazz AJ159 Apex",
        category="mouse",
        battery_percent=86,
        source="hid",
    )
    provider = HidVendorBatteryProvider(reader_fn=lambda: [sample])
    assert provider.is_supported() is True
    assert provider.poll() == [sample]
