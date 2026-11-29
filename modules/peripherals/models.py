"""Модели данных и конфигурации модуля беспроводной периферии (modules/peripherals)."""
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

DeviceCategory = Literal["mouse", "keyboard", "headset", "gamepad", "other"]
BatterySource = Literal["pnp", "gatt", "xinput", "hid"]


class PeripheralBatteryInfo(BaseModel):
    """Снимок состояния заряда отдельного беспроводного устройства."""

    device_id: str = Field(..., min_length=1, description="Уникальный идентификатор устройства")
    name: str = Field(..., min_length=1, description="Оригинальное имя устройства из ОС")
    alias: Optional[str] = Field(default=None, description="Пользовательский алиас")
    category: DeviceCategory = Field(default="other", description="Категория устройства")
    battery_percent: Optional[int] = Field(default=None, ge=0, le=100, description="Заряд в процентах (0..100)")
    is_charging: bool = Field(default=False, description="Идет ли зарядка")
    is_connected: bool = Field(default=True, description="Активно ли подключение (False для спящих)")
    source: BatterySource = Field(default="pnp", description="Источник данных")
    last_seen_ts: float = Field(default=0.0, ge=0.0, description="Unix timestamp последнего отклика")

    @property
    def display_name(self) -> str:
        """Возвращает алиас, если задан, иначе оригинальное имя."""
        return self.alias.strip() if self.alias and self.alias.strip() else self.name


class PeripheralsSnapshot(BaseModel):
    """Агрегированный снимок всех отслеживаемых устройств периферии."""

    devices: List[PeripheralBatteryInfo] = Field(default_factory=list)
    updated_at: float = Field(default=0.0, ge=0.0)


class PeripheralsConfig(BaseModel):
    """Конфигурация модуля мониторинга беспроводной периферии."""

    enabled: bool = Field(default=True, description="Включен ли мониторинг периферии")
    poll_interval_sec: int = Field(default=45, ge=15, le=300, description="Интервал опроса в секундах")
    low_battery_threshold: int = Field(default=15, ge=5, le=50, description="Порог уведомления о низком заряде (%)")
    alert_sound_enabled: bool = Field(default=True, description="Звуковой сигнал при низком заряде")
    aliases: Dict[str, str] = Field(default_factory=dict, description="Алиасы устройств: device_id -> имя")
    categories: Dict[str, DeviceCategory] = Field(default_factory=dict, description="Переопределенные категории")
    hidden_devices: List[str] = Field(default_factory=list, description="Список скрытых device_id")
