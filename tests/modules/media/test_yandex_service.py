"""
Unit-тесты для YandexMusicService, интеграции с MediaCoordinator и сохранения токена в MediaSettingsTab.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import logging

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLineEdit

from core.config_schema import AppConfig, load_config, save_config
from core.event_bus import bus
from core.secret_store import YANDEX_MUSIC_TOKEN_KEY, load_secret
from modules.media import yandex_service as ym_mod
from modules.media.coordinator import MediaCoordinator
from modules.media.models import MediaTrackState
from modules.media.settings_tab import MediaSettingsTab
from modules.media.yandex_service import YandexMusicService, is_yandex_music_app


class _FakeSmtcBridge(QObject):
    state_updated = Signal(object)
    sessions_updated = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sent_actions: list[str] = []

    def select_session(self, _session_id: str) -> None:
        pass

    def send_action(self, action: str) -> None:
        self.sent_actions.append(action)


def _make_mock_client(liked_ids=None, search_id="1001"):
    client = MagicMock()
    client.me = SimpleNamespace(account=SimpleNamespace(uid=1))
    likes = [SimpleNamespace(id=tid) for tid in (liked_ids or [])]
    client.users_likes_tracks.return_value = SimpleNamespace(tracks=likes)
    if search_id is not None:
        client.search.return_value = SimpleNamespace(
            tracks=SimpleNamespace(results=[SimpleNamespace(id=search_id)])
        )
    else:
        client.search.return_value = SimpleNamespace(tracks=SimpleNamespace(results=[]))
    return client


@pytest.mark.unit
def test_is_yandex_music_app():
    assert is_yandex_music_app("ru.yandex.desktop.music") is True
    assert is_yandex_music_app("Yandex Music.exe") is True
    assert is_yandex_music_app("Яндекс Музыка") is True
    assert is_yandex_music_app("Spotify") is False
    assert is_yandex_music_app("") is False


@pytest.mark.unit
def test_yandex_service_graceful_degradation_without_package_or_token(qapp):
    # Без токена
    with patch.object(ym_mod, "HAS_YANDEX_MUSIC", True), patch.object(
        ym_mod, "YandexMusicClient", MagicMock()
    ):
        svc = YandexMusicService(token="", debounce_ms=0)
        assert svc.is_available is False
        svc.request_track_status("Song", "Artist")
        svc.perform_action("like", "Song", "Artist")
        svc.cleanup()

    # Без пакета yandex-music
    with patch.object(ym_mod, "HAS_YANDEX_MUSIC", False), patch.object(
        ym_mod, "YandexMusicClient", None
    ):
        svc = YandexMusicService(token="secret_token", debounce_ms=0)
        assert svc.is_available is False
        svc.request_track_status("Song", "Artist")
        svc.perform_action("like", "Song", "Artist")
        svc.cleanup()


@pytest.mark.unit
def test_yandex_service_resolve_cache_lru_and_debounce(qapp):
    mock_client = _make_mock_client(liked_ids=["1001"], search_id="1001")
    with patch.object(ym_mod, "HAS_YANDEX_MUSIC", True), patch.object(
        ym_mod, "YandexMusicClient", return_value=mock_client
    ), patch.object(ym_mod, "MAX_TRACK_CACHE_SIZE", 2):
        svc = YandexMusicService(token="tok_123", debounce_ms=20)
        assert svc.is_available is True

        resolved: list[tuple[str, str, str]] = []
        svc.track_like_resolved.connect(lambda t, a, s: resolved.append((t, a, s)))

        try:
            # Быстрые последовательные вызовы -> debounce оставляет только последний
            svc.request_track_status("Old Track", "Old Artist")
            svc.request_track_status("Track 1", "Artist 1")
            qapp.processEvents()

            # Ждём срабатывания debounce и завершения QThreadPool
            import time
            deadline = time.monotonic() + 2.0
            while len(resolved) < 1 and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)

            assert resolved == [("Track 1", "Artist 1", "like")]
            assert mock_client.search.call_count == 1
            assert mock_client.users_likes_tracks.call_count == 1

            # Повторный запрос того же трека идёт из кэша без новых сетевых вызовов
            svc.request_track_status("Track 1", "Artist 1")
            deadline = time.monotonic() + 1.0
            while len(resolved) < 2 and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert len(resolved) == 2
            assert mock_client.search.call_count == 1

            # Проверка LRU-вытеснения при MAX_TRACK_CACHE_SIZE = 2
            svc._resolve_track_id_sync(mock_client, "Track 2", "Artist 2")
            svc._resolve_track_id_sync(mock_client, "Track 3", "Artist 3")
            assert len(svc._track_id_cache) == 2
            assert ("track 1", "artist 1") not in svc._track_id_cache
        finally:
            svc.cleanup()


@pytest.mark.unit
def test_yandex_service_like_toggle_and_dislike_autoskip(qapp):
    mock_client = _make_mock_client(liked_ids=[], search_id="777")
    with patch.object(ym_mod, "HAS_YANDEX_MUSIC", True), patch.object(
        ym_mod, "YandexMusicClient", return_value=mock_client
    ):
        svc = YandexMusicService(token="tok_xyz", debounce_ms=0)
        actions: list[tuple] = []
        svc.action_completed.connect(lambda *args: actions.append(args))

        try:
            import time
            # 1. Like -> добавление лайка
            svc.perform_action("like", "My Song", "My Artist")
            deadline = time.monotonic() + 2.0
            while len(actions) < 1 and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert actions[-1] == ("like", "My Song", "My Artist", "like", False)
            mock_client.users_likes_tracks_add.assert_called_once_with("777")

            # 2. Повторный Like -> снятие лайка
            svc.perform_action("like", "My Song", "My Artist")
            deadline = time.monotonic() + 2.0
            while len(actions) < 2 and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert actions[-1] == ("like", "My Song", "My Artist", "none", False)
            mock_client.users_likes_tracks_remove.assert_called_once_with("777")

            # 3. Dislike -> дизлайк + auto_skip=True
            svc.perform_action("dislike", "My Song", "My Artist")
            deadline = time.monotonic() + 2.0
            while len(actions) < 3 and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert actions[-1] == ("dislike", "My Song", "My Artist", "dislike", True)
            mock_client.users_dislikes_tracks_add.assert_called_once_with("777")
        finally:
            svc.cleanup()


@pytest.mark.unit
def test_yandex_service_network_errors_do_not_crash_or_log_token(qapp, caplog):
    secret = "y0_SUPER_SECRET_TOKEN_999"
    mock_client = _make_mock_client()
    mock_client.users_likes_tracks.side_effect = RuntimeError(f"auth failed for {secret}")
    with patch.object(ym_mod, "HAS_YANDEX_MUSIC", True), patch.object(
        ym_mod, "YandexMusicClient", return_value=mock_client
    ):
        svc = YandexMusicService(token=secret, debounce_ms=0)
        try:
            with caplog.at_level(logging.WARNING):
                state = svc._resolve_like_state_sync(mock_client, "Song", "Artist")
                assert state == "none"
                new_state, auto_skip = svc._perform_action_sync(mock_client, "like", "Song", "Artist")
                assert new_state == "none"
                assert auto_skip is False
            assert secret not in caplog.text
        finally:
            svc.cleanup()


@pytest.mark.unit
def test_coordinator_yandex_integration_routing_and_config_update(qapp):
    bridge = _FakeSmtcBridge()
    mock_client = _make_mock_client(liked_ids=["555"], search_id="555")
    with patch.object(ym_mod, "HAS_YANDEX_MUSIC", True), patch.object(
        ym_mod, "YandexMusicClient", return_value=mock_client
    ):
        ym_svc = YandexMusicService(token="tok_init", debounce_ms=0)
        coordinator = MediaCoordinator(
            smtc_bridge=bridge,
            embedded_action_handler=MagicMock(),
            yandex_service=ym_svc,
        )
        emitted: list[dict] = []
        def _on_state(item):
            emitted.append(item)
        bus.media_state_changed.connect(_on_state)

        try:
            import time
            coordinator.update_smtc_state(
                MediaTrackState(
                    title="Yandex Track",
                    artist="Yandex Artist",
                    source_app="ru.yandex.desktop.music",
                    source_kind="smtc",
                    is_playing=True,
                )
            )
            assert emitted[-1]["can_like"] is True

            # Ждём резолва like_state
            deadline = time.monotonic() + 2.0
            while emitted[-1]["like_state"] != "like" and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert emitted[-1]["like_state"] == "like"

            # Dislike маршрутизируется в YandexMusicService, а не в SmtcBridge, и вызывает авто-скип next
            bus.media_action_requested.emit("dislike")
            deadline = time.monotonic() + 2.0
            while "next" not in bridge.sent_actions and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert bridge.sent_actions == ["next"]
            assert "dislike" not in bridge.sent_actions

            # Горячее обновление токена через bus.media_secrets_updated (без передачи токена в payload)
            with patch("modules.media.coordinator.load_secret", return_value=""):
                bus.media_secrets_updated.emit()
            assert ym_svc.is_available is False
            assert emitted[-1]["can_like"] is False
        finally:
            try:
                bus.media_state_changed.disconnect(_on_state)
            except Exception:
                pass
            coordinator.cleanup()
            ym_svc.cleanup()


@pytest.mark.unit
def test_media_settings_tab_yandex_token_password_and_anti_lost_update(qapp, tmp_path):
    cfg_file = tmp_path / "config.json"
    secrets_file = tmp_path / "secrets.dpapi"
    initial_cfg = AppConfig()
    initial_cfg.language = "en"
    initial_cfg.audio.panel_sound_volume = 42
    save_config(initial_cfg, cfg_file)

    tab = MediaSettingsTab(config=initial_cfg, config_path=cfg_file, secrets_path=secrets_file)
    received: list[dict] = []
    secrets_signals: list[bool] = []
    def _on_cfg(item):
        received.append(item)
    def _on_sec():
        secrets_signals.append(True)
    bus.media_config_updated.connect(_on_cfg)
    bus.media_secrets_updated.connect(_on_sec)

    try:
        assert tab.edt_yandex_token.echoMode() == QLineEdit.EchoMode.Password
        assert tab.edt_yandex_token.text() == ""
        assert tab.btn_delete_yandex_token.isEnabled() is False

        # Симулируем параллельное изменение другой секции на диске до нажатия Apply
        external_cfg = load_config(cfg_file)
        external_cfg.telemetry.poll_interval_ms = 2500
        save_config(external_cfg, cfg_file)

        tab.edt_yandex_token.setText("y0_new_token_abc")
        assert tab.is_dirty() is True
        assert tab.apply_changes() is True

        # Поле очищается (write-only), токен шифруется в DPAPI, а в config.json остаётся ""
        assert tab.edt_yandex_token.text() == ""
        assert tab.btn_delete_yandex_token.isEnabled() is True
        assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == "y0_new_token_abc"

        saved_cfg = load_config(cfg_file)
        assert saved_cfg.media.yandex_music_token == ""
        assert saved_cfg.audio.panel_sound_volume == 42
        assert saved_cfg.telemetry.poll_interval_ms == 2500
        assert received[-1]["yandex_music_token"] == ""
        assert len(secrets_signals) == 1

        # Удаление токена через UI
        tab._on_delete_yandex_token()
        assert tab.btn_delete_yandex_token.isEnabled() is False
        assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == ""
        assert len(secrets_signals) == 2
    finally:
        for sig, slot in (
            (bus.media_config_updated, _on_cfg),
            (bus.media_secrets_updated, _on_sec),
        ):
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        tab.deleteLater()
