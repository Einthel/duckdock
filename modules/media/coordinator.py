"""
Координатор источников медиа (MediaCoordinator) для Universal Media & SMTC Hub.
Выполняет арбитраж между встроенным веб-плеером (embedded) и системным WinRT SMTC,
дифф-эмиссию состояния в EventBus и эксклюзивную маршрутизацию команд управления.
"""
import logging
from typing import Any, Callable, Literal, Optional
import warnings

from PySide6.QtCore import QObject

from core.event_bus import bus
from modules.media.models import MediaTrackState, SmtcSessionInfo

logger = logging.getLogger(__name__)


class MediaCoordinator(QObject):
    """Единая точка арбитража и маршрутизации медиа-источников."""

    def __init__(
        self,
        smtc_bridge: Any = None,
        embedded_action_handler: Optional[Callable[[str], None]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._smtc_bridge = smtc_bridge
        self._embedded_action_handler = embedded_action_handler

        self._embedded_state: Optional[MediaTrackState] = None
        self._smtc_state: Optional[MediaTrackState] = None
        self._sessions: list[SmtcSessionInfo] = []

        self._pinned_source: str = "auto"
        self._active_source: Optional[Literal["embedded", "smtc"]] = None
        self._last_emitted_key: Optional[tuple[str, str, bool, str, str, Optional[str]]] = None
        self._is_connected = True

        bus.media_action_requested.connect(self._on_media_action_requested)
        bus.media_source_selected.connect(self.select_source)

        if self._smtc_bridge is not None:
            if hasattr(self._smtc_bridge, "state_updated"):
                self._smtc_bridge.state_updated.connect(self.update_smtc_state)
            if hasattr(self._smtc_bridge, "sessions_updated"):
                self._smtc_bridge.sessions_updated.connect(self.update_sessions)

    @property
    def pinned_source(self) -> str:
        """Текущий закрепленный источник ('auto', 'embedded' или 'smtc:<session_id>')."""
        return self._pinned_source

    @property
    def active_source(self) -> Optional[Literal["embedded", "smtc"]]:
        """Текущий активный исполнитель ('embedded', 'smtc' или None)."""
        return self._active_source

    def update_embedded_state(self, state: dict) -> None:
        """Обновляет снимок состояния встроенного веб-плеера и выполняет арбитраж."""
        if not isinstance(state, dict):
            return
        self._embedded_state = MediaTrackState(
            title=str(state.get("title", "")),
            artist=str(state.get("artist", "")),
            album=str(state.get("album", "")),
            source_app=str(state.get("source_app") or "DuckDock"),
            source_kind="embedded",
            is_playing=bool(state.get("is_playing", False)),
            thumbnail_b64=state.get("thumbnail_b64"),
        )
        self._evaluate_and_emit()

    def update_smtc_state(self, state: Optional[MediaTrackState]) -> None:
        """Обновляет снимок состояния системного SMTC-моста и выполняет арбитраж."""
        if state is None:
            self._smtc_state = None
        elif isinstance(state, MediaTrackState):
            self._smtc_state = state
        else:
            self._smtc_state = MediaTrackState.model_validate(state)
        self._evaluate_and_emit()

    def update_sessions(self, sessions: list[SmtcSessionInfo]) -> None:
        """Обновляет список активных SMTC-сессий и транслирует его в EventBus."""
        self._sessions = list(sessions) if sessions else []
        bus.media_sessions_updated.emit(list(self._sessions))

    def select_source(self, source_id: str) -> None:
        """Переключает политику выбора источника ('auto', 'embedded', 'smtc:<session_id>')."""
        normalized = source_id.strip() if isinstance(source_id, str) else ""
        if not normalized:
            normalized = "auto"

        if normalized == "auto":
            self._pinned_source = "auto"
            if self._smtc_bridge is not None:
                self._smtc_bridge.select_session("auto")
        elif normalized == "embedded":
            self._pinned_source = "embedded"
        elif normalized.startswith("smtc:"):
            session_id = normalized[len("smtc:"):]
            self._pinned_source = normalized
            if self._smtc_bridge is not None:
                self._smtc_bridge.select_session(session_id)
        else:
            logger.warning("MediaCoordinator: неизвестный source_id %r", source_id)
            return

        self._evaluate_and_emit()

    def _resolve_active_source(self) -> Optional[Literal["embedded", "smtc"]]:
        """Определяет активный источник по правилам приоритета."""
        if self._pinned_source == "embedded":
            return "embedded"
        if self._pinned_source.startswith("smtc:"):
            return "smtc"

        emb_playing = bool(self._embedded_state and self._embedded_state.is_playing)
        smtc_playing = bool(self._smtc_state and self._smtc_state.is_playing)

        if emb_playing:
            return "embedded"
        if smtc_playing:
            return "smtc"

        if self._active_source == "embedded" and self._embedded_state is not None:
            return "embedded"
        if self._active_source == "smtc" and self._smtc_state is not None:
            return "smtc"

        if self._embedded_state is not None:
            return "embedded"
        if self._smtc_state is not None:
            return "smtc"
        return None

    def _evaluate_and_emit(self) -> None:
        """Пересчитывает активный источник и эмитит состояние только при диффе."""
        resolved = self._resolve_active_source()
        if resolved is not None:
            self._active_source = resolved

        state: Optional[MediaTrackState] = None
        if resolved == "embedded":
            state = self._embedded_state
        elif resolved == "smtc":
            state = self._smtc_state

        if state is None:
            return

        diff_key = (
            state.title,
            state.artist,
            state.is_playing,
            state.source_kind,
            state.source_app,
            state.thumbnail_b64,
        )
        if self._last_emitted_key is not None and diff_key == self._last_emitted_key:
            return

        self._last_emitted_key = diff_key
        payload = {
            "title": state.title,
            "artist": state.artist,
            "is_playing": state.is_playing,
            "source_app": state.source_app,
            "source_kind": state.source_kind,
            "thumbnail_b64": state.thumbnail_b64,
            "album": state.album,
        }
        bus.media_state_changed.emit(payload)

    def _on_media_action_requested(self, action: str) -> None:
        """Эксклюзивно маршрутизирует команду управления одному активному исполнителю."""
        target = self._resolve_active_source()
        if target is None:
            if self._embedded_action_handler is not None:
                target = "embedded"
            elif self._smtc_bridge is not None:
                target = "smtc"

        if target == "embedded":
            if self._embedded_action_handler is not None:
                self._embedded_action_handler(action)
        elif target == "smtc":
            if self._smtc_bridge is not None:
                self._smtc_bridge.send_action(action)

    def cleanup(self) -> None:
        """Отписывается от всех сигналов EventBus и SmtcBridge."""
        if not self._is_connected:
            return
        self._is_connected = False

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.media_action_requested, self._on_media_action_requested),
                (bus.media_source_selected, self.select_source),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

            if self._smtc_bridge is not None:
                if hasattr(self._smtc_bridge, "state_updated"):
                    try:
                        self._smtc_bridge.state_updated.disconnect(self.update_smtc_state)
                    except Exception:
                        pass
                if hasattr(self._smtc_bridge, "sessions_updated"):
                    try:
                        self._smtc_bridge.sessions_updated.disconnect(self.update_sessions)
                    except Exception:
                        pass


__all__ = ["MediaCoordinator"]
