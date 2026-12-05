"""
DuckMain Dashboard Split View (944x600 px) для DuckDock.
Содержит разделённый экран (55% / 45%) с живыми виджетами из пакета ui/dashboard/:
- NowPlayingCard (левая панель: обложка, трек, управление, аудиовыход)
- QuickDeckCard (правая верхняя карточка: топ-4 макроса активного профиля через EventBus/ModuleContext)
- TelemetryPeripheralsCard (правая нижняя карточка: температуры CPU/GPU и заряд устройств)
Поддерживает Dual-Theme (Obsidian / DuckMain), горизонтальный свайп в HomeView,
реактивную локализацию (retranslate_ui) и безопасную очистку сигналов (cleanup).
"""
from __future__ import annotations

import warnings
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.config_schema import AppConfig
from core.event_bus import bus
from core.module_host import ModuleContext
from core.theme import build_dashboard_card_qss
from core.ui_base import TouchModuleView
from ui.dashboard.now_playing_card import NowPlayingCard
from ui.dashboard.quick_deck_card import QuickDeckCard
from ui.dashboard.styles import (
    DEFAULT_DECK_CONFIG_PATH,
    SWIPE_THRESHOLD_PX,
    build_dashboard_extra_qss,
)
from ui.dashboard.telemetry_card import TelemetryPeripheralsCard

__all__ = [
    "DashboardView",
    "NowPlayingCard",
    "QuickDeckCard",
    "TelemetryPeripheralsCard",
]


class DashboardView(TouchModuleView):
    """DuckMain Dashboard Split View (55% Now Playing / 45% Quick Deck + Telemetry)."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        theme_name: Optional[str] = None,
        deck_config_path: str = DEFAULT_DECK_CONFIG_PATH,
        deck_provider: Optional[Callable[[], Dict[str, Any]]] = None,
        context: Optional[ModuleContext] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("duckmain_dashboard_view")
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._config: AppConfig = config or (context.config if context is not None else AppConfig())
        self._theme_name: str = theme_name or self._config.ui_theme
        self._context: Optional[ModuleContext] = context
        self._is_cleaned_up: bool = False
        self._swipe_start_pos: Optional[QPointF] = None

        resolved_provider = deck_provider
        if resolved_provider is None and context is not None:
            resolved_provider = context.get_service("deck_provider")

        self._init_ui(deck_config_path=deck_config_path, deck_provider=resolved_provider)
        self._install_swipe_filters()
        self.apply_theme(self._theme_name)
        self.retranslate_ui()

        bus.theme_changed.connect(self._on_theme_changed)
        bus.media_state_changed.connect(self.now_playing_card.update_media_state)
        bus.embedded_sources_updated.connect(self.now_playing_card.update_embedded_sources)
        bus.media_sessions_updated.connect(self.now_playing_card.update_smtc_sessions)
        bus.media_source_selected.connect(self.now_playing_card.update_selected_source)
        bus.playback_device_changed.connect(self.now_playing_card.update_playback_device)
        bus.master_volume_changed.connect(self.now_playing_card.update_master_volume)
        bus.media_session_volume_changed.connect(self.now_playing_card.update_media_session_volume)
        bus.deck_config_updated.connect(self.quick_deck_card.reload_config)
        bus.deck_page_changed.connect(self.quick_deck_card.set_active_page)
        bus.sensors_updated.connect(self.telemetry_card.update_sensors)
        bus.peripherals_updated.connect(self.telemetry_card.update_peripherals)

    def _init_ui(
        self,
        deck_config_path: str,
        deck_provider: Optional[Callable[[], Dict[str, Any]]],
    ) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.dashboard_root = QFrame(self)
        self.dashboard_root.setObjectName("dashboard_root")
        self.dashboard_root.setFocusPolicy(Qt.NoFocus)
        self.dashboard_root.setAttribute(Qt.WA_AcceptTouchEvents, True)
        outer.addWidget(self.dashboard_root)

        split = QHBoxLayout(self.dashboard_root)
        split.setContentsMargins(20, 20, 20, 20)
        split.setSpacing(16)

        # Левая колонка (~55%): Now Playing
        self.now_playing_card = NowPlayingCard(self.dashboard_root)
        self.now_playing_card.open_requested.connect(lambda: bus.open_app_requested.emit("music"))
        split.addWidget(self.now_playing_card, stretch=55)

        # Правая колонка (~45%): Quick Deck (верх) + Telemetry & Peripherals (низ)
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(16)

        self.quick_deck_card = QuickDeckCard(
            deck_config_path=deck_config_path,
            deck_provider=deck_provider,
            parent=self.dashboard_root,
        )
        self.quick_deck_card.open_requested.connect(lambda: bus.open_app_requested.emit("deck"))
        right_col.addWidget(self.quick_deck_card, stretch=1)

        self.telemetry_card = TelemetryPeripheralsCard(self.dashboard_root)
        self.telemetry_card.open_requested.connect(lambda: bus.open_app_requested.emit("telemetry"))
        right_col.addWidget(self.telemetry_card, stretch=1)

        split.addLayout(right_col, stretch=45)

    def _install_swipe_filters(self) -> None:
        targets: List[QWidget] = [
            self.dashboard_root,
            self.now_playing_card,
            self.quick_deck_card,
            self.telemetry_card,
        ]
        targets.extend(self.findChildren(QPushButton))
        for w in targets:
            w.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        etype = event.type()
        if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._swipe_start_pos = QPointF(event.globalPosition())
        elif etype == QEvent.MouseButtonRelease and self._swipe_start_pos is not None:
            delta = QPointF(event.globalPosition()) - self._swipe_start_pos
            self._swipe_start_pos = None
            if abs(delta.x()) >= SWIPE_THRESHOLD_PX and abs(delta.x()) > abs(delta.y()):
                if isinstance(watched, QPushButton):
                    watched.setDown(False)
                if delta.x() < 0:
                    bus.home_requested.emit()
                return True
        return super().eventFilter(watched, event)

    def _on_theme_changed(self, theme_name: str) -> None:
        self.apply_theme(theme_name)

    def apply_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        qss = build_dashboard_card_qss(theme_name) + build_dashboard_extra_qss(theme_name)
        self.dashboard_root.setStyleSheet(qss)

    def retranslate_ui(self) -> None:
        self.now_playing_card.retranslate_ui()
        self.quick_deck_card.retranslate_ui()
        self.telemetry_card.retranslate_ui()

    def cleanup(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True

        self.now_playing_card.cleanup()
        self.quick_deck_card.cleanup()

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.theme_changed, self._on_theme_changed),
                (bus.media_state_changed, self.now_playing_card.update_media_state),
                (bus.embedded_sources_updated, self.now_playing_card.update_embedded_sources),
                (bus.media_sessions_updated, self.now_playing_card.update_smtc_sessions),
                (bus.media_source_selected, self.now_playing_card.update_selected_source),
                (bus.playback_device_changed, self.now_playing_card.update_playback_device),
                (bus.master_volume_changed, self.now_playing_card.update_master_volume),
                (bus.media_session_volume_changed, self.now_playing_card.update_media_session_volume),
                (bus.deck_config_updated, self.quick_deck_card.reload_config),
                (bus.deck_page_changed, self.quick_deck_card.set_active_page),
                (bus.sensors_updated, self.telemetry_card.update_sensors),
                (bus.peripherals_updated, self.telemetry_card.update_peripherals),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

        super().cleanup()
