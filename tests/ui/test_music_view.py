"""
Тесты для MusicView (экран «Музыка» в оболочке DuckMain):
- Qt.NoFocus и отсутствие :hover в QSS;
- Реактивное обновление через EventBus (media_state_changed, media_sessions_updated, media_source_selected);
- Транспорт (prev / toggle_play / next) и выбор источника (Auto / Web / SMTC);
- retranslate_ui() (RU/EN), apply_theme() ("obsidian" | "duckmain"), идемпотентный cleanup();
- Sibling Isolation: отсутствие прямых импортов из ui/ и других modules.* в modules/media/music_view.py;
- Совместимый re-export shim в ui/music_view.py.
"""
import ast
import base64
from pathlib import Path

import pytest
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QPushButton, QScrollArea

from core.event_bus import bus
from core.i18n import I18nManager
from core.theme import TOUCH_MIN_SIZE
from modules.media.music_view import MusicView, build_music_qss
from ui.music_view import MusicView as ShimMusicView, build_music_qss as shim_build_music_qss


def _make_png_b64() -> str:
    img = QImage(32, 32, QImage.Format_RGB32)
    img.fill(QColor("#ec4899"))
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return base64.b64encode(bytes(buf.data())).decode("ascii")


@pytest.mark.gui
def test_music_view_no_focus_and_touch_invariants(qapp):
    view = MusicView(theme_name="duckmain")
    try:
        assert view.focusPolicy() == Qt.NoFocus
        for btn in view.findChildren(QPushButton):
            assert btn.focusPolicy() == Qt.NoFocus
            assert btn.minimumWidth() >= TOUCH_MIN_SIZE
            assert btn.minimumHeight() >= TOUCH_MIN_SIZE
        for scroll in view.findChildren(QScrollArea):
            assert scroll.focusPolicy() == Qt.NoFocus
        assert ":hover" not in build_music_qss("duckmain")
        assert ":hover" not in build_music_qss("obsidian")
    finally:
        view.cleanup()
        view.close()


@pytest.mark.gui
def test_music_view_eventbus_state_sessions_and_transport(qapp):
    view = MusicView(theme_name="obsidian")
    actions = []
    sources = []
    bus.media_action_requested.connect(actions.append)
    bus.media_source_selected.connect(sources.append)

    try:
        # Транспортные кнопки
        view.btn_np_prev.click()
        view.btn_np_play.click()
        view.btn_np_next.click()
        assert actions == ["prev", "toggle_play", "next"]

        # Обновление состояния трека + обложка
        b64 = _make_png_b64()
        bus.media_state_changed.emit(
            {
                "title": "Test Track",
                "artist": "Test Artist",
                "album": "Test Album",
                "source_app": "Spotify",
                "source_kind": "smtc",
                "is_playing": True,
                "thumbnail_b64": b64,
            }
        )
        assert view.lbl_np_title.text() == "Test Track"
        assert view.lbl_np_artist.text() == "Test Artist · Test Album"
        assert view.lbl_np_source_badge.text() == "Spotify"
        assert view.btn_np_play.text() == "⏸"
        assert not view.lbl_np_cover.pixmap().isNull()

        # Пауза и сброс обложки
        bus.media_state_changed.emit(
            {
                "title": "Paused Track",
                "artist": "Artist 2",
                "source_kind": "embedded",
                "is_playing": False,
                "thumbnail_b64": None,
            }
        )
        assert view.btn_np_play.text() == "▶"
        assert view.lbl_np_cover.pixmap().isNull()
        assert view.lbl_np_cover.text() == "🎵"

        # Список SMTC-сессий
        bus.media_sessions_updated.emit(
            [
                {"session_id": "spotify.exe", "display_name": "Spotify", "is_playing": True},
                {"session_id": "chrome.exe", "display_name": "Chrome", "is_playing": False},
            ]
        )
        assert len(view._session_buttons) == 2
        assert view.lbl_no_sessions.isHidden()
        for btn in view._session_buttons:
            assert btn.focusPolicy() == Qt.NoFocus
            assert btn.minimumHeight() >= TOUCH_MIN_SIZE

        # Переключение источника: Auto / Web / SMTC
        view.btn_source_embedded.click()
        assert view._selected_source == "embedded"
        assert view.btn_source_embedded.isChecked()
        assert not view.btn_source_auto.isChecked()

        view._session_buttons[0].click()
        assert view._selected_source == "smtc:spotify.exe"
        assert view._session_buttons[0].isChecked()

        view.btn_source_auto.click()
        assert view._selected_source == "auto"
        assert view.btn_source_auto.isChecked()
        assert sources == ["embedded", "smtc:spotify.exe", "auto"]

        # Пустой список сессий
        bus.media_sessions_updated.emit([])
        assert len(view._session_buttons) == 0
        assert not view.lbl_no_sessions.isHidden()
    finally:
        bus.media_action_requested.disconnect(actions.append)
        bus.media_source_selected.disconnect(sources.append)
        view.cleanup()
        view.close()


@pytest.mark.gui
def test_music_view_retranslate_theme_and_idempotent_cleanup(qapp):
    i18n = I18nManager()
    prev_lang = i18n.current_language
    view = MusicView(theme_name="obsidian")
    try:
        i18n.set_language("en")
        assert view.lbl_header_title.text() == "Music"
        i18n.set_language("ru")
        assert view.lbl_header_title.text() == "Музыка"

        view.apply_theme("duckmain")
        assert view._theme_name == "duckmain"
        assert "duckmain_music_view" in view.styleSheet()

        view.apply_theme("obsidian")
        assert view._theme_name == "obsidian"

        # Идемпотентный cleanup() и отписка от EventBus
        view.cleanup()
        assert view._is_cleaned_up is True
        view.cleanup()  # повторный вызов не падает

        bus.media_state_changed.emit({"title": "After Cleanup", "is_playing": True})
        assert view.lbl_np_title.text() != "After Cleanup"

        bus.theme_changed.emit("duckmain")
        assert view._theme_name == "obsidian"
    finally:
        i18n.set_language(prev_lang)
        view.cleanup()
        view.close()


@pytest.mark.unit
def test_music_view_sibling_isolation_and_shim_compatibility():
    """Sibling Isolation: modules/media/music_view.py не импортирует ui/ или другие modules.*; ui/music_view.py совместим."""
    assert ShimMusicView is MusicView
    assert shim_build_music_qss is build_music_qss

    src_path = Path(__file__).resolve().parents[2] / "modules" / "media" / "music_view.py"
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    forbidden_imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("ui.") or (
                    alias.name.startswith("modules.") and not alias.name.startswith("modules.media")
                ):
                    forbidden_imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.startswith("ui.") or (
                mod.startswith("modules.") and not mod.startswith("modules.media")
            ):
                forbidden_imports.append(mod)
    assert forbidden_imports == [], f"Запрещённый импорт в modules/media/music_view.py: {forbidden_imports}"
