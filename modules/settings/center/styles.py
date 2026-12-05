"""
Стили и дизайн-токены Единого центра настроек DuckDock (Dark Obsidian v2).
"""
from __future__ import annotations

from typing import Any

from core.theme import (
    BORDER_FOCUS_BASE,
    BORDER_FOCUS_NEON,
    BORDER_HOVER,
    BORDER_SURFACE_1,
    BORDER_SURFACE_2,
    FONT_FAMILY_MONO,
    FONT_FAMILY_UI,
    STATUS_DANGER,
    STATUS_DANGER_DARK,
    STATUS_WARNING_ALT,
    SURFACE_0_CANVAS,
    SURFACE_1_PANEL,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
)
from core.window_theme import apply_immersive_dark_titlebar

WINDOW_DEFAULT_SIZE = (1120, 800)
WINDOW_MIN_SIZE = (1040, 720)
NAV_WIDTH = 96

SETTINGS_CENTER_QSS = f"""
QMainWindow#settings_center_window,
QWidget#settings_center_root {{
    background-color: {SURFACE_0_CANVAS};
    color: {TEXT_PRIMARY_HIGH};
    font-family: {FONT_FAMILY_UI};
}}

QFrame#settings_center_nav {{
    background-color: {SURFACE_1_PANEL};
    border-right: 1px solid {BORDER_SURFACE_1};
}}

QPushButton.center-nav-btn {{
    background-color: #1a1e28;
    color: #8b9bb4;
    border: 1px solid #282f40;
    border-radius: 12px;
    padding: 0px;
}}

QLabel#settings_nav_icon {{
    color: #8b9bb4;
    font-size: 18px;
    font-weight: bold;
    background: transparent;
}}

QLabel#settings_nav_label {{
    color: #8b9bb4;
    font-size: 10px;
    font-weight: 600;
    background: transparent;
}}

QLabel#settings_nav_dirty_dot {{
    background-color: #fbbf24;
    border-radius: 4px;
}}

QPushButton.center-nav-btn:hover {{
    background-color: {SURFACE_3_HOVER};
    color: {TEXT_PRIMARY_HIGH};
    border-color: #3b82f6;
}}

QPushButton.center-nav-btn:hover QLabel#settings_nav_icon,
QPushButton.center-nav-btn:hover QLabel#settings_nav_label {{
    color: {TEXT_PRIMARY_HIGH};
}}

QPushButton.center-nav-btn:pressed {{
    background-color: #1e3a8a;
    color: #ffffff;
    border-color: #3b82f6;
}}

QPushButton.center-nav-btn[dirty="true"] {{
    border-color: #fbbf24;
}}

QPushButton.center-nav-btn[active="true"] {{
    background-color: #2563eb;
    color: #ffffff;
    border-color: #60a5fa;
}}

QPushButton.center-nav-btn[active="true"] QLabel#settings_nav_icon,
QPushButton.center-nav-btn[active="true"] QLabel#settings_nav_label {{
    color: #ffffff;
}}

QStackedWidget#settings_center_stack {{
    background-color: {SURFACE_0_CANVAS};
}}

QFrame#settings_center_footer {{
    background-color: {SURFACE_1_PANEL};
    border-top: 1px solid {BORDER_SURFACE_1};
}}

QFrame#settings_center_topbar {{
    background-color: {SURFACE_1_PANEL};
    border-bottom: 1px solid {BORDER_SURFACE_1};
}}

QLineEdit#settings_center_search {{
    background-color: {SURFACE_0_CANVAS};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 8px;
    padding: 5px 12px;
    color: {TEXT_PRIMARY_HIGH};
    font-size: 13px;
}}

QLineEdit#settings_center_search:focus {{
    border: 1.5px solid {BORDER_FOCUS_NEON};
}}

QPushButton.center-nav-btn[search_match="true"] {{
    border-color: {BORDER_FOCUS_NEON};
}}

QGroupBox[search_match="true"] {{
    border: 1.5px solid {BORDER_FOCUS_NEON};
}}

QFrame#duckmain_tracked_details_card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 10px;
}}

QLabel#duckmain_wallpaper_preview,
QLabel#duckmain_app_icon_preview {{
    background-color: {SURFACE_0_CANVAS};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 8px;
    color: {TEXT_MUTED_SUBTLE};
    font-size: 11px;
}}

QLabel#settings_center_dirty_label {{
    color: {TEXT_SECONDARY_MED};
    font-size: 12px;
    font-weight: 600;
}}

QLabel#settings_center_dirty_label[dirty="true"] {{
    color: #fbbf24;
}}

QLabel#settings_status_label[state="ok"] {{
    color: #4ade80;
    font-weight: bold;
}}

QLabel#settings_status_label[state="muted"] {{
    color: {TEXT_SECONDARY_MED};
}}

QPushButton.center-action-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 8px;
    padding: 5px 16px;
    font-size: 13px;
    font-weight: 600;
    min-height: 24px;
}}

QPushButton.center-action-btn:hover {{
    background-color: {SURFACE_3_HOVER};
    border-color: {BORDER_FOCUS_NEON};
}}

QPushButton.center-action-btn[primary="true"] {{
    background-color: {BORDER_FOCUS_BASE};
    border-color: #3b82f6;
    color: #ffffff;
}}

QPushButton.center-action-btn[primary="true"]:hover {{
    background-color: #1d4ed8;
}}

QPushButton.center-action-btn:disabled {{
    background-color: {SURFACE_1_PANEL};
    color: {TEXT_MUTED_SUBTLE};
    border-color: {BORDER_SURFACE_1};
}}

QPushButton.center-icon-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 8px;
    padding: 0px;
    font-size: 16px;
    min-width: 36px;
    max-width: 36px;
    min-height: 34px;
    max-height: 34px;
}}

QPushButton.center-icon-btn:hover {{
    background-color: {SURFACE_3_HOVER};
    border-color: {BORDER_FOCUS_NEON};
}}

QFrame#settings_placeholder_card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 14px;
}}

QLabel#settings_placeholder_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 20px;
    font-weight: 700;
}}

QLabel#settings_placeholder_hint {{
    color: {TEXT_SECONDARY_MED};
    font-size: 13px;
}}

/* ==========================================================================
 * Единый стиль контента вкладок (Dark Obsidian v2)
 * ========================================================================== */
QScrollArea,
QScrollArea > QWidget > QWidget {{
    background-color: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0px;
    border-radius: 3px;
}}

QScrollBar::handle:vertical {{
    background: {BORDER_SURFACE_1};
    min-height: 24px;
    border-radius: 3px;
}}

QScrollBar::handle:vertical:hover {{
    background: #2e3d5c;
}}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {{
    height: 0px;
    background: none;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 6px;
    margin: 0px;
    border-radius: 3px;
}}

QScrollBar::handle:horizontal {{
    background: {BORDER_SURFACE_1};
    min-width: 24px;
    border-radius: 3px;
}}

QScrollBar::handle:horizontal:hover {{
    background: #2e3d5c;
}}

QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {{
    width: 0px;
    background: none;
}}

QGroupBox {{
    background-color: {SURFACE_1_PANEL};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 12px;
    margin-top: 14px;
    padding: 18px 16px 14px 16px;
    color: {TEXT_PRIMARY_HIGH};
    font-size: 13px;
    font-weight: 700;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 2px 8px;
    background-color: {SURFACE_0_CANVAS};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 6px;
    color: {BORDER_FOCUS_NEON};
    font-size: 12px;
    font-weight: 700;
}}

QLabel {{
    color: {TEXT_PRIMARY_HIGH};
    background-color: transparent;
    font-size: 13px;
}}

QComboBox {{
    background-color: #101522;
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 6px;
    padding: 4px 10px;
    color: {TEXT_PRIMARY_HIGH};
    font-size: 13px;
    font-weight: 500;
    min-height: 26px;
}}

QComboBox:hover {{
    background-color: {SURFACE_2_CARD};
    border-color: #2e3d5c;
}}

QComboBox:focus, QComboBox:on {{
    border: 1.5px solid {BORDER_FOCUS_NEON};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: none;
    background: transparent;
}}

QComboBox::down-arrow {{
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {TEXT_SECONDARY_MED};
    margin-right: 6px;
}}

QComboBox::down-arrow:hover {{
    border-top: 5px solid {TEXT_PRIMARY_HIGH};
}}

QComboBox QAbstractItemView {{
    background-color: {SURFACE_1_PANEL};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 6px;
    padding: 4px;
    selection-background-color: {SURFACE_3_HOVER};
    selection-color: {BORDER_FOCUS_NEON};
    color: {TEXT_PRIMARY_HIGH};
    outline: none;
}}

QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding: 4px 10px;
    border-radius: 4px;
    color: {TEXT_PRIMARY_HIGH};
}}

QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected {{
    background-color: {SURFACE_3_HOVER};
    color: {BORDER_FOCUS_NEON};
}}

QLineEdit,
QSpinBox,
QDoubleSpinBox {{
    background-color: #101522;
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 6px;
    padding: 4px 10px;
    color: {TEXT_PRIMARY_HIGH};
    font-size: 13px;
    min-height: 26px;
    selection-background-color: {BORDER_FOCUS_BASE};
}}

QLineEdit:hover,
QSpinBox:hover,
QDoubleSpinBox:hover {{
    background-color: {SURFACE_2_CARD};
    border-color: #2e3d5c;
}}

QLineEdit:focus,
QSpinBox:focus,
QDoubleSpinBox:focus {{
    border: 1.5px solid {BORDER_FOCUS_NEON};
}}

QSpinBox::up-button,
QDoubleSpinBox::up-button,
QSpinBox::down-button,
QDoubleSpinBox::down-button {{
    background-color: transparent;
    border: none;
    width: 18px;
}}

QSpinBox::up-arrow,
QDoubleSpinBox::up-arrow {{
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 4px solid {TEXT_SECONDARY_MED};
}}

QSpinBox::down-arrow,
QDoubleSpinBox::down-arrow {{
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 4px solid {TEXT_SECONDARY_MED};
}}

QCheckBox {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 13px;
    font-weight: 500;
    spacing: 8px;
    background: transparent;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 4px;
    background-color: #101522;
}}

QCheckBox::indicator:hover {{
    border-color: #2e3d5c;
    background-color: {SURFACE_2_CARD};
}}

QCheckBox::indicator:checked {{
    background-color: {BORDER_FOCUS_BASE};
    border-color: {BORDER_FOCUS_NEON};
}}

QSlider::groove:horizontal {{
    background: {BORDER_SURFACE_1};
    height: 6px;
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {BORDER_FOCUS_BASE};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: {BORDER_FOCUS_NEON};
    border: 1px solid #ffffff;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}}

QTableWidget,
QListWidget {{
    background-color: #101522;
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 8px;
    color: {TEXT_PRIMARY_HIGH};
    gridline-color: {BORDER_SURFACE_1};
    selection-background-color: {SURFACE_3_HOVER};
    selection-color: {TEXT_PRIMARY_HIGH};
    outline: none;
}}

QTableWidget::item,
QListWidget::item {{
    padding: 4px 8px;
}}

QTableWidget::item:selected,
QListWidget::item:selected {{
    background-color: {SURFACE_3_HOVER};
    color: {BORDER_FOCUS_NEON};
}}

QHeaderView::section {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: none;
    border-right: 1px solid {BORDER_SURFACE_1};
    border-bottom: 1px solid {BORDER_SURFACE_1};
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QTableCornerButton::section {{
    background-color: {SURFACE_2_CARD};
    border: none;
    border-bottom: 1px solid {BORDER_SURFACE_1};
}}

/* ==========================================================================
 * Компоненты вкладки GeneralSettingsTab (Вариант A)
 * ========================================================================== */
QToolButton.center-spoiler-btn {{
    background-color: {SURFACE_0_CANVAS};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}}

QToolButton.center-spoiler-btn:hover {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border-color: {BORDER_HOVER};
}}

QToolButton.center-spoiler-btn:checked {{
    color: {BORDER_FOCUS_NEON};
    border-color: {BORDER_FOCUS_BASE};
}}

QFrame.center-spoiler-body {{
    background-color: {SURFACE_0_CANVAS};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: 8px;
}}

QLabel.center-helper-text {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 11px;
    font-weight: 400;
    background: transparent;
    padding-left: 24px;
}}

QLabel.center-restart-badge {{
    color: {STATUS_WARNING_ALT};
    background-color: {SURFACE_2_CARD};
    border: 1px solid {STATUS_WARNING_ALT};
    border-radius: 6px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 600;
}}

QPushButton.center-preset-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: 8px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
    min-height: 24px;
}}

QPushButton.center-preset-btn:hover {{
    background-color: {SURFACE_3_HOVER};
    color: {TEXT_PRIMARY_HIGH};
    border-color: {BORDER_HOVER};
}}

QPushButton.center-preset-btn[active="true"] {{
    background-color: {SURFACE_3_HOVER};
    color: {BORDER_FOCUS_NEON};
    border: 1.5px solid {BORDER_FOCUS_NEON};
}}

QLabel.center-value-badge {{
    color: {BORDER_FOCUS_NEON};
    font-family: {FONT_FAMILY_MONO};
    font-size: 12px;
    font-weight: 700;
    min-width: 40px;
    background: transparent;
}}

QLabel.center-diag-value {{
    color: {TEXT_PRIMARY_HIGH};
    font-family: {FONT_FAMILY_MONO};
    font-size: 12px;
    background: transparent;
}}

QPushButton.center-action-btn[danger="true"] {{
    color: {STATUS_DANGER};
    border-color: {STATUS_DANGER_DARK};
}}

QPushButton.center-action-btn[danger="true"]:hover {{
    background-color: {SURFACE_3_HOVER};
    color: {TEXT_PRIMARY_HIGH};
    border-color: {STATUS_DANGER};
}}
"""


def apply_settings_center_theme(window: Any) -> None:
    """Применить тему Dark Obsidian v2 и тёмный заголовок Win32 к окну SettingsCenter."""
    apply_immersive_dark_titlebar(window)
    if hasattr(window, "setStyleSheet"):
        window.setStyleSheet(SETTINGS_CENTER_QSS)


__all__ = [
    "WINDOW_DEFAULT_SIZE",
    "WINDOW_MIN_SIZE",
    "NAV_WIDTH",
    "SETTINGS_CENTER_QSS",
    "apply_settings_center_theme",
]
