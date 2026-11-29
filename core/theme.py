"""
Единая дизайн-система DuckDock — Dark Obsidian v2.
Содержит токены поверхностей, границ, текста, статусов, типографики,
геометрии, а также хелперы тач-скролла и базовые QSS-шаблоны для 7" панелей.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QScroller

# ==============================================================================
# 1. Палитра поверхностей и границ (Dark Obsidian v2)
# ==============================================================================
SURFACE_0_CANVAS = "#0b0d13"       # Deep Canvas / Void (фон окна и корневых экранов)
SURFACE_1_PANEL = "#0f141f"        # Panels, Sidebar, Header, Drawer, Inspector base
SURFACE_2_CARD = "#141924"         # Cards, Cells, Inputs, Tiles base
SURFACE_3_HOVER = "#1c2940"        # Active / Pressed / Selection / Hover highlight
SURFACE_PRESSED = "#1e3a8a"        # Deep pressed state для тач-кнопок

BORDER_SURFACE_1 = "#1e2638"       # Тонкая граница панелей
BORDER_SURFACE_2 = "#202a3c"       # Граница интерактивных карточек и ячеек
BORDER_HOVER = "#2e3d5c"           # Граница при активном состоянии
BORDER_FOCUS_NEON = "#38bdf8"      # Неоновый акцент выделения (Sky 400)
BORDER_FOCUS_BASE = "#2563eb"      # Единый базовый синий акцент (Blue 600)

# ==============================================================================
# 2. Типографика и цвета текста (Slate Scale)
# ==============================================================================
TEXT_PRIMARY_HIGH = "#f8fafc"      # Основной текст (Slate 50)
TEXT_SECONDARY_MED = "#94a3b8"     # Вторичный текст (Slate 400)
TEXT_MUTED_SUBTLE = "#64748b"      # Подписи и плейсхолдеры (Slate 500)
TEXT_SLOT_INDEX = "#475569"        # Приглушенные индексы (Slate 600)

FONT_FAMILY_UI = '"Segoe UI", "Inter", sans-serif'
FONT_FAMILY_MONO = '"Cascadia Mono", "Consolas", monospace'

# ==============================================================================
# 3. Статусные и акцентные цвета
# ==============================================================================
ACCENT_BLUE = "#2563eb"
ACCENT_BLUE_LIGHT = "#3b82f6"
ACCENT_BLUE_GLOW = "#60a5fa"
ACCENT_BLUE_HOVER = "#1d4ed8"
ACCENT_BLUE_PRESSED = "#1e3a8a"
ACCENT_CYAN = "#38bdf8"
ACCENT_PURPLE = "#a855f7"

STATUS_SUCCESS = "#22c55e"
STATUS_SUCCESS_ALT = "#10b981"
STATUS_WARNING = "#f59e0b"
STATUS_WARNING_ALT = "#fbbf24"
STATUS_DANGER = "#ef4444"
STATUS_DANGER_DARK = "#dc2626"
STATUS_INFO = "#38bdf8"
ACCENT_DANGER = STATUS_DANGER

# ==============================================================================
# 4. Геометрия, радиусы и тач-эргономика (7" 1024x600)
# ==============================================================================
RADIUS_SM = 6
RADIUS_MD = 8
RADIUS_LG = 12
RADIUS_XL = 14

TOUCH_MIN_SIZE = 44

# ==============================================================================
# 5. Единый 6px тёмный QScrollBar и хелпер apply_touch_scroll()
# ==============================================================================
TOUCH_SCROLLBAR_QSS = f"""
QScrollBar:vertical {{
    background: {SURFACE_1_PANEL};
    width: 6px;
    margin: 2px 0;
    border-radius: 3px;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_HOVER};
    min-height: 28px;
    border-radius: 3px;
}}
QScrollBar::handle:vertical:pressed {{
    background: {BORDER_FOCUS_NEON};
}}
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}
QScrollBar:horizontal {{
    background: {SURFACE_1_PANEL};
    height: 6px;
    margin: 0 2px;
    border-radius: 3px;
}}
QScrollBar::handle:horizontal {{
    background: {BORDER_HOVER};
    min-width: 28px;
    border-radius: 3px;
}}
QScrollBar::handle:horizontal:pressed {{
    background: {BORDER_FOCUS_NEON};
}}
QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {{
    background: none;
    width: 0px;
}}
"""


def apply_touch_scroll(
    scroll_area: QScrollArea,
    *,
    gesture_type: Optional[QScroller.ScrollerGestureType] = None,
) -> None:
    """
    Применяет единый тач-скролл к QScrollArea:
    - Qt.NoFocus для самого скролла и viewport (Stealth Focus);
    - QScroller.grabGesture (кинетическая прокрутка пальцем/мышью);
    - Единый 6px тёмный QScrollBar без стрелок.
    """
    scroll_area.setFocusPolicy(Qt.NoFocus)
    viewport = scroll_area.viewport()
    if viewport is not None:
        viewport.setFocusPolicy(Qt.NoFocus)
        target_gesture = (
            gesture_type
            if gesture_type is not None
            else QScroller.LeftMouseButtonGesture
        )
        try:
            QScroller.grabGesture(viewport, target_gesture)
        except Exception:
            pass

    vbar = scroll_area.verticalScrollBar()
    if vbar is not None:
        vbar.setFocusPolicy(Qt.NoFocus)
        vbar.setStyleSheet(TOUCH_SCROLLBAR_QSS)

    hbar = scroll_area.horizontalScrollBar()
    if hbar is not None:
        hbar.setFocusPolicy(Qt.NoFocus)
        hbar.setStyleSheet(TOUCH_SCROLLBAR_QSS)


# ==============================================================================
# 6. Общие QSS-шаблоны для 7" панелей, карточек, бейджей и диалогов
# ==============================================================================
PANEL_HEADER_QSS = f"""
QFrame#panel_header {{
    background-color: {SURFACE_1_PANEL};
    border-bottom: 1px solid {BORDER_SURFACE_1};
}}
QLabel#panel_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 16px;
    font-weight: 700;
    background: transparent;
}}
QLabel#panel_subtitle {{
    color: {TEXT_SECONDARY_MED};
    font-size: 12px;
    font-weight: 500;
    background: transparent;
}}
"""

CARD_QSS = f"""
QFrame[card="true"] {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_LG}px;
}}
QFrame[card="true"][active="true"] {{
    background-color: {SURFACE_3_HOVER};
    border: 1px solid {BORDER_FOCUS_NEON};
}}
"""

EMPTY_STATE_QSS = f"""
QFrame#empty_state_card {{
    background-color: {SURFACE_2_CARD};
    border: 1px dashed {BORDER_HOVER};
    border-radius: {RADIUS_LG}px;
}}
QLabel#empty_state_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 15px;
    font-weight: 700;
    background: transparent;
}}
QLabel#empty_state_hint {{
    color: {TEXT_SECONDARY_MED};
    font-size: 12px;
    background: transparent;
}}
"""

STATUS_BADGE_QSS = f"""
QLabel[badge="true"] {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_MD}px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel[badge="true"][state="ok"] {{
    background-color: rgba(34, 197, 94, 0.14);
    color: {STATUS_SUCCESS};
    border-color: rgba(34, 197, 94, 0.35);
}}
QLabel[badge="true"][state="warn"] {{
    background-color: rgba(245, 158, 11, 0.14);
    color: {STATUS_WARNING};
    border-color: rgba(245, 158, 11, 0.35);
}}
QLabel[badge="true"][state="error"] {{
    background-color: rgba(239, 68, 68, 0.14);
    color: {STATUS_DANGER};
    border-color: rgba(239, 68, 68, 0.35);
}}
QLabel[badge="true"][state="info"] {{
    background-color: rgba(56, 189, 248, 0.14);
    color: {STATUS_INFO};
    border-color: rgba(56, 189, 248, 0.35);
}}
"""

TOUCH_ACTION_BTN_QSS = f"""
QPushButton[touch="true"] {{
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_MD}px;
    font-size: 13px;
    font-weight: 600;
    padding: 6px 12px;
}}
QPushButton[touch="true"]:pressed {{
    background-color: {SURFACE_3_HOVER};
    border-color: {BORDER_FOCUS_NEON};
}}
QPushButton[touch="true"][active="true"] {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}
"""

DARK_DIALOG_QSS = f"""
QDialog {{
    background-color: {SURFACE_0_CANVAS};
    color: {TEXT_PRIMARY_HIGH};
    font-family: {FONT_FAMILY_UI};
}}
QLabel {{
    color: {TEXT_PRIMARY_HIGH};
    background: transparent;
}}
QPushButton {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_MD}px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
    min-height: 30px;
}}
QPushButton:hover {{
    background-color: {SURFACE_3_HOVER};
    border-color: {BORDER_FOCUS_NEON};
}}
QPushButton:pressed {{
    background-color: {SURFACE_PRESSED};
    border-color: {ACCENT_BLUE_LIGHT};
}}
QPushButton[primary="true"] {{
    background-color: {ACCENT_BLUE};
    border-color: {ACCENT_BLUE_LIGHT};
    color: #ffffff;
}}
"""

TOUCH_PANEL_BASE_QSS = (
    PANEL_HEADER_QSS
    + CARD_QSS
    + EMPTY_STATE_QSS
    + STATUS_BADGE_QSS
    + TOUCH_ACTION_BTN_QSS
)

__all__ = [
    "SURFACE_0_CANVAS",
    "SURFACE_1_PANEL",
    "SURFACE_2_CARD",
    "SURFACE_3_HOVER",
    "SURFACE_PRESSED",
    "BORDER_SURFACE_1",
    "BORDER_SURFACE_2",
    "BORDER_HOVER",
    "BORDER_FOCUS_NEON",
    "BORDER_FOCUS_BASE",
    "TEXT_PRIMARY_HIGH",
    "TEXT_SECONDARY_MED",
    "TEXT_MUTED_SUBTLE",
    "TEXT_SLOT_INDEX",
    "FONT_FAMILY_UI",
    "FONT_FAMILY_MONO",
    "ACCENT_BLUE",
    "ACCENT_BLUE_LIGHT",
    "ACCENT_BLUE_GLOW",
    "ACCENT_BLUE_HOVER",
    "ACCENT_BLUE_PRESSED",
    "ACCENT_CYAN",
    "ACCENT_PURPLE",
    "STATUS_SUCCESS",
    "STATUS_SUCCESS_ALT",
    "STATUS_WARNING",
    "STATUS_WARNING_ALT",
    "STATUS_DANGER",
    "STATUS_DANGER_DARK",
    "STATUS_INFO",
    "ACCENT_DANGER",
    "RADIUS_SM",
    "RADIUS_MD",
    "RADIUS_LG",
    "RADIUS_XL",
    "TOUCH_MIN_SIZE",
    "TOUCH_SCROLLBAR_QSS",
    "apply_touch_scroll",
    "PANEL_HEADER_QSS",
    "CARD_QSS",
    "EMPTY_STATE_QSS",
    "STATUS_BADGE_QSS",
    "TOUCH_ACTION_BTN_QSS",
    "DARK_DIALOG_QSS",
    "TOUCH_PANEL_BASE_QSS",
]
