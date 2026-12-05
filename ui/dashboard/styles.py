"""
Стили, константы и вспомогательные функции для пакетов DashboardView (ui/dashboard/).
"""
from __future__ import annotations

from typing import Dict

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsOpacityEffect, QPushButton, QWidget

from core.theme import (
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_XL,
    TOUCH_MIN_SIZE,
    get_theme,
)

SWIPE_THRESHOLD_PX = 50
DEFAULT_DECK_CONFIG_PATH = "config/deck_config.json"

CATEGORY_ICONS: Dict[str, str] = {
    "mouse": "🖱",
    "keyboard": "⌨",
    "headset": "🎧",
    "gamepad": "🎮",
    "other": "🔋",
}


def build_dashboard_extra_qss(theme_name: str) -> str:
    """Сформировать дополнительные QSS-правила для виджетов DashboardView из токенов темы."""
    pal = get_theme(theme_name)
    return f"""
QLabel#dash_cover_art {{
    background-color: rgba(255, 255, 255, 0.06);
    color: rgba(248, 250, 252, 0.65);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: {RADIUS_XL}px;
    font-size: 52px;
}}
QLabel#dash_track_title {{
    color: #f8fafc;
    font-size: 18px;
    font-weight: 700;
    background: transparent;
}}
QLabel#dash_track_artist {{
    color: rgba(248, 250, 252, 0.72);
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}}
QPushButton[dashTransport="true"] {{
    background: transparent;
    border: none;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
}}
QPushButton[dashTransportBig="true"] {{
    background: transparent;
    border: none;
    min-width: 92px;
    min-height: 76px;
}}
QPushButton#dash_play_pause_btn {{
    background: transparent;
    border: none;
    min-width: 88px;
    min-height: 76px;
}}
QPushButton#dash_source_chip {{
    background-color: rgba(255, 255, 255, 0.08);
    color: #e2e8f0;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 10px;
    padding: 0 10px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#dash_source_chip:pressed {{
    background-color: rgba(255, 255, 255, 0.18);
}}
QPushButton#dash_audio_btn {{
    background-color: rgba(0, 0, 0, 0.24);
    color: #f8fafc;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 12px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: 34px;
    max-height: 36px;
}}
QPushButton#dash_audio_btn:pressed {{
    background-color: rgba(255, 255, 255, 0.18);
    border-color: rgba(255, 255, 255, 0.35);
}}
QPushButton[dashHeaderBtn="true"]:pressed {{
    background-color: rgba(255, 255, 255, 0.18);
    border-color: rgba(255, 255, 255, 0.35);
}}
QPushButton#dash_vol_mute_btn {{
    background-color: rgba(255, 255, 255, 0.08);
    color: #f8fafc;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: {RADIUS_LG}px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
    font-size: 16px;
}}
QPushButton#dash_vol_mute_btn:pressed {{
    background-color: rgba(255, 255, 255, 0.22);
}}
QLabel#dash_vol_percent {{
    color: rgba(248, 250, 252, 0.85);
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}
QPushButton[quickDeckBtn="true"] {{
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: 58px;
    padding: 8px 10px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton[quickDeckBtn="true"]:pressed {{
    background-color: {pal.surface_pressed};
    border-color: {pal.border_focus_neon};
}}
QPushButton[quickDeckBtn="true"][state="executing"] {{
    border: 2px solid {pal.accent_cyan};
}}
QPushButton[quickDeckBtn="true"][state="success"] {{
    border: 2px solid {pal.status_success};
}}
QPushButton[quickDeckBtn="true"][state="error"] {{
    border: 2px solid {pal.status_danger};
}}
QPushButton[quickDeckBtn="true"][empty="true"] {{
    color: {pal.text_muted};
    border-style: dashed;
}}
QFrame[tempPill="true"] {{
    background-color: {pal.surface_1};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    padding: 6px 10px;
}}
QLabel[tempValue="true"] {{
    color: {pal.text_primary};
    font-size: 18px;
    font-weight: 700;
    background: transparent;
}}
QLabel[tempValue="true"][state="ok"] {{
    color: {pal.status_info};
}}
QLabel[tempValue="true"][state="warn"] {{
    color: {pal.status_warning};
}}
QLabel[tempValue="true"][state="error"] {{
    color: {pal.status_danger};
}}
QLabel[periphItem="true"] {{
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_1};
    border-radius: {RADIUS_MD}px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
}}
QLabel[periphItem="true"][low="true"] {{
    color: {pal.status_danger};
    border-color: {pal.status_danger};
}}
"""


def set_widget_state(widget: QWidget, prop: str, value: str) -> None:
    """Обновить dynamic property виджета и перерисовать его стиль."""
    widget.setProperty(prop, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def lerp_color(c1: QColor, c2: QColor, t_val: float) -> QColor:
    """Линейная интерполяция двух QColor."""
    t_clamped = max(0.0, min(1.0, float(t_val)))
    return QColor(
        int(round(c1.red() + (c2.red() - c1.red()) * t_clamped)),
        int(round(c1.green() + (c2.green() - c1.green()) * t_clamped)),
        int(round(c1.blue() + (c2.blue() - c1.blue()) * t_clamped)),
        int(round(c1.alpha() + (c2.alpha() - c1.alpha()) * t_clamped)),
    )


def set_btn_available(btn: QPushButton, available: bool) -> None:
    """Установить доступность кнопки с визуальным затемнением через QGraphicsOpacityEffect."""
    btn.setEnabled(available)
    eff = btn.graphicsEffect()
    if not isinstance(eff, QGraphicsOpacityEffect):
        eff = QGraphicsOpacityEffect(btn)
        btn.setGraphicsEffect(eff)
    eff.setOpacity(1.0 if available else 0.25)


def classify_media_source(source_app: str) -> str:
    """Классифицировать имя приложения-источника медиа для отображения иконки."""
    low = (source_app or "").strip().lower()
    if any(k in low for k in ("yandex", "яндекс", "yamusic")):
        return "yandex"
    if any(k in low for k in ("youtube", "ytmusic", "youtubemusic", "chrome", "edge", "firefox", "browser")):
        return "youtube"
    if "spotify" in low:
        return "spotify"
    return "default"


def is_headphones_device(device_name: str) -> bool:
    """Определить, относится ли имя аудиоустройства к наушникам/гарнитуре."""
    low = (device_name or "").strip().lower()
    return any(
        k in low
        for k in (
            "headphone",
            "headset",
            "earphone",
            "earbud",
            "airpods",
            "buds",
            "наушн",
            "гарнитур",
            "arctis",
            "hyperx",
            "steelseries",
            "logitech g",
            "razer",
        )
    )
