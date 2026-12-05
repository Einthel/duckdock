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
from core.secret_store import (
    YANDEX_MUSIC_TOKEN_KEY,
    load_secret,
    migrate_yandex_token_from_config,
)
from modules.media.models import MediaTrackState, SmtcSessionInfo
from modules.media.yandex_service import YandexMusicService, is_yandex_music_app

logger = logging.getLogger(__name__)


class MediaCoordinator(QObject):
    """Единая точка арбитража и маршрутизации медиа-источников."""

    def __init__(
        self,
        smtc_bridge: Any = None,
        embedded_action_handler: Optional[Callable[[str], None]] = None,
        yandex_service: Optional[YandexMusicService] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._smtc_bridge = smtc_bridge
        self._embedded_action_handler = embedded_action_handler
        self._owns_yandex_service = yandex_service is None
        if yandex_service is not None:
            self._yandex_service = yandex_service
        else:
            initial_token = ""
            try:
                initial_token = migrate_yandex_token_from_config()
            except Exception:
                initial_token = ""
            self._yandex_service = YandexMusicService(token=initial_token, parent=self)

        self._embedded_sources: dict[str, Callable[[str], None]] = {}
        self._embedded_names: dict[str, str] = {}
        self._embedded_states: dict[str, MediaTrackState] = {}
        self._last_embedded_sources_snapshot: Optional[tuple] = None
        self._active_embedded_source_id: Optional[str] = None
        self._last_embedded_source_id: Optional[str] = None
        self._embedded_state: Optional[MediaTrackState] = None
        self._smtc_state: Optional[MediaTrackState] = None
        self._sessions: list[SmtcSessionInfo] = []

        self._pinned_source: str = "auto"
        self._active_source: Optional[Literal["embedded", "smtc"]] = None
        self._last_emitted_key: Optional[tuple] = None
        self._last_yandex_track_key: Optional[tuple[str, str]] = None
        self._yandex_like_state: Literal["none", "like", "dislike"] = "none"
        self._yandex_like_resolved: bool = False
        self._is_connected = True

        bus.media_action_requested.connect(self._on_media_action_requested)
        bus.media_seek_requested.connect(self._on_media_seek_requested)
        bus.media_source_selected.connect(self.select_source)
        bus.media_secrets_updated.connect(self._on_media_secrets_updated)

        if self._smtc_bridge is not None:
            if hasattr(self._smtc_bridge, "state_updated"):
                self._smtc_bridge.state_updated.connect(self.update_smtc_state)
            if hasattr(self._smtc_bridge, "sessions_updated"):
                self._smtc_bridge.sessions_updated.connect(self.update_sessions)

        if self._yandex_service is not None:
            if hasattr(self._yandex_service, "track_like_resolved"):
                self._yandex_service.track_like_resolved.connect(self._on_yandex_like_resolved)
            if hasattr(self._yandex_service, "action_completed"):
                self._yandex_service.action_completed.connect(self._on_yandex_action_completed)

    @property
    def pinned_source(self) -> str:
        """Текущий закрепленный источник ('auto', 'embedded' или 'smtc:<session_id>')."""
        return self._pinned_source

    @property
    def active_source(self) -> Optional[Literal["embedded", "smtc"]]:
        """Текущий активный исполнитель ('embedded', 'smtc' или None)."""
        return self._active_source

    @property
    def active_embedded_source_id(self) -> Optional[str]:
        """Идентификатор активного или воспроизводящего встроенного веб-источника."""
        return self._resolve_embedded_source_id()

    def register_embedded_source(
        self,
        source_id: str,
        action_handler: Callable[[str], None],
        display_name: Optional[str] = None,
    ) -> None:
        """Регистрирует встроенный веб-источник (youtube, youtube_music, twitch, web:<id>)."""
        sid = source_id.strip() if isinstance(source_id, str) else ""
        if not sid or not callable(action_handler):
            return
        self._embedded_sources[sid] = action_handler
        if display_name and display_name.strip():
            self._embedded_names[sid] = display_name.strip()
        if self._last_embedded_source_id is None:
            self._last_embedded_source_id = sid
        self._emit_embedded_sources()

    def unregister_embedded_source(self, source_id: str) -> None:
        """Удаляет встроенный веб-источник из реестра и пересчитывает состояние."""
        sid = source_id.strip() if isinstance(source_id, str) else ""
        if not sid:
            return
        self._embedded_sources.pop(sid, None)
        self._embedded_names.pop(sid, None)
        removed_state = self._embedded_states.pop(sid, None)
        if self._active_embedded_source_id == sid:
            self._active_embedded_source_id = None
        if self._last_embedded_source_id == sid:
            self._last_embedded_source_id = next(iter(self._embedded_sources), None)
        if not self._embedded_states:
            self._embedded_state = None
        else:
            resolved_id = self._resolve_embedded_source_id()
            self._embedded_state = self._embedded_states.get(resolved_id) if resolved_id else None
        self._emit_embedded_sources()
        if removed_state is not None:
            self._evaluate_and_emit()

    def get_embedded_sources_info(self) -> list[dict]:
        """Возвращает список зарегистрированных встроенных веб-источников и их статус."""
        items: list[dict] = []
        for sid in self._embedded_sources:
            st = self._embedded_states.get(sid)
            name = (
                self._embedded_names.get(sid)
                or (st.source_app if st and st.source_app else "")
                or sid
            )
            items.append(
                {
                    "id": sid,
                    "source_id": f"embedded:{sid}",
                    "name": name,
                    "is_playing": bool(st and st.is_playing),
                    "title": st.title if st else "",
                }
            )
        return items

    def _emit_embedded_sources(self, force: bool = False) -> None:
        info = self.get_embedded_sources_info()
        snap = tuple((it["id"], it["name"], it["is_playing"], it["title"]) for it in info)
        if not force and snap == self._last_embedded_sources_snapshot:
            return
        self._last_embedded_sources_snapshot = snap
        bus.embedded_sources_updated.emit(info)

    def set_active_embedded_source(self, source_id: Optional[str]) -> None:
        """Устанавливает текущий видимый/активный встроенный источник для команд на паузе."""
        if source_id is None:
            self._active_embedded_source_id = None
        else:
            sid = source_id.strip() if isinstance(source_id, str) else ""
            if not sid:
                return
            self._active_embedded_source_id = sid
            self._last_embedded_source_id = sid
        self._evaluate_and_emit()

    def update_embedded_state(
        self,
        state: dict,
        source_id: Optional[str] = None,
    ) -> None:
        """Обновляет снимок состояния встроенного веб-плеера и выполняет арбитраж."""
        if not isinstance(state, dict):
            return
        sid = source_id.strip() if isinstance(source_id, str) and source_id.strip() else ""
        if not sid:
            raw_mid = state.get("module_id")
            if isinstance(raw_mid, str) and raw_mid.strip():
                sid = raw_mid.strip()
        if not sid:
            sid = self._active_embedded_source_id or self._last_embedded_source_id or "embedded"

        track_state = MediaTrackState(
            title=str(state.get("title", "")),
            artist=str(state.get("artist", "")),
            album=str(state.get("album", "")),
            source_app=str(state.get("source_app") or "DuckDock"),
            source_kind="embedded",
            is_playing=bool(state.get("is_playing", False)),
            thumbnail_b64=state.get("thumbnail_b64"),
            position_ms=int(state.get("position_ms", 0) or 0),
            duration_ms=int(state.get("duration_ms", 0) or 0),
            shuffle_active=state.get("shuffle_active"),
            repeat_mode=state.get("repeat_mode", "none"),
            like_state=state.get("like_state", "none"),
            can_seek=bool(state.get("can_seek", False)),
            can_shuffle=bool(state.get("can_shuffle", False)),
            can_repeat=bool(state.get("can_repeat", False)),
            can_like=bool(state.get("can_like", False)),
        )
        self._embedded_states[sid] = track_state
        self._embedded_state = track_state
        if track_state.is_playing or self._last_embedded_source_id is None:
            self._last_embedded_source_id = sid
        self._emit_embedded_sources()
        self._evaluate_and_emit()

    def update_smtc_state(self, state: Optional[MediaTrackState]) -> None:
        """Обновляет снимок состояния системного SMTC-моста и выполняет арбитраж."""
        if state is None:
            self._smtc_state = None
            self._last_yandex_track_key = None
            self._yandex_like_state = "none"
            self._yandex_like_resolved = False
        else:
            if isinstance(state, MediaTrackState):
                self._smtc_state = state
            else:
                self._smtc_state = MediaTrackState.model_validate(state)
            self._sync_yandex_track_status()
        self._evaluate_and_emit()

    def _is_yandex_active_for_smtc(self) -> bool:
        return bool(
            self._smtc_state is not None
            and self._yandex_service is not None
            and self._yandex_service.is_available
            and is_yandex_music_app(self._smtc_state.source_app)
        )

    def _sync_yandex_track_status(self) -> None:
        if not self._is_yandex_active_for_smtc() or self._smtc_state is None:
            self._last_yandex_track_key = None
            self._yandex_like_state = "none"
            self._yandex_like_resolved = False
            return
        track_key = (self._smtc_state.title.strip(), self._smtc_state.artist.strip())
        if track_key != self._last_yandex_track_key:
            self._last_yandex_track_key = track_key
            self._yandex_like_state = "none"
            self._yandex_like_resolved = False
            self._yandex_service.request_track_status(
                self._smtc_state.title,
                self._smtc_state.artist,
            )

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
        elif normalized.startswith("embedded:"):
            emb_id = normalized[len("embedded:"):]
            self._pinned_source = normalized
            if emb_id:
                self._active_embedded_source_id = emb_id
                self._last_embedded_source_id = emb_id
        elif normalized.startswith("smtc:"):
            session_id = normalized[len("smtc:"):]
            self._pinned_source = normalized
            if self._smtc_bridge is not None:
                self._smtc_bridge.select_session(session_id)
        else:
            logger.warning("MediaCoordinator: неизвестный source_id %r", source_id)
            return

        self._evaluate_and_emit()

    def _resolve_embedded_source_id(self) -> Optional[str]:
        """
        Выбирает активный встроенный источник:
        1) Воспроизводящий (is_playing=True) с приоритетом активного/последнего;
        2) На паузе — текущий видимый/активный или последний активный WebAppView.
        """
        if self._pinned_source.startswith("embedded:"):
            pinned_id = self._pinned_source[len("embedded:"):]
            if pinned_id in self._embedded_states or pinned_id in self._embedded_sources:
                return pinned_id

        for candidate in (self._active_embedded_source_id, self._last_embedded_source_id):
            if candidate and candidate in self._embedded_states and self._embedded_states[candidate].is_playing:
                return candidate

        for sid, st in self._embedded_states.items():
            if st.is_playing:
                return sid

        for candidate in (self._active_embedded_source_id, self._last_embedded_source_id):
            if candidate and (candidate in self._embedded_states or candidate in self._embedded_sources):
                return candidate

        if self._embedded_states:
            return next(iter(self._embedded_states))
        if self._embedded_sources:
            return next(iter(self._embedded_sources))
        return None

    def _get_resolved_embedded_state(self) -> tuple[Optional[str], Optional[MediaTrackState]]:
        emb_id = self._resolve_embedded_source_id()
        if emb_id is not None and emb_id in self._embedded_states:
            return emb_id, self._embedded_states[emb_id]
        return emb_id, self._embedded_state

    def _resolve_active_source(self) -> Optional[Literal["embedded", "smtc"]]:
        """Определяет активный источник по правилам приоритета."""
        if self._pinned_source == "embedded" or self._pinned_source.startswith("embedded:"):
            return "embedded"
        if self._pinned_source.startswith("smtc:"):
            return "smtc"

        _, resolved_emb_state = self._get_resolved_embedded_state()
        emb_playing = bool(resolved_emb_state and resolved_emb_state.is_playing)
        smtc_playing = bool(self._smtc_state and self._smtc_state.is_playing)

        if emb_playing:
            return "embedded"
        if smtc_playing:
            return "smtc"

        if self._active_source == "embedded" and resolved_emb_state is not None:
            return "embedded"
        if self._active_source == "smtc" and self._smtc_state is not None:
            return "smtc"

        if resolved_emb_state is not None:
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
        module_id: Optional[str] = None
        if resolved == "embedded":
            module_id, state = self._get_resolved_embedded_state()
        elif resolved == "smtc":
            state = self._smtc_state
            if state is not None and self._is_yandex_active_for_smtc():
                effective_like_state = (
                    self._yandex_like_state if self._yandex_like_resolved else state.like_state
                )
                state = state.model_copy(
                    update={
                        "can_like": True,
                        "like_state": effective_like_state,
                    }
                )

        if state is None:
            return

        diff_key = (
            state.title,
            state.artist,
            state.is_playing,
            state.source_kind,
            state.source_app,
            module_id,
            state.thumbnail_b64,
            state.position_ms,
            state.duration_ms,
            state.shuffle_active,
            state.repeat_mode,
            state.like_state,
            state.can_seek,
            state.can_shuffle,
            state.can_repeat,
            state.can_like,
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
            "module_id": module_id,
            "thumbnail_b64": state.thumbnail_b64,
            "album": state.album,
            "position_ms": state.position_ms,
            "duration_ms": state.duration_ms,
            "shuffle_active": state.shuffle_active,
            "repeat_mode": state.repeat_mode,
            "like_state": state.like_state,
            "can_seek": state.can_seek,
            "can_shuffle": state.can_shuffle,
            "can_repeat": state.can_repeat,
            "can_like": state.can_like,
        }
        bus.media_state_changed.emit(payload)

    def _on_media_action_requested(self, action: str) -> None:
        """Эксклюзивно маршрутизирует команду управления одному активному исполнителю."""
        target = self._resolve_active_source()
        if target is None:
            if self._embedded_sources or self._embedded_action_handler is not None:
                target = "embedded"
            elif self._smtc_bridge is not None:
                target = "smtc"

        if action in ("like", "dislike"):
            if target == "smtc" and self._is_yandex_active_for_smtc() and self._smtc_state is not None:
                self._yandex_service.perform_action(
                    action,
                    self._smtc_state.title,
                    self._smtc_state.artist,
                )
            return

        if target == "embedded":
            emb_id = self._resolve_embedded_source_id()
            handler = self._embedded_sources.get(emb_id) if emb_id else None
            if handler is None:
                handler = self._embedded_action_handler
            if handler is not None:
                handler(action)
        elif target == "smtc":
            if self._smtc_bridge is not None:
                self._smtc_bridge.send_action(action)

    def _on_media_secrets_updated(self) -> None:
        """Перезагружает OAuth-токен Яндекс.Музыки из защищённого DPAPI-хранилища."""
        if self._yandex_service is None:
            return
        try:
            token = load_secret(YANDEX_MUSIC_TOKEN_KEY)
        except Exception:
            token = ""
        self._yandex_service.set_token(token)
        self._last_yandex_track_key = None
        self._sync_yandex_track_status()
        self._evaluate_and_emit()

    def _on_yandex_like_resolved(self, title: str, artist: str, like_state: str) -> None:
        if self._smtc_state is None:
            return
        if (self._smtc_state.title.strip(), self._smtc_state.artist.strip()) == (
            title.strip(),
            artist.strip(),
        ):
            if like_state in ("none", "like", "dislike"):
                self._yandex_like_state = like_state  # type: ignore[assignment]
                self._yandex_like_resolved = True
            self._evaluate_and_emit()

    def _on_yandex_action_completed(
        self,
        _action: str,
        title: str,
        artist: str,
        new_state: str,
        auto_skip: bool,
    ) -> None:
        if self._smtc_state is not None and (
            self._smtc_state.title.strip(),
            self._smtc_state.artist.strip(),
        ) == (title.strip(), artist.strip()):
            if new_state in ("none", "like", "dislike"):
                self._yandex_like_state = new_state  # type: ignore[assignment]
                self._yandex_like_resolved = True
            self._evaluate_and_emit()
        if auto_skip and self._smtc_bridge is not None:
            self._smtc_bridge.send_action("next")

    def _on_media_seek_requested(self, position_ms: int) -> None:
        """Маршрутизирует команду перемотки (seek) активному SMTC-источнику."""
        target = self._resolve_active_source()
        if target is None and self._smtc_bridge is not None and self._embedded_action_handler is None:
            target = "smtc"
        if target == "smtc" and self._smtc_bridge is not None and hasattr(self._smtc_bridge, "seek"):
            self._smtc_bridge.seek(position_ms)

    def cleanup(self) -> None:
        """Отписывается от всех сигналов EventBus и SmtcBridge."""
        if not self._is_connected:
            return
        self._is_connected = False

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.media_action_requested, self._on_media_action_requested),
                (bus.media_seek_requested, self._on_media_seek_requested),
                (bus.media_source_selected, self.select_source),
                (bus.media_secrets_updated, self._on_media_secrets_updated),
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

            if self._yandex_service is not None:
                if hasattr(self._yandex_service, "track_like_resolved"):
                    try:
                        self._yandex_service.track_like_resolved.disconnect(self._on_yandex_like_resolved)
                    except Exception:
                        pass
                if hasattr(self._yandex_service, "action_completed"):
                    try:
                        self._yandex_service.action_completed.disconnect(self._on_yandex_action_completed)
                    except Exception:
                        pass
                if self._owns_yandex_service and hasattr(self._yandex_service, "cleanup"):
                    try:
                        self._yandex_service.cleanup()
                    except Exception:
                        pass


__all__ = ["MediaCoordinator"]
