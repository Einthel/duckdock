"""
DTO-структуры данных для редактора DuckDeck (KeyPropertyInspector, Touchbar и Action Library).
Изолированные легковесные контракты состояния без зависимостей от логики ядра.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from core.i18n import t


@dataclass
class ButtonSlotDTO:
    """
    Модель данных слота макро-кнопки сетки (0..9).
    Содержит презентационные поля и сохраняет расширенные свойства Pydantic v2
    (color_accent, status_source, sound_override, toggle_action, action_params, original_config).
    """

    slot_index: int
    title: str = ""
    icon: str = "🖲️"
    category: str = "System: Hotkey"
    action_type: str = "Hotkey"
    hotkey: str = ""
    font_size: int = 11
    font_color: str = "#d4d4d8"
    text_alignment: str = "bottom"
    hide_title: bool = False
    color_accent: str = "#38bdf8"
    action_params: dict[str, Any] = field(default_factory=dict)
    status_source: Optional[str] = None
    sound_override: Optional[str] = None
    toggle_action: Optional[Any] = None
    original_config: Optional[Any] = None

    def model_copy(self, *, deep: bool = True) -> ButtonSlotDTO:
        """Создает копию DTO слота (совместимо с Pydantic model_copy)."""
        import copy
        return copy.deepcopy(self) if deep else copy.copy(self)


@dataclass
class TouchbarMediaDTO:
    """
    Модель данных настроек медиаплеера тачбара (3-й ряд).
    """

    player: str = "Default"
    marquee_enabled: bool = True
    marquee_speed: int = 50


@dataclass
class TouchbarClockDTO:
    """
    Модель данных настроек блока часов и свайп-навигации тачбара.
    """

    is_24h: bool = True
    show_date: bool = True
    swipe_sensitivity: int = 3


@dataclass
class TouchbarTelemetryDTO:
    """
    Модель данных настроек блока системных датчиков тачбара.
    """

    show_cpu: bool = True
    show_gpu: bool = True
    show_peripherals: bool = True
    refresh_interval_s: int = 2


@dataclass
class ActionItemDTO:
    """
    Модель действия библиотеки DuckDeck (System, Navigation, Media, etc.).
    """

    id: str
    title_key: str
    category_key: str
    icon: str
    description_key: str = ""
    keywords: list[str] = field(default_factory=list)
    default_config: dict[str, Any] = field(default_factory=dict)
    is_wip: bool = False
    is_enabled: bool = True
    raw_title: Optional[str] = None
    is_custom: bool = False

    def get_title(self) -> str:
        """Возвращает локализованное или пользовательское название действия."""
        if self.is_custom and self.raw_title is not None:
            return self.raw_title
        return t(self.title_key) if self.title_key else (self.raw_title or "")

    @property
    def category_id(self) -> str:
        """Идентификатор категории (например, 'navigation', 'soundboard', 'system')."""
        return self.category_key.split(".")[-1] if self.category_key else ""


@dataclass
class ActionCategoryDTO:
    """
    Модель категории действий библиотеки DuckDeck.
    """

    id: str
    title_key: str
    icon: str = ""
    items: list[ActionItemDTO] = field(default_factory=list)
    is_expanded: bool = False
    raw_title: Optional[str] = None
    is_custom: bool = False

    def get_title(self) -> str:
        """Возвращает локализованное или пользовательское название категории."""
        if self.is_custom and self.raw_title is not None:
            return self.raw_title
        return t(self.title_key) if self.title_key else (self.raw_title or "")
