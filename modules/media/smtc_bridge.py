"""
Асинхронный мост к Windows System Media Transport Controls (WinRT SMTC).
Работает в выделенном фоновом потоке с собственным asyncio event loop
и доставляет обновления в GUI-поток через Qt-сигналы (QueuedConnection).
"""
import asyncio
import base64
from collections import OrderedDict
import datetime
import logging
import os
import threading
import time
from typing import Any, Literal, Optional

import psutil
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt, Signal
from PySide6.QtGui import QImage

from modules.media.models import MediaTrackState, SmtcSessionInfo

logger = logging.getLogger(__name__)

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    from winrt.windows.storage.streams import (
        Buffer,
        DataReader,
        InputStreamOptions,
    )

    HAS_WINRT = True
except ImportError:
    SessionManager = None
    PlaybackStatus = None
    Buffer = None
    DataReader = None
    InputStreamOptions = None
    HAS_WINRT = False

try:
    from winrt.windows.media import MediaPlaybackAutoRepeatMode
except ImportError:
    MediaPlaybackAutoRepeatMode = None


ECHO_APP_MARKERS: tuple[str, ...] = (
    "duckdock",
    "qtwebengineprocess",
    "python.exe",
    "pythonw.exe",
)
MAX_THUMBNAIL_SIZE = 512
THUMBNAIL_CACHE_LIMIT = 32
WINRT_CALL_TIMEOUT = 2.0
VALID_ACTIONS: tuple[str, ...] = (
    "toggle_play",
    "next",
    "prev",
    "toggle_shuffle",
    "cycle_repeat",
)


class SmtcBridge(QObject):
    """Мост к системным медиа-сессиям Windows SMTC с Anti-Echo защитой и LRU-кэшем обложек."""

    state_updated = Signal(object)   # MediaTrackState
    sessions_updated = Signal(list)  # list[SmtcSessionInfo]

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._manager: Any = None
        self._manager_token: Any = None
        self._session_tokens: dict[str, tuple[Any, Any, Any, Any]] = {}
        self._session_objects: dict[str, Any] = {}

        self._sessions_lock = threading.Lock()
        self._winrt_lock = threading.Lock()
        self._sessions: list[SmtcSessionInfo] = []
        self._selected_session_id: Optional[str] = None
        self._active_session_id: Optional[str] = None

        self._thumbnail_cache: OrderedDict[tuple[str, str, str], str] = OrderedDict()
        self._process_tree_cache: Optional[tuple[set[int], set[str]]] = None
        self._process_tree_cache_ts: float = 0.0
        self._started = False
        self._loop_ready = threading.Event()

    def start(self) -> None:
        """Запускает фоновый поток SMTC-наблюдателя. No-op при HAS_WINRT=False."""
        if not HAS_WINRT:
            logger.debug("SmtcBridge.start(): WinRT недоступен, работаем в режиме no-op.")
            return
        if self._started or (self._thread is not None and self._thread.is_alive()):
            return

        self._started = True
        self._loop_ready.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="SmtcBridgeThread",
            daemon=True,
        )
        self._thread.start()
        self._loop_ready.wait(timeout=1.0)

    def get_sessions(self) -> list[SmtcSessionInfo]:
        """Возвращает потокобезопасный снимок списка активных SMTC-сессий."""
        if not HAS_WINRT:
            return []
        with self._sessions_lock:
            return list(self._sessions)

    def select_session(self, session_id: str) -> None:
        """Выбирает конкретную SMTC-сессию ('auto' или '' сбрасывает на автовыбор)."""
        if not HAS_WINRT:
            return
        normalized = session_id.strip() if session_id else ""
        with self._sessions_lock:
            self._selected_session_id = None if normalized in ("", "auto") else normalized
        self._schedule_coro(self._refresh_sessions_and_state())

    def send_action(
        self,
        action: Literal["toggle_play", "next", "prev", "toggle_shuffle", "cycle_repeat"],
    ) -> None:
        """Отправляет команду управления воспроизведением активной SMTC-сессии."""
        if not HAS_WINRT:
            return
        if action not in VALID_ACTIONS:
            logger.warning("SmtcBridge: неизвестное действие %r", action)
            return
        self._schedule_coro(self._async_send_action(action))

    def seek(self, position_ms: int) -> None:
        """Перематывает активную SMTC-сессию на указанную позицию (в миллисекундах)."""
        if not HAS_WINRT:
            return
        pos = max(0, int(position_ms))
        self._schedule_coro(self._async_seek(pos))

    def cleanup(self) -> None:
        """Корректно останавливает фоновый asyncio loop и освобождает WinRT-подписки."""
        self._started = False

        loop = self._loop
        if loop is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(loop.stop)
            except RuntimeError:
                pass

        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

        if self._manager is not None or self._session_tokens:
            self._clear_winrt_subscriptions()

        self._thread = None
        self._manager = None
        with self._sessions_lock:
            self._sessions = []
            self._session_objects.clear()
            self._selected_session_id = None
        self._active_session_id = None

    # ------------------------------------------------------------------
    # Фоновый event loop и планирование корутин
    # ------------------------------------------------------------------

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._loop_ready.set()
        try:
            if not self._started:
                return
            loop.create_task(self._async_init())
            loop.run_forever()
        except Exception as exc:
            logger.error("SmtcBridge loop error: %s", exc)
        finally:
            try:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True)
                    )
            except Exception:
                pass
            finally:
                self._clear_winrt_subscriptions()
                self._manager = None
                loop.close()
                self._loop = None
                self._loop_ready.clear()

    @staticmethod
    def _create_task_safe(loop: asyncio.AbstractEventLoop, coro: Any) -> None:
        if loop.is_closed():
            coro.close()
            return
        loop.create_task(coro)

    def _schedule_coro(self, coro: Any) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            coro.close()
            return
        try:
            loop.call_soon_threadsafe(self._create_task_safe, loop, coro)
        except RuntimeError:
            coro.close()

    async def _async_init(self) -> None:
        if not self._started or not HAS_WINRT or SessionManager is None:
            return
        try:
            self._manager = await asyncio.wait_for(
                SessionManager.request_async(),
                timeout=WINRT_CALL_TIMEOUT,
            )
            if not self._started:
                return
            self._manager_token = self._manager.add_sessions_changed(
                self._on_sessions_changed
            )
            await self._refresh_sessions_and_state()
        except Exception as exc:
            logger.error("SmtcBridge: не удалось инициализировать SessionManager: %s", exc)

    # ------------------------------------------------------------------
    # WinRT Event Callbacks (вызываются из потоков WinRT MTA)
    # ------------------------------------------------------------------

    def _on_sessions_changed(self, sender: Any, args: Any) -> None:
        self._schedule_coro(self._refresh_sessions_and_state())

    def _on_media_properties_changed(self, sender: Any, args: Any) -> None:
        self._schedule_coro(self._refresh_sessions_and_state())

    def _on_playback_info_changed(self, sender: Any, args: Any) -> None:
        self._schedule_coro(self._refresh_sessions_and_state())

    def _on_timeline_properties_changed(self, sender: Any, args: Any) -> None:
        self._schedule_coro(self._refresh_sessions_and_state())

    # ------------------------------------------------------------------
    # Anti-Echo Guard
    # ------------------------------------------------------------------

    _PROCESS_TREE_TTL_SEC = 5.0

    def _get_own_process_tree(self) -> tuple[set[int], set[str]]:
        """Возвращает PID и имена текущего процесса и всех его дочерних процессов (с кэшем TTL)."""
        now = time.monotonic()
        if (
            self._process_tree_cache is not None
            and (now - self._process_tree_cache_ts) < self._PROCESS_TREE_TTL_SEC
        ):
            return self._process_tree_cache

        own_pid = os.getpid()
        pids: set[int] = {own_pid}
        names: set[str] = set()
        try:
            proc = psutil.Process(own_pid)
            proc_name = proc.name()
            if proc_name:
                names.add(proc_name.lower())
            for child in proc.children(recursive=True):
                pids.add(child.pid)
                try:
                    child_name = child.name()
                    if child_name:
                        names.add(child_name.lower())
                except (psutil.Error, OSError):
                    continue
        except (psutil.Error, OSError) as exc:
            logger.debug("SmtcBridge: ошибка чтения дерева процессов: %s", exc)
        result = (pids, names)
        self._process_tree_cache = result
        self._process_tree_cache_ts = now
        return result

    def _is_echo_session(
        self,
        session: Any,
        own_pids: Optional[set[int]] = None,
        own_names: Optional[set[str]] = None,
    ) -> bool:
        """Фильтрует собственные сессии DuckDock / python.exe / QtWebEngineProcess."""
        if own_pids is None or own_names is None:
            own_pids, own_names = self._get_own_process_tree()

        session_pid = getattr(session, "process_id", None)
        if isinstance(session_pid, int) and session_pid in own_pids:
            return True

        app_id = getattr(session, "source_app_user_model_id", "") or ""
        app_lower = app_id.lower().strip()
        if not app_lower:
            return False

        if app_lower == "python" or any(marker in app_lower for marker in ECHO_APP_MARKERS):
            return True

        for proc_name in own_names:
            if proc_name and proc_name in app_lower:
                return True

        return False

    # ------------------------------------------------------------------
    # Обновление сессий, состояния и управление
    # ------------------------------------------------------------------

    @staticmethod
    def _format_display_name(app_id: str) -> str:
        if not app_id:
            return "Media"
        tail = app_id.split("!")[-1]
        if tail.lower().endswith(".exe"):
            tail = tail[:-4]
        return tail or app_id

    @staticmethod
    def _is_session_playing(session: Any) -> bool:
        try:
            playback_info = session.get_playback_info()
            if playback_info is None:
                return False
            status = getattr(playback_info, "playback_status", None)
            if PlaybackStatus is not None:
                return status == PlaybackStatus.PLAYING
            return int(status) == 4 if status is not None else False
        except Exception:
            return False

    async def _refresh_sessions_and_state(self) -> None:
        if not self._started or self._manager is None:
            return
        try:
            raw_sessions = list(self._manager.get_sessions() or [])
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка чтения списка сессий: %s", exc)
            return

        own_pids, own_names = self._get_own_process_tree()
        filtered: list[tuple[str, str, Any]] = []
        seen_ids: dict[str, int] = {}

        for session in raw_sessions:
            if self._is_echo_session(session, own_pids, own_names):
                continue
            app_id = getattr(session, "source_app_user_model_id", "") or "unknown"
            count = seen_ids.get(app_id, 0)
            seen_ids[app_id] = count + 1
            session_id = app_id if count == 0 else f"{app_id}#{count}"
            filtered.append((session_id, app_id, session))

        self._sync_session_subscriptions(filtered)
        if not self._started:
            return

        # Определение активной (текущей) сессии
        current_raw = None
        try:
            current_raw = self._manager.get_current_session()
        except Exception:
            current_raw = None

        with self._sessions_lock:
            selected_id = self._selected_session_id

        active_entry: Optional[tuple[str, str, Any]] = None
        if selected_id:
            for item in filtered:
                if item[0] == selected_id:
                    active_entry = item
                    break

        if active_entry is None and current_raw is not None:
            for item in filtered:
                if item[2] is current_raw:
                    active_entry = item
                    break

        if active_entry is None and filtered:
            playing_items = [item for item in filtered if self._is_session_playing(item[2])]
            active_entry = playing_items[0] if playing_items else filtered[0]

        active_id = active_entry[0] if active_entry is not None else None
        self._active_session_id = active_id

        session_infos: list[SmtcSessionInfo] = []
        session_map: dict[str, Any] = {}
        for session_id, app_id, session in filtered:
            session_map[session_id] = session
            session_infos.append(
                SmtcSessionInfo(
                    session_id=session_id,
                    app_id=app_id,
                    display_name=self._format_display_name(app_id),
                    is_playing=self._is_session_playing(session),
                    is_current=(session_id == active_id),
                )
            )

        with self._sessions_lock:
            self._sessions = session_infos
            self._session_objects = session_map

        self.sessions_updated.emit(list(session_infos))

        if active_entry is not None:
            state = await self._build_track_state(active_entry[1], active_entry[2])
        else:
            state = MediaTrackState(source_kind="smtc")
        self.state_updated.emit(state)

    def _sync_session_subscriptions(
        self, filtered: list[tuple[str, str, Any]]
    ) -> None:
        if not self._started:
            return
        active_ids = {session_id for session_id, _, _ in filtered}

        for old_id in list(self._session_tokens.keys()):
            if old_id not in active_ids:
                sess, m_tok, p_tok, t_tok = self._session_tokens.pop(old_id)
                self._remove_session_tokens(sess, m_tok, p_tok, t_tok)

        for session_id, _, session in filtered:
            if session_id not in self._session_tokens:
                try:
                    m_tok = session.add_media_properties_changed(
                        self._on_media_properties_changed
                    )
                    p_tok = session.add_playback_info_changed(
                        self._on_playback_info_changed
                    )
                    t_tok = None
                    if hasattr(session, "add_timeline_properties_changed"):
                        t_tok = session.add_timeline_properties_changed(
                            self._on_timeline_properties_changed
                        )
                    self._session_tokens[session_id] = (session, m_tok, p_tok, t_tok)
                except Exception as exc:
                    logger.debug("SmtcBridge: ошибка подписки на сессию %s: %s", session_id, exc)

    @staticmethod
    def _remove_session_tokens(
        session: Any,
        media_token: Any,
        playback_token: Any,
        timeline_token: Any = None,
    ) -> None:
        try:
            if media_token is not None:
                session.remove_media_properties_changed(media_token)
        except Exception:
            pass
        try:
            if playback_token is not None:
                session.remove_playback_info_changed(playback_token)
        except Exception:
            pass
        try:
            if timeline_token is not None and hasattr(session, "remove_timeline_properties_changed"):
                session.remove_timeline_properties_changed(timeline_token)
        except Exception:
            pass

    def _clear_winrt_subscriptions(self) -> None:
        with self._winrt_lock:
            if self._manager is not None and self._manager_token is not None:
                try:
                    self._manager.remove_sessions_changed(self._manager_token)
                except Exception:
                    pass
                self._manager_token = None

            for sess, m_tok, p_tok, t_tok in list(self._session_tokens.values()):
                self._remove_session_tokens(sess, m_tok, p_tok, t_tok)
            self._session_tokens.clear()

    @staticmethod
    def _timespan_to_ms(ts: Any) -> int:
        """Конвертирует WinRT TimeSpan (timedelta или объект с .duration в 100-нс тиках) в мс."""
        if ts is None:
            return 0
        if isinstance(ts, datetime.timedelta):
            return int(ts.total_seconds() * 1000)
        duration = getattr(ts, "duration", None)
        if isinstance(duration, (int, float)):
            return int(duration // 10_000)
        if isinstance(ts, (int, float)):
            return int(ts)
        return 0

    @staticmethod
    def _parse_repeat_mode(raw_mode: Any) -> Literal["none", "track", "list"]:
        """Преобразует WinRT MediaPlaybackAutoRepeatMode в строковый контракт."""
        if raw_mode is None:
            return "none"
        if isinstance(raw_mode, str):
            low = raw_mode.lower()
            if low in ("none", "track", "list"):
                return low  # type: ignore[return-value]
        if MediaPlaybackAutoRepeatMode is not None:
            if raw_mode == MediaPlaybackAutoRepeatMode.TRACK:
                return "track"
            if raw_mode == MediaPlaybackAutoRepeatMode.LIST:
                return "list"
            if raw_mode == MediaPlaybackAutoRepeatMode.NONE:
                return "none"
        if isinstance(raw_mode, int):
            if raw_mode == 1:
                return "track"
            if raw_mode == 2:
                return "list"
        return "none"

    async def _build_track_state(self, app_id: str, session: Any) -> MediaTrackState:
        is_playing = self._is_session_playing(session)
        title = ""
        artist = ""
        album = ""
        thumbnail_b64: Optional[str] = None

        try:
            props = await asyncio.wait_for(
                session.try_get_media_properties_async(),
                timeout=WINRT_CALL_TIMEOUT,
            )
            if props is not None:
                title = getattr(props, "title", "") or ""
                artist = getattr(props, "artist", "") or ""
                album = getattr(props, "album_title", "") or ""
                thumb_ref = getattr(props, "thumbnail", None)
                thumbnail_b64 = await self._get_or_decode_thumbnail(
                    (app_id, title, artist), thumb_ref
                )
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка чтения media properties (%s): %s", app_id, exc)

        position_ms = 0
        duration_ms = 0
        try:
            timeline = session.get_timeline_properties()
            if timeline is not None:
                start_ms = self._timespan_to_ms(getattr(timeline, "start_time", None))
                end_ms = self._timespan_to_ms(getattr(timeline, "end_time", None))
                raw_pos_ms = self._timespan_to_ms(getattr(timeline, "position", None))
                duration_ms = max(0, end_ms - start_ms)
                position_ms = max(0, raw_pos_ms - start_ms)

                last_updated = getattr(timeline, "last_updated_time", None)
                if is_playing and isinstance(last_updated, datetime.datetime) and duration_ms > 0:
                    now = (
                        datetime.datetime.now(last_updated.tzinfo)
                        if last_updated.tzinfo is not None
                        else datetime.datetime.now()
                    )
                    elapsed_ms = int((now - last_updated).total_seconds() * 1000)
                    if 0 < elapsed_ms < 3_600_000:
                        position_ms += elapsed_ms

                if duration_ms > 0:
                    position_ms = min(position_ms, duration_ms)
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка чтения timeline properties (%s): %s", app_id, exc)

        shuffle_active: Optional[bool] = None
        repeat_mode: Literal["none", "track", "list"] = "none"
        can_seek = False
        can_shuffle = False
        can_repeat = False
        try:
            playback_info = session.get_playback_info()
            if playback_info is not None:
                raw_shuffle = getattr(playback_info, "is_shuffle_active", None)
                if raw_shuffle is not None:
                    shuffle_active = bool(raw_shuffle)
                repeat_mode = self._parse_repeat_mode(
                    getattr(playback_info, "auto_repeat_mode", None)
                )
                controls = getattr(playback_info, "controls", None)
                if controls is not None:
                    can_seek = bool(getattr(controls, "is_playback_position_enabled", False))
                    can_shuffle = bool(getattr(controls, "is_shuffle_enabled", False))
                    can_repeat = bool(getattr(controls, "is_repeat_enabled", False))
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка чтения playback info (%s): %s", app_id, exc)

        return MediaTrackState(
            title=title,
            artist=artist,
            album=album,
            source_app=self._format_display_name(app_id),
            source_kind="smtc",
            is_playing=is_playing,
            thumbnail_b64=thumbnail_b64,
            position_ms=position_ms,
            duration_ms=duration_ms,
            shuffle_active=shuffle_active,
            repeat_mode=repeat_mode,
            can_seek=can_seek,
            can_shuffle=can_shuffle,
            can_repeat=can_repeat,
        )

    async def _async_send_action(self, action: str) -> None:
        with self._sessions_lock:
            target_id = self._selected_session_id or self._active_session_id
            session = self._session_objects.get(target_id) if target_id else None

        if session is None:
            return

        try:
            if action == "toggle_play":
                ok = await session.try_toggle_play_pause_async()
                if not ok:
                    if self._is_session_playing(session):
                        await session.try_pause_async()
                    else:
                        await session.try_play_async()
            elif action == "next":
                await session.try_skip_next_async()
            elif action == "prev":
                await session.try_skip_previous_async()
            elif action == "toggle_shuffle":
                playback_info = session.get_playback_info()
                current = bool(getattr(playback_info, "is_shuffle_active", False)) if playback_info else False
                await session.try_change_shuffle_active_async(not current)
            elif action == "cycle_repeat":
                playback_info = session.get_playback_info()
                cur_mode = self._parse_repeat_mode(
                    getattr(playback_info, "auto_repeat_mode", None) if playback_info else None
                )
                # Цикл: none -> list -> track -> none
                next_map = {"none": 2, "list": 1, "track": 0}
                next_int = next_map[cur_mode]
                target_mode: Any = (
                    MediaPlaybackAutoRepeatMode(next_int)
                    if MediaPlaybackAutoRepeatMode is not None
                    else next_int
                )
                await session.try_change_auto_repeat_mode_async(target_mode)
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка выполнения команды %s: %s", action, exc)

    async def _async_seek(self, position_ms: int) -> None:
        with self._sessions_lock:
            target_id = self._selected_session_id or self._active_session_id
            session = self._session_objects.get(target_id) if target_id else None

        if session is None:
            return

        try:
            start_ticks = 0
            try:
                timeline = session.get_timeline_properties()
                if timeline is not None:
                    start_ticks = self._timespan_to_ms(getattr(timeline, "start_time", None)) * 10_000
            except Exception:
                pass
            requested_ticks = start_ticks + max(0, int(position_ms)) * 10_000
            await asyncio.wait_for(
                session.try_change_playback_position_async(requested_ticks),
                timeout=WINRT_CALL_TIMEOUT,
            )
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка выполнения seek(%s): %s", position_ms, exc)

    # ------------------------------------------------------------------
    # Декодирование и LRU-кэш обложек
    # ------------------------------------------------------------------

    async def _get_or_decode_thumbnail(
        self,
        cache_key: tuple[str, str, str],
        thumbnail_ref: Any,
    ) -> Optional[str]:
        if cache_key in self._thumbnail_cache:
            self._thumbnail_cache.move_to_end(cache_key)
            return self._thumbnail_cache[cache_key]

        if thumbnail_ref is None:
            return None

        raw_bytes = await self._read_thumbnail_bytes(thumbnail_ref)
        if not raw_bytes:
            return None

        encoded = self._encode_thumbnail(raw_bytes)
        if encoded is None:
            return None

        self._thumbnail_cache[cache_key] = encoded
        if len(self._thumbnail_cache) > THUMBNAIL_CACHE_LIMIT:
            self._thumbnail_cache.popitem(last=False)
        return encoded

    @staticmethod
    async def _read_thumbnail_bytes(thumbnail_ref: Any) -> Optional[bytes]:
        if Buffer is None or DataReader is None or InputStreamOptions is None:
            return None
        stream = None
        try:
            stream = await asyncio.wait_for(
                thumbnail_ref.open_read_async(),
                timeout=WINRT_CALL_TIMEOUT,
            )
            size = int(getattr(stream, "size", 0) or 0)
            if size <= 0:
                return None
            buf = Buffer(size)
            read_buf = await asyncio.wait_for(
                stream.read_async(buf, size, InputStreamOptions.NONE),
                timeout=WINRT_CALL_TIMEOUT,
            )
            length = int(getattr(read_buf, "length", 0) or 0)
            if length <= 0:
                return None
            reader = DataReader.from_buffer(read_buf)
            data = bytearray(length)
            reader.read_bytes(data)
            return bytes(data)
        except Exception as exc:
            logger.debug("SmtcBridge: ошибка чтения потока обложки: %s", exc)
            return None
        finally:
            if stream is not None and hasattr(stream, "close"):
                try:
                    stream.close()
                except Exception:
                    pass

    @staticmethod
    def _encode_thumbnail(raw_bytes: bytes) -> Optional[str]:
        """Декодирует изображение в QImage, сжимает до <=512x512 px и кодирует в PNG base64."""
        image = QImage()
        if not image.loadFromData(raw_bytes):
            return None
        if image.width() > MAX_THUMBNAIL_SIZE or image.height() > MAX_THUMBNAIL_SIZE:
            image = image.scaled(
                MAX_THUMBNAIL_SIZE,
                MAX_THUMBNAIL_SIZE,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        byte_array = QByteArray()
        qbuf = QBuffer(byte_array)
        if not qbuf.open(QIODevice.OpenModeFlag.WriteOnly):
            return None
        ok = image.save(qbuf, "PNG")
        qbuf.close()
        if not ok or byte_array.isEmpty():
            return None
        return base64.b64encode(bytes(byte_array)).decode("ascii")
