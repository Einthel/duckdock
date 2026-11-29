"""Провайдеры сбора данных о заряде беспроводной периферии."""
from modules.peripherals.providers.base import BatteryProvider, infer_device_category
from modules.peripherals.providers.gatt_provider import GattBatteryProvider
from modules.peripherals.providers.hid_provider import HidVendorBatteryProvider
from modules.peripherals.providers.pnp_provider import PnPBatteryProvider
from modules.peripherals.providers.xinput_provider import XInputBatteryProvider

__all__ = [
    "BatteryProvider",
    "GattBatteryProvider",
    "HidVendorBatteryProvider",
    "PnPBatteryProvider",
    "XInputBatteryProvider",
    "infer_device_category",
]
