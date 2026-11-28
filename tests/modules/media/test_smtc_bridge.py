"""
Unit-тесты для Pydantic-моделей media/models.py и SmtcBridge (media/smtc_bridge.py).
"""
import asyncio
import base64
from enum import IntEnum
import os
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QColor, QImage

from modules.media import smtc_bridge
from modules.media.models import MediaTrackState, SmtcSessionInfo
from modules.media.smtc_bridge import (
    MAX_THUMBNAIL_SIZE,
    THUMBNAIL_CACHE_LIMIT,
    SmtcBridge,
)


class _FakePlaybackStatus(IntEnum):
    CLOSED = 0
    OPENED = 1
    CHANGING = 2
    STOPPED = 3
    PLAYING = 4
    PAUSED = 5


def _make_png_bytes(width: int, height: int, color: str = "#336699") -> bytes:
    """Создаёт валидный PNG в памяти через QImage (без Pillow)."""
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    arr = QByteArray()
    buf = QBuffer(arr)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(arr)


def _make_fake_session(
    app_id: str,
    title: str = "Track",
    artist: str = "Artist",
    album: str = "Album",
    playing: bool = True,
    thumbnail_bytes: bytes | None = None,
    process_id: int | None = None,
):
    session = MagicMock()
    session.source_app_user_model_id = app_id
    if process_id is not None:
        session.process_id = process_id
    else:
        del session.process_id

    status = _FakePlaybackStatus.PLAYING if playing else _FakePlaybackStatus.PAUSED
    session.get_playback_info.return_value = SimpleNamespace(playback_status=status)

    thumb_ref = None
    if thumbnail_bytes is not None:
        thumb_ref = MagicMock()
        stream = MagicMock()
        stream.size = len(thumbnail_bytes)
        stream.read_async = AsyncMock(
            return_value=SimpleNamespace(length=len(thumbnail_bytes), _raw=thumbnail_bytes)
        )
        thumb_ref.open_read_async = AsyncMock(return_value=stream)

    props = SimpleNamespace(
        title=title,
        artist=artist,
        album_title=album,
        thumbnail=thumb_ref,
    )
    session.try_get_media_properties_async = AsyncMock(return_value=props)
    session.try_toggle_play_pause_async = AsyncMock(return_value=True)
    session.try_skip_next_async = AsyncMock(return_value=True)
    session.try_skip_previous_async = AsyncMock(return_value=True)

    session.add_media_properties_changed.return_value = 101
    session.add_playback_info_changed.return_value = 102
    return session


def _wait_until(predicate, timeout: float = 2.0, qapp=None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if qapp is not None:
            qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    if qapp is not None:
        qapp.processEvents()
    return predicate()


@pytest.mark.unit
def test_models_defaults_and_validation():
    """Проверка Pydantic v2 моделей MediaTrackState и SmtcSessionInfo."""
    track = MediaTrackState()
    assert track.title == ""
    assert track.source_kind == "smtc"
    assert track.is_playing is False
    assert track.thumbnail_b64 is None

    session = SmtcSessionInfo(
        session_id="Spotify.exe",
        app_id="Spotify.exe",
        display_name="Spotify",
        is_playing=True,
        is_current=True,
    )
    assert session.display_name == "Spotify"
    assert session.is_current is True


@pytest.mark.unit
def test_has_winrt_false_fallback(qapp):
    """При HAS_WINRT=False все публичные методы SmtcBridge работают как безопасный no-op."""
    with patch.object(smtc_bridge, "HAS_WINRT", False):
        bridge = SmtcBridge()
        bridge.start()
        assert bridge._thread is None
        assert bridge.get_sessions() == []
        bridge.select_session("Spotify.exe")
        bridge.send_action("toggle_play")
        bridge.send_action("next")
        bridge.send_action("prev")
        bridge.cleanup()


@pytest.mark.unit
def test_anti_echo_guard_filters_own_pid_children_and_markers(qapp):
    """Anti-Echo Guard отфильтровывает PID процесса, дочерние процессы и маркеры DuckDock."""
    bridge = SmtcBridge()
    own_pid = os.getpid()
    fake_child = MagicMock()
    fake_child.pid = 99999
    fake_child.name.return_value = "QtWebEngineProcess.exe"

    fake_proc = MagicMock()
    fake_proc.name.return_value = "python.exe"
    fake_proc.children.return_value = [fake_child]

    with patch("modules.media.smtc_bridge.psutil.Process", return_value=fake_proc):
        own_pids, own_names = bridge._get_own_process_tree()

    assert own_pid in own_pids
    assert 99999 in own_pids
    assert "qtwebengineprocess.exe" in own_names

    # 1. Фильтрация по PID текущего процесса и дочернего процесса
    assert bridge._is_echo_session(
        _make_fake_session("SomePlayer.exe", process_id=own_pid), own_pids, own_names
    )
    assert bridge._is_echo_session(
        _make_fake_session("SomePlayer.exe", process_id=99999), own_pids, own_names
    )

    # 2. Фильтрация по SourceAppUserModelId
    for echo_id in (
        "DuckDock",
        "DuckDock.exe",
        "python.exe",
        "QtWebEngineProcess.exe",
        "Python",
    ):
        assert bridge._is_echo_session(
            _make_fake_session(echo_id), own_pids, own_names
        )

    # 3. Внешние медиаплееры пропускаются
    assert not bridge._is_echo_session(
        _make_fake_session("Spotify.exe", process_id=12345), own_pids, own_names
    )
    assert not bridge._is_echo_session(
        _make_fake_session("chrome.exe", process_id=54321), own_pids, own_names
    )


@pytest.mark.unit
def test_thumbnail_resize_and_lru_cache(qapp):
    """Обложки сжимаются до <=128x128 px без Pillow и кэшируются с LRU-лимитом 32."""
    bridge = SmtcBridge()
    big_png = _make_png_bytes(320, 200)

    fake_reader_cls = MagicMock()
    fake_reader_cls.from_buffer.side_effect = lambda buf: SimpleNamespace(
        read_bytes=lambda out: out.__setitem__(slice(None), buf._raw)
    )
    fake_buffer_cls = MagicMock(side_effect=lambda sz: MagicMock())
    fake_stream_opts = SimpleNamespace(NONE=0)

    with (
        patch.object(smtc_bridge, "Buffer", fake_buffer_cls),
        patch.object(smtc_bridge, "DataReader", fake_reader_cls),
        patch.object(smtc_bridge, "InputStreamOptions", fake_stream_opts),
    ):
        async def run_cache_test():
            # Заполняем кэш 32 уникальными треками
            first_thumb_ref = _make_fake_session(
                "Spotify.exe", thumbnail_bytes=big_png
            ).try_get_media_properties_async.return_value.thumbnail

            b64 = await bridge._get_or_decode_thumbnail(
                ("Spotify.exe", "Track 0", "Artist 0"), first_thumb_ref
            )
            assert b64 is not None

            # Повторный запрос с тем же ключом берётся из кэша (open_read_async не вызывается повторно)
            call_count_before = first_thumb_ref.open_read_async.await_count
            b64_cached = await bridge._get_or_decode_thumbnail(
                ("Spotify.exe", "Track 0", "Artist 0"), first_thumb_ref
            )
            assert b64_cached == b64
            assert first_thumb_ref.open_read_async.await_count == call_count_before

            # Добавляем ещё 32 ключа (итого 33 -> первый должен вытесниться)
            for idx in range(1, THUMBNAIL_CACHE_LIMIT + 1):
                ref = _make_fake_session(
                    "Spotify.exe", thumbnail_bytes=_make_png_bytes(64, 64)
                ).try_get_media_properties_async.return_value.thumbnail
                await bridge._get_or_decode_thumbnail(
                    ("Spotify.exe", f"Track {idx}", f"Artist {idx}"), ref
                )

            return b64

        encoded = asyncio.run(run_cache_test())

    # Проверяем размер сжатого изображения <= 128x128
    decoded_img = QImage()
    assert decoded_img.loadFromData(base64.b64decode(encoded))
    assert decoded_img.width() <= MAX_THUMBNAIL_SIZE
    assert decoded_img.height() <= MAX_THUMBNAIL_SIZE
    assert decoded_img.width() == 128
    assert decoded_img.height() == 80  # Сохранена пропорция 320:200

    # Проверяем LRU-лимит 32 и вытеснение самого старого ключа
    assert len(bridge._thumbnail_cache) == THUMBNAIL_CACHE_LIMIT
    assert ("Spotify.exe", "Track 0", "Artist 0") not in bridge._thumbnail_cache
    assert (
        "Spotify.exe",
        f"Track {THUMBNAIL_CACHE_LIMIT}",
        f"Artist {THUMBNAIL_CACHE_LIMIT}",
    ) in bridge._thumbnail_cache


@pytest.mark.unit
def test_smtc_bridge_lifecycle_select_and_actions(qapp):
    """Проверка start(), фильтрации сессий, select_session(), send_action() и cleanup()."""
    spotify = _make_fake_session(
        "Spotify.exe",
        title="One More Time",
        artist="Daft Punk",
        album="Discovery",
        playing=True,
        process_id=10001,
    )
    chrome = _make_fake_session(
        "chrome.exe",
        title="Lo-Fi Beats",
        artist="ChilledCow",
        playing=False,
        process_id=10002,
    )
    echo_duck = _make_fake_session(
        "DuckDock",
        title="Echo",
        artist="Internal",
        playing=True,
        process_id=os.getpid(),
    )

    manager = MagicMock()
    manager.get_sessions.return_value = [echo_duck, spotify, chrome]
    manager.get_current_session.return_value = spotify
    manager.add_sessions_changed.return_value = 77

    fake_session_manager = MagicMock()
    fake_session_manager.request_async = AsyncMock(return_value=manager)

    emitted_states: list[MediaTrackState] = []
    emitted_sessions: list[list[SmtcSessionInfo]] = []

    with (
        patch.object(smtc_bridge, "HAS_WINRT", True),
        patch.object(smtc_bridge, "SessionManager", fake_session_manager),
        patch.object(smtc_bridge, "PlaybackStatus", _FakePlaybackStatus),
    ):
        bridge = SmtcBridge()
        bridge.state_updated.connect(emitted_states.append)
        bridge.sessions_updated.connect(emitted_sessions.append)

        bridge.start()
        assert bridge._thread is not None
        assert bridge._thread.is_alive()

        assert _wait_until(lambda: len(emitted_states) >= 1, qapp=qapp)

        # Echo-сессия DuckDock отфильтрована
        sessions = bridge.get_sessions()
        assert [s.session_id for s in sessions] == ["Spotify.exe", "chrome.exe"]
        assert sessions[0].is_current is True
        assert sessions[1].is_current is False

        assert emitted_states[-1].title == "One More Time"
        assert emitted_states[-1].artist == "Daft Punk"
        assert emitted_states[-1].source_app == "Spotify"
        assert emitted_states[-1].is_playing is True

        # Переключение на chrome.exe
        prev_count = len(emitted_states)
        bridge.select_session("chrome.exe")
        assert _wait_until(lambda: len(emitted_states) > prev_count, qapp=qapp)

        assert emitted_states[-1].title == "Lo-Fi Beats"
        assert emitted_states[-1].source_app == "chrome"
        assert emitted_states[-1].is_playing is False
        assert bridge.get_sessions()[1].is_current is True

        # Отправка невалидного действия безопасно игнорируется
        bridge.send_action("invalid")  # type: ignore[arg-type]

        # Отправка команд управления активной сессии (chrome)
        bridge.send_action("toggle_play")
        bridge.send_action("next")
        bridge.send_action("prev")
        assert _wait_until(
            lambda: chrome.try_toggle_play_pause_async.await_count == 1
            and chrome.try_skip_next_async.await_count == 1
            and chrome.try_skip_previous_async.await_count == 1
        )
        assert spotify.try_toggle_play_pause_async.await_count == 0

        # Сброс выбора на "auto" возвращает управление текущей системной сессии (spotify)
        prev_count = len(emitted_states)
        bridge.select_session("auto")
        assert _wait_until(lambda: len(emitted_states) > prev_count, qapp=qapp)
        assert emitted_states[-1].title == "One More Time"
        assert bridge.get_sessions()[0].is_current is True

        # Корректная остановка и отписка токенов менеджера и всех сессий
        thread_ref = bridge._thread
        bridge.cleanup()
        assert not thread_ref.is_alive()
        assert bridge.get_sessions() == []
        manager.remove_sessions_changed.assert_called_once_with(77)
        spotify.remove_media_properties_changed.assert_called_once_with(101)
        spotify.remove_playback_info_changed.assert_called_once_with(102)
        chrome.remove_media_properties_changed.assert_called_once_with(101)
        chrome.remove_playback_info_changed.assert_called_once_with(102)


@pytest.mark.unit
def test_smtc_bridge_duplicate_app_ids_and_session_removal(qapp):
    """Проверка дедупликации одинаковых app_id (app_id#1) и отписки при удалении сессии."""
    s1 = _make_fake_session("Spotify.exe", title="Track 1", process_id=20001)
    s2 = _make_fake_session("Spotify.exe", title="Track 2", process_id=20002)

    manager = MagicMock()
    manager.get_sessions.return_value = [s1, s2]
    manager.get_current_session.return_value = s1
    manager.add_sessions_changed.return_value = 88

    fake_session_manager = MagicMock()
    fake_session_manager.request_async = AsyncMock(return_value=manager)

    emitted_sessions: list[list[SmtcSessionInfo]] = []

    with (
        patch.object(smtc_bridge, "HAS_WINRT", True),
        patch.object(smtc_bridge, "SessionManager", fake_session_manager),
        patch.object(smtc_bridge, "PlaybackStatus", _FakePlaybackStatus),
    ):
        bridge = SmtcBridge()
        bridge.sessions_updated.connect(emitted_sessions.append)
        bridge.start()

        assert _wait_until(lambda: len(emitted_sessions) >= 1, qapp=qapp)
        sessions = bridge.get_sessions()
        assert [s.session_id for s in sessions] == ["Spotify.exe", "Spotify.exe#1"]

        # Удаляем вторую сессию и имитируем WinRT SessionsChanged
        manager.get_sessions.return_value = [s1]
        prev_len = len(emitted_sessions)
        bridge._on_sessions_changed(manager, None)
        assert _wait_until(lambda: len(emitted_sessions) > prev_len, qapp=qapp)

        assert [s.session_id for s in bridge.get_sessions()] == ["Spotify.exe"]
        s2.remove_media_properties_changed.assert_called_once_with(101)
        s2.remove_playback_info_changed.assert_called_once_with(102)

        bridge.cleanup()
        s1.remove_media_properties_changed.assert_called_once_with(101)
        s1.remove_playback_info_changed.assert_called_once_with(102)
