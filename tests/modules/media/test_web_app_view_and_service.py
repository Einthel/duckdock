"""
Unit-тесты Этапа 1 WebMediaHub:
- MediaService (единый владелец SmtcBridge и MediaCoordinator);
- Арбитраж нескольких embedded-источников в MediaCoordinator и module_id в media_state_changed;
- WebAppSpec и параметризованный WebAppView (ленивая инициализация QWebEngineView,
  Qt.NoFocus, retranslate_ui(), cleanup(), fallback при HAS_WEBENGINE=False).
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QObject, Qt, Signal

from core.event_bus import bus
from core.i18n import I18nManager
from modules.media.coordinator import MediaCoordinator
from modules.media.models import SmtcSessionInfo, WebAppSpec
from modules.media.service import MediaService
from modules.media.view import MediaHubView, WebAppView, YouTubeView


class _FakeSmtcBridge(QObject):
    state_updated = Signal(object)
    sessions_updated = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.started = False
        self.cleaned_up = False
        self.selected_sessions: list[str] = []
        self.sent_actions: list[str] = []

    def start(self) -> None:
        self.started = True

    def get_sessions(self) -> list:
        return [
            SmtcSessionInfo(
                session_id="s1",
                app_id="Spotify.exe",
                display_name="Spotify",
                is_playing=False,
                is_current=True,
            )
        ]

    def select_session(self, session_id: str) -> None:
        self.selected_sessions.append(session_id)

    def send_action(self, action: str) -> None:
        self.sent_actions.append(action)

    def cleanup(self) -> None:
        self.cleaned_up = True


@pytest.mark.unit
def test_media_service_owns_single_bridge_and_handles_refresh_and_cleanup(qapp):
    """MediaService владеет SmtcBridge и MediaCoordinator, обрабатывает refresh и cleanup."""
    bridge = _FakeSmtcBridge()
    service = MediaService(smtc_bridge=bridge, auto_start=True)
    # При передаче внешнего bridge _owns_smtc_bridge=False, но refresh и координатор работают
    assert service.smtc_bridge is bridge
    assert isinstance(service.coordinator, MediaCoordinator)

    refreshed_states: list[dict] = []
    refreshed_sessions: list[list] = []
    bus.media_state_changed.connect(refreshed_states.append)
    bus.media_sessions_updated.connect(refreshed_sessions.append)

    try:
        service.update_embedded_state(
            {"title": "Test Video", "artist": "Channel", "is_playing": True, "source_app": "YouTube"},
            source_id="youtube",
        )
        assert len(refreshed_states) == 1
        assert refreshed_states[-1]["module_id"] == "youtube"

        bus.media_refresh_requested.emit()
        assert len(refreshed_states) == 2
        assert refreshed_states[-1]["title"] == "Test Video"
        assert len(refreshed_sessions) == 1
        assert refreshed_sessions[0][0].display_name == "Spotify"
    finally:
        for sig, slot in (
            (bus.media_state_changed, refreshed_states.append),
            (bus.media_sessions_updated, refreshed_sessions.append),
        ):
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        service.cleanup()
        # Повторный cleanup безопасен
        service.cleanup()


@pytest.mark.unit
def test_coordinator_multi_embedded_arbitration_and_module_id(qapp):
    """Арбитраж нескольких embedded-источников: playing приоритетнее, на паузе — активный WebAppView."""
    bridge = _FakeSmtcBridge()
    coordinator = MediaCoordinator(smtc_bridge=bridge)
    yt_actions: list[str] = []
    ytm_actions: list[str] = []
    twitch_actions: list[str] = []
    emitted: list[dict] = []
    bus.media_state_changed.connect(emitted.append)

    try:
        coordinator.register_embedded_source("youtube", yt_actions.append)
        coordinator.register_embedded_source("youtube_music", ytm_actions.append)
        coordinator.register_embedded_source("twitch", twitch_actions.append)

        # Пользователь открыл twitch, но играет youtube_music
        coordinator.set_active_embedded_source("twitch")
        coordinator.update_embedded_state(
            {"title": "Song 1", "artist": "Artist 1", "is_playing": True, "source_app": "YouTube Music"},
            source_id="youtube_music",
        )
        coordinator.update_embedded_state(
            {"title": "Stream", "artist": "Streamer", "is_playing": False, "source_app": "Twitch"},
            source_id="twitch",
        )

        assert emitted[-1]["module_id"] == "youtube_music"
        assert emitted[-1]["is_playing"] is True

        # Команда уходит воспроизводящему источнику (youtube_music)
        bus.media_action_requested.emit("toggle_play")
        assert ytm_actions == ["toggle_play"]
        assert twitch_actions == []

        # Теперь youtube_music встаёт на паузу -> все на паузе -> команда идёт текущему видимому twitch
        coordinator.update_embedded_state(
            {"title": "Song 1", "artist": "Artist 1", "is_playing": False, "source_app": "YouTube Music"},
            source_id="youtube_music",
        )
        assert coordinator.active_embedded_source_id == "twitch"
        assert emitted[-1]["module_id"] == "twitch"

        bus.media_action_requested.emit("next")
        assert twitch_actions == ["next"]

        # Снятие регистрации источника
        coordinator.unregister_embedded_source("twitch")
        assert coordinator.active_embedded_source_id == "youtube_music"
    finally:
        try:
            bus.media_state_changed.disconnect(emitted.append)
        except Exception:
            pass
        coordinator.cleanup()


@pytest.mark.unit
def test_web_app_view_lazy_init_stealth_focus_i18n_and_cleanup(qapp):
    """WebAppView не создаёт QWebEngineView до showEvent/ensure_loaded, соблюдает Qt.NoFocus и cleanup."""
    assert MediaHubView is WebAppView
    assert YouTubeView is WebAppView

    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)

    bridge = _FakeSmtcBridge()
    service = MediaService(smtc_bridge=bridge, auto_start=False)
    spec = WebAppSpec(
        module_id="twitch",
        default_url="https://www.twitch.tv",
        title_key="media.nav.twitch",
        source_name="Twitch",
    )

    with patch("modules.media.view.HAS_WEBENGINE", False):
        view = WebAppView(spec=spec, media_service=service)
        try:
            assert view.spec.module_id == "twitch"
            assert view.is_loaded is False
            assert view.web_view is None
            assert not view._state_poll_timer.isActive()
            assert view.focusPolicy() == Qt.NoFocus
            assert view.web_page_container.focusPolicy() == Qt.NoFocus
            assert view.btn_reload.focusPolicy() == Qt.NoFocus
            assert view.btn_login.focusPolicy() == Qt.NoFocus
            assert not view.btn_login.isVisible()
            assert view.lbl_header.text() == "Twitch"
            assert hasattr(view, "lbl_fallback_title")

            # Ленивая активация при первом показе
            view.show()
            assert view.is_loaded is True
            assert service.coordinator.active_embedded_source_id == "twitch"

            # Смена языка
            mgr.set_language("en")
            assert view.btn_reload.toolTip() == "Reload page"
            assert view.lbl_fallback_subtitle.text().startswith("Optimized")
        finally:
            mgr.set_language("ru", emit_signal=False)
            view.cleanup()
            assert "twitch" not in service.coordinator._embedded_sources
            service.cleanup()
            view.deleteLater()


@pytest.mark.unit
def test_web_app_view_lazy_webengine_instantiation_on_show(qapp):
    """При HAS_WEBENGINE=True QWebEngineView создаётся только при первом showEvent/ensure_loaded."""
    from PySide6.QtWidgets import QWidget

    created_views: list = []

    class _FakeWebView(QWidget):
        class _FakeUrlChanged:
            def connect(self, _cb):
                pass

        class _FakeLoadFinished:
            def connect(self, _cb):
                pass

        class _FakeSettings:
            def setAttribute(self, *_args):
                pass

        def __init__(self, parent=None):
            super().__init__(parent)
            self.urlChanged = self._FakeUrlChanged()
            self.loadFinished = self._FakeLoadFinished()
            self.last_url = None
            self.zoom = None
            self.page_obj = None
            created_views.append(self)

        def setPage(self, page):
            self.page_obj = page

        def page(self):
            return self.page_obj

        def settings(self):
            return self._FakeSettings()

        def setZoomFactor(self, factor):
            self.zoom = factor

        def setUrl(self, url):
            self.last_url = url

    bridge = _FakeSmtcBridge()
    service = MediaService(smtc_bridge=bridge, auto_start=False)
    spec = WebAppSpec(
        module_id="youtube_music",
        default_url="https://music.youtube.com",
        title_key="media.nav.youtube_music",
        source_name="YouTube Music",
    )

    with patch("modules.media.view.HAS_WEBENGINE", True), patch(
        "modules.media.view.QWebEngineView", _FakeWebView
    ), patch("modules.media.view.DuckDockWebPage", MagicMock()), patch(
        "modules.media.view.WebProfileManager.get_instance"
    ) as mock_prof_mgr:
        mock_prof_mgr.return_value.get_profile.return_value = MagicMock()
        view = WebAppView(spec=spec, media_service=service)
        try:
            # До показа WebEngine не создавался и таймер не запущен
            assert created_views == []
            assert view.web_view is None
            assert view.is_loaded is False
            assert not view._state_poll_timer.isActive()

            # После show() создаётся QWebEngineView с Qt.NoFocus и запускается опрос
            view.show()
            assert len(created_views) == 1
            assert view.web_view is created_views[0]
            assert view.web_view.focusPolicy() == Qt.NoFocus
            assert view.is_loaded is True
            assert view._state_poll_timer.isActive()
            assert view.web_view.last_url.toString() == "https://music.youtube.com"
        finally:
            view.cleanup()
            assert not view._state_poll_timer.isActive()
            service.cleanup()
            view.deleteLater()


@pytest.mark.unit
def test_web_app_view_polls_json_string_and_overrides_smtc_state(qapp):
    """Регрессия PySide6 6.12: _poll_media_state запрашивает JSON.stringify и парсит JSON-строку."""
    import json
    from modules.media.models import MediaTrackState

    bridge = _FakeSmtcBridge()
    service = MediaService(smtc_bridge=bridge, auto_start=False)
    spec = WebAppSpec(
        module_id="youtube_music",
        default_url="https://music.youtube.com",
        title_key="media.nav.youtube_music",
        source_name="YouTube Music",
    )

    emitted: list[dict] = []
    bus.media_state_changed.connect(emitted.append)

    # Сначала в SMTC висит трек из Яндекс.Музыки
    service.coordinator.update_smtc_state(
        MediaTrackState(
            title="Yandex Track",
            artist="Yandex Artist",
            source_app="Yandex.Music",
            source_kind="smtc",
            is_playing=False,
        )
    )
    assert emitted[-1]["title"] == "Yandex Track"

    with patch("modules.media.view.HAS_WEBENGINE", True):
        view = WebAppView(spec=spec, media_service=service)
        try:
            fake_page = MagicMock()

            def _fake_run_js(script, _world_id, cb):
                assert "JSON.stringify" in script
                cb(
                    json.dumps(
                        {
                            "title": "YTM Track",
                            "artist": "YTM Artist",
                            "is_playing": True,
                        }
                    )
                )

            fake_page.runJavaScript.side_effect = _fake_run_js
            fake_web_view = MagicMock()
            fake_web_view.page.return_value = fake_page
            view.web_view = fake_web_view

            # Пустые/невалидные ответы безопасно игнорируются
            view._on_media_state_received("")
            view._on_media_state_received("null")
            view._on_media_state_received("not-json")
            assert emitted[-1]["title"] == "Yandex Track"

            # Опрос через JSON.stringify обновляет MediaCoordinator и перебивает Яндекс.Музыку
            view._poll_media_state()
            assert fake_page.runJavaScript.call_count == 1
            assert emitted[-1]["title"] == "YTM Track"
            assert emitted[-1]["artist"] == "YTM Artist"
            assert emitted[-1]["module_id"] == "youtube_music"
            assert emitted[-1]["source_kind"] == "embedded"
            assert emitted[-1]["is_playing"] is True
        finally:
            try:
                bus.media_state_changed.disconnect(emitted.append)
            except Exception:
                pass
            view.cleanup()
            service.cleanup()
            view.deleteLater()
