"""
Unit-тесты для MediaCoordinator (арбитраж embedded vs smtc, дифф-эмиссия, маршрутизация и cleanup).
"""
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject, Signal

from core.event_bus import bus
from modules.media.coordinator import MediaCoordinator
from modules.media.models import MediaTrackState, SmtcSessionInfo


class FakeSmtcBridge(QObject):
    """Заглушка SmtcBridge с реальными Qt-сигналами для тестирования MediaCoordinator."""

    state_updated = Signal(object)
    sessions_updated = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_sessions: list[str] = []
        self.sent_actions: list[str] = []

    def select_session(self, session_id: str) -> None:
        self.selected_sessions.append(session_id)

    def send_action(self, action: str) -> None:
        self.sent_actions.append(action)


@pytest.mark.unit
def test_coordinator_arbitration_priority_and_pause_stickiness(qapp):
    """Проверка приоритета embedded над smtc при одновременной игре и сохранения активного источника на паузе."""
    bridge = FakeSmtcBridge()
    coordinator = MediaCoordinator(smtc_bridge=bridge, embedded_action_handler=MagicMock())
    emitted: list[dict] = []
    def _on_state(item):
        emitted.append(item)

    bus.media_state_changed.connect(_on_state)

    try:
        # 1. Только SMTC играет -> активен smtc
        coordinator.update_smtc_state(
            MediaTrackState(
                title="Track A",
                artist="Spotify Artist",
                source_app="Spotify",
                source_kind="smtc",
                is_playing=True,
            )
        )
        assert coordinator.active_source == "smtc"
        assert len(emitted) == 1
        assert emitted[-1]["title"] == "Track A"
        assert emitted[-1]["source_kind"] == "smtc"
        assert emitted[-1]["source_app"] == "Spotify"

        # 2. Одновременно начинает играть embedded -> приоритет у embedded
        coordinator.update_embedded_state(
            {"title": "Video B", "artist": "YT Channel", "is_playing": True}
        )
        assert coordinator.active_source == "embedded"
        assert emitted[-1]["title"] == "Video B"
        assert emitted[-1]["source_kind"] == "embedded"
        assert emitted[-1]["source_app"] == "DuckDock"

        # 3. Embedded встаёт на паузу, пока SMTC всё ещё играет -> переключение на smtc
        coordinator.update_embedded_state(
            {"title": "Video B", "artist": "YT Channel", "is_playing": False}
        )
        assert coordinator.active_source == "smtc"
        assert emitted[-1]["title"] == "Track A"

        # 4. Оба на паузе -> сохраняется последний активный источник (smtc)
        coordinator.update_smtc_state(
            MediaTrackState(
                title="Track A",
                artist="Spotify Artist",
                source_app="Spotify",
                source_kind="smtc",
                is_playing=False,
            )
        )
        assert coordinator.active_source == "smtc"
        assert emitted[-1]["is_playing"] is False
    finally:
        try:
            bus.media_state_changed.disconnect(_on_state)
        except Exception:
            pass
        coordinator.cleanup()


@pytest.mark.unit
def test_coordinator_diff_emission_suppresses_duplicates(qapp):
    """Первый снимок всегда эмитится, идентичные повторы подавляются."""
    coordinator = MediaCoordinator(smtc_bridge=FakeSmtcBridge(), embedded_action_handler=MagicMock())
    emitted: list[dict] = []
    def _on_state(item):
        emitted.append(item)

    bus.media_state_changed.connect(_on_state)

    try:
        state = {"title": "One More Time", "artist": "Daft Punk", "is_playing": True}
        coordinator.update_embedded_state(state)
        coordinator.update_embedded_state(dict(state))
        coordinator.update_embedded_state(dict(state))

        assert len(emitted) == 1
        assert emitted[0]["title"] == "One More Time"
        assert emitted[0]["artist"] == "Daft Punk"
        assert emitted[0]["is_playing"] is True

        # Изменение значимого поля вызывает новую эмиссию
        coordinator.update_embedded_state(
            {"title": "One More Time", "artist": "Daft Punk", "is_playing": False}
        )
        assert len(emitted) == 2
        assert emitted[1]["is_playing"] is False
    finally:
        try:
            bus.media_state_changed.disconnect(_on_state)
        except Exception:
            pass
        coordinator.cleanup()


@pytest.mark.unit
def test_coordinator_pinned_source_and_exclusive_action_routing(qapp):
    """Команды media_action_requested маршрутизируются строго одному активному исполнителю."""
    bridge = FakeSmtcBridge()
    embedded_calls: list[str] = []
    coordinator = MediaCoordinator(
        smtc_bridge=bridge,
        embedded_action_handler=embedded_calls.append,
    )
    sessions_events: list[list] = []
    def _on_sessions(items):
        sessions_events.append(items)

    bus.media_sessions_updated.connect(_on_sessions)

    try:
        # Оба источника имеют состояние, оба на паузе, embedded активен по умолчанию
        coordinator.update_embedded_state({"title": "Emb", "artist": "A", "is_playing": False})
        coordinator.update_smtc_state(
            MediaTrackState(title="Smtc", artist="B", source_app="Spotify", source_kind="smtc", is_playing=True)
        )
        # SMTC играет -> активен smtc
        bus.media_action_requested.emit("toggle_play")
        assert bridge.sent_actions == ["toggle_play"]
        assert embedded_calls == []

        # Пользователь принудительно выбирает embedded через EventBus
        bus.media_source_selected.emit("embedded")
        assert coordinator.pinned_source == "embedded"
        assert coordinator.active_source == "embedded"

        bus.media_action_requested.emit("next")
        assert embedded_calls == ["next"]
        assert bridge.sent_actions == ["toggle_play"]  # SMTC не получил "next"

        # Пользователь выбирает конкретную SMTC-сессию
        bus.media_source_selected.emit("smtc:spotify_42")
        assert coordinator.pinned_source == "smtc:spotify_42"
        assert bridge.selected_sessions[-1] == "spotify_42"
        assert coordinator.active_source == "smtc"

        bus.media_action_requested.emit("prev")
        assert bridge.sent_actions == ["toggle_play", "prev"]
        assert embedded_calls == ["next"]

        # Сброс на auto
        bus.media_source_selected.emit("auto")
        assert coordinator.pinned_source == "auto"
        assert bridge.selected_sessions[-1] == "auto"

        # Проброс списка сессий в EventBus
        session = SmtcSessionInfo(
            session_id="spotify_42",
            app_id="Spotify.exe",
            display_name="Spotify",
            is_playing=True,
            is_current=True,
        )
        bridge.sessions_updated.emit([session])
        assert len(sessions_events) == 1
        assert sessions_events[0][0].session_id == "spotify_42"
    finally:
        try:
            bus.media_sessions_updated.disconnect(_on_sessions)
        except Exception:
            pass
        coordinator.cleanup()


@pytest.mark.unit
def test_coordinator_cleanup_disconnects_all_signals(qapp):
    """После cleanup() координатор больше не реагирует на EventBus и SmtcBridge."""
    bridge = FakeSmtcBridge()
    embedded_calls: list[str] = []
    coordinator = MediaCoordinator(
        smtc_bridge=bridge,
        embedded_action_handler=embedded_calls.append,
    )
    emitted: list[dict] = []
    sessions_events: list[list] = []
    def _on_state(item):
        emitted.append(item)

    def _on_sessions(items):
        sessions_events.append(items)

    bus.media_state_changed.connect(_on_state)
    bus.media_sessions_updated.connect(_on_sessions)

    try:
        coordinator.cleanup()
        # Повторный вызов безопасен
        coordinator.cleanup()

        bus.media_source_selected.emit("embedded")
        assert coordinator.pinned_source == "auto"

        bus.media_action_requested.emit("toggle_play")
        assert embedded_calls == []
        assert bridge.sent_actions == []

        bridge.state_updated.emit(
            MediaTrackState(title="After Cleanup", artist="X", source_app="App", is_playing=True)
        )
        bridge.sessions_updated.emit([])
        assert emitted == []
        assert sessions_events == []
    finally:
        for sig, slot in (
            (bus.media_state_changed, _on_state),
            (bus.media_sessions_updated, _on_sessions),
        ):
            try:
                sig.disconnect(slot)
            except Exception:
                pass
