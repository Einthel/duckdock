"""
Асинхронный адаптер Яндекс.Музыки на базе опциональной библиотеки yandex-music.
Выполняет поиск track_id, проверку и переключение like/dislike в QThreadPool
без блокировки GUI-потока и без попадания OAuth-токена в логи.
"""
from __future__ import annotations

from collections import OrderedDict
import logging
import re
import threading
from typing import Any, Literal, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

logger = logging.getLogger(__name__)

try:
    from yandex_music import Client as YandexMusicClient

    HAS_YANDEX_MUSIC = True
except ImportError:
    YandexMusicClient = None  # type: ignore[assignment, misc]
    HAS_YANDEX_MUSIC = False

MAX_TRACK_CACHE_SIZE = 256
DEFAULT_DEBOUNCE_MS = 300

LikeState = Literal["none", "like", "dislike"]

_YANDEX_MUSIC_MARKERS = (
    "ruyandexdesktopmusic",
    "yandexmusic",
    "яндексмузыка",
    "musicyandex",
    "yamusic",
)


def _normalize_app_identifier(value: str) -> str:
    text = (value or "").strip().lower()
    if text.endswith(".exe"):
        text = text[:-4]
    return re.sub(r"[\s._-]+", "", text)


def is_yandex_music_app(source_app: str, app_id: str = "") -> bool:
    """Определяет, принадлежит ли SMTC-сессия настольному клиенту Яндекс.Музыки."""
    for raw in (source_app, app_id):
        norm = _normalize_app_identifier(raw)
        if not norm:
            continue
        if any(marker in norm for marker in _YANDEX_MUSIC_MARKERS):
            return True
    return False


class _WorkerSignals(QObject):
    """Qt-сигналы для доставки результатов из QRunnable в GUI-поток."""

    resolved = Signal(str, str, str)
    action_done = Signal(str, str, str, str, bool)


class _ResolveTrackRunnable(QRunnable):
    """Фоновая задача определения track_id и статуса лайка."""

    def __init__(self, service: YandexMusicService, client: Any, title: str, artist: str) -> None:
        super().__init__()
        self._service = service
        self._client = client
        self._title = title
        self._artist = artist
        self.signals = _WorkerSignals()
        self.signals.resolved.connect(service._on_worker_resolved)

    def run(self) -> None:
        like_state = self._service._resolve_like_state_sync(
            self._client,
            self._title,
            self._artist,
        )
        self.signals.resolved.emit(self._title, self._artist, like_state)


class _TrackActionRunnable(QRunnable):
    """Фоновая задача выполнения like/dislike в API Яндекс.Музыки."""

    def __init__(
        self,
        service: YandexMusicService,
        client: Any,
        action: str,
        title: str,
        artist: str,
    ) -> None:
        super().__init__()
        self._service = service
        self._client = client
        self._action = action
        self._title = title
        self._artist = artist
        self.signals = _WorkerSignals()
        self.signals.action_done.connect(service._on_worker_action_done)

    def run(self) -> None:
        new_state, auto_skip = self._service._perform_action_sync(
            self._client,
            self._action,
            self._title,
            self._artist,
        )
        self.signals.action_done.emit(
            self._action,
            self._title,
            self._artist,
            new_state,
            auto_skip,
        )


class YandexMusicService(QObject):
    """Сервис интеграции с API Яндекс.Музыки (лайки, дизлайки, кэш, debounce)."""

    track_like_resolved = Signal(str, str, str)  # title, artist, like_state
    action_completed = Signal(str, str, str, str, bool)  # action, title, artist, like_state, auto_skip

    def __init__(
        self,
        token: str = "",
        debounce_ms: int = DEFAULT_DEBOUNCE_MS,
        thread_pool: Optional[QThreadPool] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._token: str = ""
        self._client: Any = None
        self._client_initialized: bool = False
        self._track_id_cache: OrderedDict[tuple[str, str], Optional[str]] = OrderedDict()
        self._liked_track_ids: set[str] = set()
        self._disliked_track_ids: set[str] = set()
        self._liked_ids_loaded: bool = False
        self._pending_track: Optional[tuple[str, str]] = None
        self._is_cleaned_up: bool = False
        self._thread_pool = thread_pool if thread_pool is not None else QThreadPool.globalInstance()

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(max(0, int(debounce_ms)))
        self._debounce_timer.timeout.connect(self._on_debounce_timeout)

        self.set_token(token)

    @staticmethod
    def is_yandex_music_app(source_app: str, app_id: str = "") -> bool:
        return is_yandex_music_app(source_app, app_id)

    @property
    def is_available(self) -> bool:
        """Возвращает True, если пакет установлен, токен задан и клиент создан."""
        return bool(
            not self._is_cleaned_up
            and HAS_YANDEX_MUSIC
            and self._token
            and self._client is not None
        )

    def set_token(self, token: str) -> None:
        """Обновляет OAuth-токен и сбрасывает кэш пользовательских лайков."""
        normalized = (token or "").strip()
        with self._lock:
            if normalized == self._token and (not normalized or self._client is not None):
                return
            self._token = normalized
            self._liked_track_ids.clear()
            self._disliked_track_ids.clear()
            self._liked_ids_loaded = False
            self._client_initialized = False

            if normalized and HAS_YANDEX_MUSIC and YandexMusicClient is not None:
                try:
                    self._client = YandexMusicClient(normalized)
                    logger.info("YandexMusicService: client initialized (token configured)")
                except Exception as exc:
                    logger.warning("YandexMusicService: failed to create client (%s)", type(exc).__name__)
                    self._client = None
            else:
                self._client = None
                if normalized and not HAS_YANDEX_MUSIC:
                    logger.warning("YandexMusicService: token configured, but yandex-music package is not installed")

    def request_track_status(self, title: str, artist: str) -> None:
        """Планирует отложенную проверку статуса лайка для трека (с debounce)."""
        if not self.is_available:
            return
        t_str = (title or "").strip()
        a_str = (artist or "").strip()
        if not t_str and not a_str:
            return
        self._pending_track = (t_str, a_str)
        self._debounce_timer.start()

    def perform_action(self, action: str, title: str, artist: str) -> None:
        """Запускает фоновое выполнение команды 'like' или 'dislike'."""
        if not self.is_available or action not in ("like", "dislike"):
            return
        t_str = (title or "").strip()
        a_str = (artist or "").strip()
        if not t_str and not a_str:
            return
        client = self._client
        if client is None:
            return
        logger.info("YandexMusicService: perform_action(%s) for %r - %r", action, artist, title)
        runnable = _TrackActionRunnable(self, client, action, t_str, a_str)
        self._thread_pool.start(runnable)

    def get_playlists_sync(self) -> list[Any]:
        """Задел под получение списка плейлистов пользователя."""
        client = self._client
        if not self.is_available or client is None:
            return []
        try:
            self._ensure_client_init_sync(client)
            if hasattr(client, "users_playlists_list"):
                return list(client.users_playlists_list() or [])
        except Exception as exc:
            logger.warning("YandexMusicService: playlists fetch error (%s)", type(exc).__name__)
        return []

    def _on_debounce_timeout(self) -> None:
        if not self.is_available or self._pending_track is None:
            return
        title, artist = self._pending_track
        cache_key = (title.lower(), artist.lower())
        with self._lock:
            if self._liked_ids_loaded and cache_key in self._track_id_cache:
                self._track_id_cache.move_to_end(cache_key)
                track_id = self._track_id_cache[cache_key]
                like_state = self._state_for_track_id_locked(track_id)
                self.track_like_resolved.emit(title, artist, like_state)
                return
            client = self._client

        if client is None:
            return
        runnable = _ResolveTrackRunnable(self, client, title, artist)
        self._thread_pool.start(runnable)

    def _on_worker_resolved(self, title: str, artist: str, like_state: str) -> None:
        if self._is_cleaned_up:
            return
        self.track_like_resolved.emit(title, artist, like_state)

    def _on_worker_action_done(
        self,
        action: str,
        title: str,
        artist: str,
        new_state: str,
        auto_skip: bool,
    ) -> None:
        if self._is_cleaned_up:
            return
        self.action_completed.emit(action, title, artist, new_state, auto_skip)

    def _ensure_client_init_sync(self, client: Any) -> None:
        with self._lock:
            if self._client_initialized:
                return
        if getattr(client, "me", None) is None and hasattr(client, "init"):
            client.init()
        with self._lock:
            self._client_initialized = True

    def _ensure_liked_ids_sync(self, client: Any) -> None:
        with self._lock:
            if self._liked_ids_loaded:
                return
        self._ensure_client_init_sync(client)
        likes_list = client.users_likes_tracks()
        items = getattr(likes_list, "tracks", None)
        if items is None and isinstance(likes_list, (list, tuple)):
            items = likes_list
        ids: set[str] = set()
        for item in items or []:
            raw_id = getattr(item, "id", None) or getattr(item, "track_id", None)
            if raw_id is not None:
                ids.add(str(raw_id))
        with self._lock:
            self._liked_track_ids = ids
            self._liked_ids_loaded = True

    def _resolve_track_id_sync(self, client: Any, title: str, artist: str) -> Optional[str]:
        cache_key = (title.strip().lower(), artist.strip().lower())
        with self._lock:
            if cache_key in self._track_id_cache:
                self._track_id_cache.move_to_end(cache_key)
                return self._track_id_cache[cache_key]

        self._ensure_client_init_sync(client)
        query = f"{artist.strip()} - {title.strip()}" if (artist.strip() and title.strip()) else (title.strip() or artist.strip())
        search_result = client.search(query, type_="track")
        tracks_block = getattr(search_result, "tracks", None)
        results = getattr(tracks_block, "results", None) or []
        track_id: Optional[str] = None
        if results:
            first = results[0]
            raw_id = getattr(first, "id", None) or getattr(first, "track_id", None)
            if raw_id is not None:
                track_id = str(raw_id)

        with self._lock:
            self._track_id_cache[cache_key] = track_id
            self._track_id_cache.move_to_end(cache_key)
            while len(self._track_id_cache) > MAX_TRACK_CACHE_SIZE:
                self._track_id_cache.popitem(last=False)
        return track_id

    def _state_for_track_id_locked(self, track_id: Optional[str]) -> LikeState:
        if not track_id:
            return "none"
        if track_id in self._liked_track_ids:
            return "like"
        if track_id in self._disliked_track_ids:
            return "dislike"
        return "none"

    def _resolve_like_state_sync(self, client: Any, title: str, artist: str) -> LikeState:
        try:
            self._ensure_liked_ids_sync(client)
            track_id = self._resolve_track_id_sync(client, title, artist)
        except Exception as exc:
            logger.warning("YandexMusicService: resolve track error (%s)", type(exc).__name__)
            return "none"
        with self._lock:
            return self._state_for_track_id_locked(track_id)

    def _perform_action_sync(
        self,
        client: Any,
        action: str,
        title: str,
        artist: str,
    ) -> tuple[LikeState, bool]:
        try:
            self._ensure_liked_ids_sync(client)
            track_id = self._resolve_track_id_sync(client, title, artist)
            if not track_id:
                return "none", False

            if action == "like":
                with self._lock:
                    currently_liked = track_id in self._liked_track_ids
                if currently_liked:
                    client.users_likes_tracks_remove(track_id)
                    with self._lock:
                        self._liked_track_ids.discard(track_id)
                    return "none", False
                client.users_likes_tracks_add(track_id)
                with self._lock:
                    self._liked_track_ids.add(track_id)
                    self._disliked_track_ids.discard(track_id)
                return "like", False

            if action == "dislike":
                client.users_dislikes_tracks_add(track_id)
                with self._lock:
                    self._liked_track_ids.discard(track_id)
                    self._disliked_track_ids.add(track_id)
                return "dislike", True
        except Exception as exc:
            logger.warning("YandexMusicService: action %s error (%s)", action, type(exc).__name__)
            return "none", False
        return "none", False

    def cleanup(self) -> None:
        """Останавливает таймер debounce и предотвращает дальнейшую эмиссию сигналов."""
        self._is_cleaned_up = True
        try:
            self._debounce_timer.stop()
        except Exception:
            pass
        self._pending_track = None


__all__ = [
    "HAS_YANDEX_MUSIC",
    "MAX_TRACK_CACHE_SIZE",
    "YandexMusicService",
    "is_yandex_music_app",
]
