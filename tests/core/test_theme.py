"""Тесты единой дизайн-системы Dark Obsidian v2 (core/theme.py) и тач-эргономики."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QScrollArea

from core import theme
from modules.deck.editor import styles as deck_styles
from modules.deck.models import DeckPageConfig
from modules.deck.widgets.header_bar import HeaderBar
from modules.deck.widgets.interactive_panel import DotPagingWidget
from modules.media.settings_tab import MediaOAuthDialog
from modules.peripherals.widgets.battery_panel import PeripheralsSensorsWidget
from modules.settings.center import styles as settings_styles


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_theme_tokens_and_unification():
    assert theme.SURFACE_0_CANVAS == "#0b0d13"
    assert theme.SURFACE_1_PANEL == "#0f141f"
    assert theme.SURFACE_2_CARD == "#141924"
    assert theme.SURFACE_3_HOVER == "#1c2940"
    assert theme.BORDER_FOCUS_BASE == "#2563eb"
    assert theme.TOUCH_MIN_SIZE == 44
    assert deck_styles.BORDER_FOCUS_BASE == theme.BORDER_FOCUS_BASE
    assert settings_styles.BORDER_FOCUS_BASE == theme.BORDER_FOCUS_BASE


def test_apply_touch_scroll(qapp):
    scroll = QScrollArea()
    theme.apply_touch_scroll(scroll)
    assert scroll.focusPolicy() == Qt.NoFocus
    assert scroll.viewport().focusPolicy() == Qt.NoFocus
    assert scroll.verticalScrollBar().focusPolicy() == Qt.NoFocus
    assert "6px" in scroll.verticalScrollBar().styleSheet()


def test_touch_targets_minimum_44px(qapp):
    hb = HeaderBar()
    hb.set_pages([DeckPageConfig(id="p1", name="Main")], "p1")
    assert hb.btn_reload.width() >= 44
    assert hb.btn_reload.height() >= 44
    assert hb._pill_buttons["p1"].minimumWidth() >= 44
    assert hb._pill_buttons["p1"].minimumHeight() >= 44
    hb.cleanup()

    dots = DotPagingWidget(page_count=3)
    assert dots.height() >= 44
    assert dots.minimumWidth() >= 44
    dots.cleanup()

    periph = PeripheralsSensorsWidget()
    assert periph.btn_refresh.minimumWidth() >= 44
    assert periph.btn_refresh.minimumHeight() >= 44
    periph.cleanup()


def test_media_oauth_dialog_uses_dark_theme(qapp):
    dlg = MediaOAuthDialog("https://example.com")
    assert theme.SURFACE_0_CANVAS in dlg.styleSheet()
    dlg.close()


def test_no_hover_in_7inch_touch_views():
    root = Path(__file__).resolve().parents[2]
    for rel in ("ui/showcase_view.py", "modules/media/view.py"):
        text = (root / rel).read_text(encoding="utf-8")
        assert ":hover" not in text, f"Found sticky :hover in {rel}"
