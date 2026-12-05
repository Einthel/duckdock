"""
Пакет карточек и утилит для DuckMain Dashboard Split View.
"""
from ui.dashboard.now_playing_card import NowPlayingCard
from ui.dashboard.quick_deck_card import QuickDeckCard
from ui.dashboard.styles import (
    CATEGORY_ICONS,
    DEFAULT_DECK_CONFIG_PATH,
    SWIPE_THRESHOLD_PX,
    build_dashboard_extra_qss,
)
from ui.dashboard.telemetry_card import TelemetryPeripheralsCard

__all__ = [
    "CATEGORY_ICONS",
    "DEFAULT_DECK_CONFIG_PATH",
    "NowPlayingCard",
    "QuickDeckCard",
    "SWIPE_THRESHOLD_PX",
    "TelemetryPeripheralsCard",
    "build_dashboard_extra_qss",
]
