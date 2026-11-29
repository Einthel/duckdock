"""Базовый интерфейс провайдеров сбора заряда батареи периферии."""
from abc import ABC, abstractmethod
from typing import List

from modules.peripherals.models import DeviceCategory, PeripheralBatteryInfo


def infer_device_category(name: str) -> DeviceCategory:
    """Определяет категорию устройства по его системному имени."""
    lower = (name or "").lower()
    if any(k in lower for k in ("mouse", "mice", "superlight", "deathadder", "viper", "basilisk", "mx master")):
        return "mouse"
    if any(k in lower for k in ("keyboard", "keychron", "blackwidow", "huntsman", "k380", "mx keys")):
        return "keyboard"
    if any(k in lower for k in ("headset", "headphone", "airpods", "buds", "earphone", "cloud", "arctis", "wh-1000", "barracuda")):
        return "headset"
    if any(k in lower for k in ("gamepad", "controller", "xbox", "dualsense", "dualshock", "8bitdo")):
        return "gamepad"
    return "other"


class BatteryProvider(ABC):
    """Абстрактный провайдер опроса батарей беспроводных устройств."""

    name: str = "base"

    @abstractmethod
    def is_supported(self) -> bool:
        """Возвращает True, если провайдер поддерживается в текущей ОС/среде."""

    @abstractmethod
    def poll(self) -> List[PeripheralBatteryInfo]:
        """Выполняет опрос и возвращает список обнаруженных устройств с зарядом."""
