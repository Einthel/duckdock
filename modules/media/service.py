"""
Единый медиа-сервис (MediaService) для Universal Media & SMTC Hub.
Владеет единственным экземпляром SmtcBridge и MediaCoordinator в приложении,
исключая гонку команд между MiniMediaBar, MusicView и WebAppView.
"""
import logging
from typing import Callable, Optional
import warnings

from PySide6.QtCore import QObject

from core.event_bus import bus
from modules.media.coordinator import MediaCoordinator
from modules.media.smtc_bridge import SmtcBridge

logger = logging.getLogger(__name__)


class MediaService(QObject):
    """Единый владелец SmtcBridge и MediaCoordinator на уровне MainWindow."""

    def __init__(
        self,
        smtc_bridge: Optional[SmtcBridge] = None,
        coordinator: Optional[MediaCoordinator] = None,
        auto_start: bool = True,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._owns_smtc_bridge = smtc_bridge is None
        self._owns_coordinator = coordinator is None
        self.smtc_bridge = smtc_bridge if smtc_bridge is not None else SmtcBridge(parent=self)
        self.coordinator = (
            coordinator
            if coordinator is not None
            else MediaCoordinator(smtc_bridge=self.smtc_bridge, parent=self)
        )
        self._hub_state: dict = {}
        self._is_connected = True

        bus.media_state_changed.connect(self._on_hub_state_changed)
        bus.media_refresh_requested.connect(self._on_media_refresh_requested)

        if auto_start and self._owns_smtc_bridge:
            self.smtc_bridge.start()

    def register_embedded_source(
        self,
        source_id: str,
        action_handler: Callable[[str], None],
        display_name: Optional[str] = None,
    ) -> None:
        """Регистрирует встроенный веб-источник в координаторе."""
        self.coordinator.register_embedded_source(
            source_id,
            action_handler,
            display_name=display_name,
        )

    def unregister_embedded_source(self, source_id: str) -> None:
        """Удаляет встроенный веб-источник из координатора."""
        self.coordinator.unregister_embedded_source(source_id)

    def set_active_embedded_source(self, source_id: Optional[str]) -> None:
        """Помечает видимый/активный встроенный веб-источник."""
        self.coordinator.set_active_embedded_source(source_id)

    def update_embedded_state(
        self,
        state: dict,
        source_id: Optional[str] = None,
    ) -> None:
        """Передаёт снимок состояния встроенного веб-источника в координатор."""
        self.coordinator.update_embedded_state(state, source_id=source_id)

    def _on_hub_state_changed(self, state: dict) -> None:
        """Кэширует последнее состояние трека для ответа на media_refresh_requested."""
        if isinstance(state, dict):
            self._hub_state = dict(state)

    def _on_media_refresh_requested(self) -> None:
        """Публикует актуальное состояние трека, встроенные и SMTC-сессии в EventBus."""
        if self._hub_state:
            bus.media_state_changed.emit(dict(self._hub_state))
        if self.coordinator is not None and hasattr(self.coordinator, "get_embedded_sources_info"):
            bus.embedded_sources_updated.emit(self.coordinator.get_embedded_sources_info())
        if self.smtc_bridge is not None and hasattr(self.smtc_bridge, "get_sessions"):
            try:
                sessions = self.smtc_bridge.get_sessions() or []
            except Exception:
                sessions = []
            bus.media_sessions_updated.emit(list(sessions))

    def cleanup(self) -> None:
        """Освобождает ресурсы SmtcBridge, MediaCoordinator и отписывается от EventBus."""
        if not self._is_connected:
            return
        self._is_connected = False

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.media_state_changed, self._on_hub_state_changed),
                (bus.media_refresh_requested, self._on_media_refresh_requested),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

        if self._owns_coordinator and self.coordinator is not None:
            try:
                self.coordinator.cleanup()
            except Exception:
                pass

        if self._owns_smtc_bridge and self.smtc_bridge is not None:
            try:
                self.smtc_bridge.cleanup()
            except Exception:
                pass


__all__ = ["MediaService"]
