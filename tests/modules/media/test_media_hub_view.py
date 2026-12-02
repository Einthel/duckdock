"""
UI-тесты для MediaHubView (Web | Now Playing), DeckLeftSection и MiniMediaBar (source_app).
"""
import base64
from unittest.mock import patch

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt, Signal
from PySide6.QtGui import QColor, QImage

from core.event_bus import bus
from core.i18n import I18nManager
from modules.deck.widgets.interactive_panel import DeckLeftSection
from modules.media import MediaHubView as ExportedMediaHubView, YouTubeView as ExportedYouTubeView
from modules.media.coordinator import MediaCoordinator
from modules.media.models import MediaTrackState, SmtcSessionInfo
from modules.media.view import MediaHubView, YouTubeView
from modules.media.widgets.mini_media_bar import MiniMediaBar


class _FakeSmtcBridge(QObject):
    state_updated = Signal(object)
    sessions_updated = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_sessions: list[str] = []
        self.sent_actions: list[str] = []
        self._sessions: list = []

    def get_sessions(self) -> list:
        return list(self._sessions)

    def start(self) -> None:
        pass

    def select_session(self, session_id: str) -> None:
        self.selected_sessions.append(session_id)

    def send_action(self, action: str) -> None:
        self.sent_actions.append(action)

    def cleanup(self) -> None:
        pass


def _make_b64_png(width: int = 32, height: int = 32) -> str:
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor("#38bdf8"))
    arr = QByteArray()
    buf = QBuffer(arr)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return base64.b64encode(bytes(arr)).decode("ascii")


@pytest.mark.unit
def test_media_hub_view_exports_and_tab_switching(qapp):
    """Проверка алиаса YouTubeView, Stealth Focus и чистого Web-хаба без вкладки Now Playing."""
    assert YouTubeView is MediaHubView
    assert ExportedMediaHubView is MediaHubView
    assert ExportedYouTubeView is MediaHubView

    bridge = _FakeSmtcBridge()
    coordinator = MediaCoordinator(smtc_bridge=bridge)

    with patch("modules.media.view.HAS_WEBENGINE", False):
        view = MediaHubView(smtc_bridge=bridge, coordinator=coordinator)
        try:
            assert view.focusPolicy() == Qt.NoFocus
            assert not view.btn_login.isVisible()
            assert hasattr(view, "web_page_container")
            assert not hasattr(view, "content_stack")
            assert not hasattr(view, "btn_tab_web")
            assert not hasattr(view, "btn_tab_now_playing")
            assert not hasattr(view, "now_playing_page")
        finally:
            view.cleanup()
            coordinator.cleanup()
            view.deleteLater()


@pytest.mark.unit
def test_media_hub_now_playing_cover_sessions_and_i18n(qapp):
    """Проверка интеграции MediaHubView (Web) и MusicView (SMTC Now Playing) через EventBus."""
    from ui.music_view import MusicView

    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)

    bridge = _FakeSmtcBridge()
    coordinator = MediaCoordinator(smtc_bridge=bridge)

    with patch("modules.media.view.HAS_WEBENGINE", False):
        hub_view = MediaHubView(smtc_bridge=bridge, coordinator=coordinator)
        music_view = MusicView()
        try:
            assert music_view.focusPolicy() == Qt.NoFocus
            assert music_view.lbl_np_title.text() == "Нет активного трека"
            assert music_view.lbl_no_sessions.isVisibleTo(music_view)

            # Приходит SMTC-сессия и трек с обложкой
            session = SmtcSessionInfo(
                session_id="spotify_1",
                app_id="Spotify.exe",
                display_name="Spotify",
                is_playing=True,
                is_current=True,
            )
            bridge.sessions_updated.emit([session])
            assert len(music_view._session_buttons) == 1
            assert "Spotify" in music_view._session_buttons[0].text()
            assert "Играет" in music_view._session_buttons[0].text()
            assert not music_view.lbl_no_sessions.isVisibleTo(music_view)

            thumb_b64 = _make_b64_png()
            bridge.state_updated.emit(
                MediaTrackState(
                    title="Midnight City",
                    artist="M83",
                    album="Hurry Up",
                    source_app="Spotify",
                    source_kind="smtc",
                    is_playing=True,
                    thumbnail_b64=thumb_b64,
                )
            )

            assert music_view.lbl_np_title.text() == "Midnight City"
            assert music_view.lbl_np_artist.text() == "M83 · Hurry Up"
            assert music_view.lbl_np_source_badge.text() == "Spotify"
            assert music_view.btn_np_play.text() == "⏸"
            assert not music_view.lbl_np_cover.pixmap().isNull()

            # Выбор SMTC-сессии по тапу
            music_view._session_buttons[0].click()
            assert coordinator.pinned_source == "smtc:spotify_1"
            assert bridge.selected_sessions[-1] == "spotify_1"

            # Кнопки управления на Now Playing маршрутизируются в SMTC
            music_view.btn_np_next.click()
            assert bridge.sent_actions == ["next"]

            # Сброс на Auto
            music_view.btn_source_auto.click()
            assert coordinator.pinned_source == "auto"

            # Смена языка на EN обновляет тексты Now Playing и список сессий
            mgr.set_language("en")
            assert music_view.btn_source_auto.text() == "Auto"
            assert "Playing" in music_view._session_buttons[0].text()

            # Сброс обложки в placeholder при thumbnail_b64=None
            bridge.state_updated.emit(
                MediaTrackState(
                    title="Track Without Cover",
                    artist="Artist",
                    source_app="Chrome",
                    source_kind="smtc",
                    is_playing=False,
                    thumbnail_b64=None,
                )
            )
            assert music_view.lbl_np_cover.pixmap().isNull()
            assert music_view.lbl_np_cover.text() == "🎵"

            # Запрос обновления состояния через EventBus публикует состояние трека и SMTC-сессии
            bridge._sessions = [session]
            refreshed_states = []
            refreshed_sessions = []
            bus.media_state_changed.connect(refreshed_states.append)
            bus.media_sessions_updated.connect(refreshed_sessions.append)
            try:
                bus.media_refresh_requested.emit()
            finally:
                bus.media_state_changed.disconnect(refreshed_states.append)
                bus.media_sessions_updated.disconnect(refreshed_sessions.append)
            assert any(s.get("title") == "Track Without Cover" for s in refreshed_states)
            assert len(refreshed_sessions) >= 1 and len(refreshed_sessions[-1]) == 1
            assert music_view.lbl_np_title.text() == "Track Without Cover"
        finally:
            mgr.set_language("ru", emit_signal=False)
            music_view.cleanup()
            hub_view.cleanup()
            coordinator.cleanup()
            music_view.deleteLater()
            hub_view.deleteLater()


@pytest.mark.unit
def test_deck_left_section_and_mini_media_bar_show_source_app(qapp):
    """DeckLeftSection и MiniMediaBar корректно отображают source_app без поломки контрактов."""
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)

    deck_left = DeckLeftSection()
    mini_bar = MiniMediaBar()
    try:
        bus.media_state_changed.emit(
            {
                "title": "Starboy",
                "artist": "The Weeknd",
                "source_app": "Spotify",
                "is_playing": True,
            }
        )
        assert deck_left.lbl_title.text() == "Starboy"
        assert "The Weeknd" in deck_left.lbl_artist.text()
        assert "Spotify" in deck_left.lbl_artist.text()
        assert "Spotify" in deck_left.toolTip()
        assert "Spotify" in mini_bar.toolTip()
    finally:
        deck_left.cleanup()
        mini_bar.cleanup()
        deck_left.deleteLater()
        mini_bar.deleteLater()


@pytest.mark.unit
def test_media_hub_reloads_on_media_auth_updated(qapp):
    """После обновления авторизации в настройках MediaHubView перезагружает веб-страницу."""
    bridge = _FakeSmtcBridge()
    coordinator = MediaCoordinator(smtc_bridge=bridge)

    with patch("modules.media.view.HAS_WEBENGINE", False):
        view = MediaHubView(smtc_bridge=bridge, coordinator=coordinator)
        try:
            with patch.object(view, "reload_page") as mock_reload:
                bus.media_auth_updated.emit()
                mock_reload.assert_called_once()
        finally:
            view.cleanup()
            coordinator.cleanup()
            view.deleteLater()
