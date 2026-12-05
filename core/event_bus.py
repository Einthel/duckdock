"""
Централизованная шина событий (EventBus) для слабой связанности компонентов.
Основана на сигналах PySide6 QtCore.QObject.

Архитектурные правила:
- Сигналы сгруппированы по доменам с указанием контракта (Источник -> Подписчики).
- Никакой бизнес-логики модулей и импортов ui/ или modules/ внутри core/.
- Встроенный легковесный трекер подписок позволяет диагностировать утечки при unmount / reload_module.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from PySide6.QtCore import SIGNAL, QMetaMethod, QObject, Signal

# Реестр доменов EventBus для диагностики и документации контрактов
SIGNAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "navigation": (
        "tab_changed",
        "shell_mode_changed",
        "theme_changed",
        "open_app_requested",
        "home_requested",
        "dashboard_toggle_requested",
        "open_settings_requested",
        "external_window_tiled",
    ),
    "dimmer": (
        "dimmer_opacity_changed",
        "dimmer_toggle_requested",
        "dimmer_preview_requested",
    ),
    "focus_input": (
        "input_lock_toggled",
        "touch_detected",
        "primary_focus_lost",
    ),
    "audio": (
        "master_volume_changed",
        "session_volume_changed",
        "playback_device_changed",
        "mic_mute_changed",
        "audio_command_requested",
    ),
    "media": (
        "media_state_changed",
        "media_action_requested",
        "media_seek_requested",
        "media_session_volume_changed",
        "media_sessions_updated",
        "embedded_sources_updated",
        "media_source_selected",
        "media_refresh_requested",
        "media_auth_updated",
        "media_secrets_updated",
    ),
    "telemetry": (
        "sensors_updated",
    ),
    "deck": (
        "deck_notification",
        "deck_page_changed",
        "deck_config_updated",
        "deck_action_requested",
        "deck_action_started",
        "deck_action_finished",
        "deck_snapshot_requested",
        "deck_snapshot_updated",
    ),
    "peripherals": (
        "peripherals_updated",
        "peripherals_refresh_requested",
        "peripherals_snapshot_requested",
        "peripherals_alert_sound_requested",
    ),
    "config_i18n": (
        "language_changed",
        "app_config_updated",
        "media_config_updated",
        "telemetry_config_updated",
        "audio_config_updated",
        "peripherals_config_updated",
    ),
    "lifecycle": (
        "module_reload_requested",
        "module_reload_finished",
    ),
}

_SIGNAL_TO_DOMAIN: dict[str, str] = {
    sig: domain for domain, signals in SIGNAL_DOMAINS.items() for sig in signals
}


def get_signal_domain(signal_name: str) -> str | None:
    """Возвращает имя домена для сигнала EventBus или None, если сигнал неизвестен."""
    return _SIGNAL_TO_DOMAIN.get(signal_name)


class EventBus(QObject):
    """
    Синглтон шины событий DuckDock.
    Обеспечивает слабую связанность между UI, сервисами WinAPI и автономными модулями.
    """

    _instance = None

    # =========================================================================
    # Домен: Навигация и оболочка (Navigation & Shell)
    # =========================================================================
    # Sidebar / MainWindow -> MainWindow, Sidebar, ModuleViews
    tab_changed = Signal(int)                    # index страницы
    # SettingsCenter / TopBar -> MainWindow, HomeView, DashboardView
    shell_mode_changed = Signal(str)             # "classic" | "duckmain"
    # SettingsCenter / Showcase -> MainWindow, Sidebar, ModuleViews
    theme_changed = Signal(str)                  # "obsidian" | "duckmain"
    # HomeView / DashboardView -> MainWindow (запуск модуля или внешнего окна)
    open_app_requested = Signal(str)             # module_id или "app:<process_name>"
    # Sidebar / Dashboard -> MainWindow (возврат на HomeView)
    home_requested = Signal()
    # HomeView / Sidebar -> MainWindow (переключение Home Grid <-> Dashboard)
    dashboard_toggle_requested = Signal()
    # Любой модуль / Sidebar -> MainWindow / SettingsCenterManager
    open_settings_requested = Signal(str, dict)  # module_id, context (e.g. {"page_id": ...})
    # WindowManager / MainWindow -> ExternalView / Showcase
    external_window_tiled = Signal(str, int)     # app_name, hwnd

    # =========================================================================
    # Домен: Яркость и диммер (Display & Dimmer)
    # =========================================================================
    # DimmerSlider / Settings -> DimmerOverlay, MainWindow
    dimmer_opacity_changed = Signal(float)       # 0.0 - 0.95
    # Sidebar / Deck -> MainWindow / DimmerOverlay
    dimmer_toggle_requested = Signal()
    # Settings / DimmerSlider -> DimmerOverlay (временный предпросмотр)
    dimmer_preview_requested = Signal(float)     # 0.0 - 0.95

    # =========================================================================
    # Домен: Ввод, тач и Stealth Focus (Input, Touch & Focus)
    # =========================================================================
    # Sidebar / VirtualKeyboard -> MainWindow, FocusGuardian
    input_lock_toggled = Signal(bool)            # True = lock input (disable stealth), False = stealth on
    # TouchCursorFilter -> FocusGuardian, MouseBarrier, ShowcaseView
    touch_detected = Signal(int, int)            # x, y на 2-м экране
    # FocusGuardian -> MainWindow, ShowcaseView
    primary_focus_lost = Signal(int)             # hwnd потерявшего фокус окна

    # =========================================================================
    # Домен: Аудиомикшер (Audio)
    # =========================================================================
    # AudioManager / AudioView -> DashboardView, ShowcaseView
    master_volume_changed = Signal(float, bool)        # level (0.0-1.0), is_muted
    # AudioManager / AudioView -> AudioView
    session_volume_changed = Signal(int, float, bool)  # pid, level (0.0-1.0), is_muted
    # AudioManager / DeviceSwitcher -> AudioView, Settings
    playback_device_changed = Signal(str, str)         # device_name, device_id
    # AudioManager / Deck -> AudioView
    mic_mute_changed = Signal(bool)                    # is_muted
    # Deck / Media / Dashboard -> AudioManager (модуль audio)
    audio_command_requested = Signal(object)           # DTO команды управления аудио

    # =========================================================================
    # Домен: Медиаплеер и Universal Media / SMTC Hub (Media)
    # =========================================================================
    # MediaCoordinator / WebMedia / SMTC -> MusicView, Dashboard NowPlayingCard
    media_state_changed = Signal(dict)                 # {"title": str, "artist": str, "is_playing": bool, ...}
    # MusicView / Dashboard / Deck -> MediaCoordinator
    media_action_requested = Signal(str)               # "toggle_play", "next", "prev", "toggle_shuffle", "cycle_repeat"
    # MusicView / Dashboard -> MediaCoordinator
    media_seek_requested = Signal(int)                 # position_ms
    # MusicView / MediaCoordinator -> MusicView, Dashboard
    media_session_volume_changed = Signal(float, bool) # level (0.0-1.0), is_muted
    # SmtcBridge / MediaCoordinator -> MusicView, MediaSettingsTab
    media_sessions_updated = Signal(list)              # list[SmtcSessionInfo]
    # MediaView / MediaService -> MusicView, MediaSettingsTab
    embedded_sources_updated = Signal(list)            # list[dict] встроенных веб-источников
    # MusicView / Settings -> MediaCoordinator
    media_source_selected = Signal(str)                # "auto" | "embedded" | "embedded:<id>" | "smtc:<session_id>"
    # MusicView / Dashboard -> MediaCoordinator
    media_refresh_requested = Signal()
    # MediaView / Settings -> WebProfileManager / MediaCoordinator
    media_auth_updated = Signal()
    # MediaSettingsTab / SecretStore -> YandexMusicService / MediaCoordinator
    media_secrets_updated = Signal()

    # =========================================================================
    # Домен: Телеметрия датчиков (Telemetry)
    # =========================================================================
    # TelemetryWorker -> SensorsView, Dashboard TelemetryPeripheralsCard
    sensors_updated = Signal(dict)                     # {"cpu_temp": 45, "gpu_temp": 50, ...}

    # =========================================================================
    # Домен: Макро-колодка DuckDeck (Deck)
    # =========================================================================
    # ActionDispatcher / DeckView -> DeckView ticker, Dashboard
    deck_notification = Signal(str)
    # DeckView / Dashboard -> DeckView, Dashboard QuickDeckCard
    deck_page_changed = Signal(str)                    # page_id
    # DeckSettingsTab / Editor -> DeckView, Dashboard QuickDeckCard
    deck_config_updated = Signal()
    # Dashboard QuickDeckCard -> DeckView / ActionDispatcher
    deck_action_requested = Signal(dict)               # {"button_id": str, "page_id": str, "slot_index": int, "title": str}
    # ActionDispatcher / DeckView -> DeckView, Dashboard QuickDeckCard
    deck_action_started = Signal(str)                  # button_id
    # ActionDispatcher / DeckView -> DeckView, Dashboard QuickDeckCard
    deck_action_finished = Signal(str, bool, str)      # button_id, success, message
    # Dashboard QuickDeckCard -> DeckView
    deck_snapshot_requested = Signal()
    # DeckView -> Dashboard QuickDeckCard
    deck_snapshot_updated = Signal(dict)               # {"active_profile": str, "pages": [...]}

    # =========================================================================
    # Домен: Беспроводная периферия (Peripherals)
    # =========================================================================
    # PeripheralsService -> PeripheralsView, Dashboard TelemetryPeripheralsCard
    peripherals_updated = Signal(list)                 # list[dict] PeripheralBatteryInfo
    # PeripheralsView / Dashboard -> PeripheralsService
    peripherals_refresh_requested = Signal()
    # PeripheralsView / Dashboard -> PeripheralsService
    peripherals_snapshot_requested = Signal()
    # PeripheralsService -> Audio / SoundEngine (оповещение о низком заряде)
    peripherals_alert_sound_requested = Signal()

    # =========================================================================
    # Домен: Конфигурация и локализация (Config & i18n)
    # =========================================================================
    # SettingsCenter / I18nManager -> MainWindow, все TouchModuleView (retranslate_ui)
    language_changed = Signal(str)                     # "ru" | "en"
    # SettingsCenter -> MainWindow, все модули
    app_config_updated = Signal(dict)                  # AppConfig.model_dump()
    media_config_updated = Signal(dict)                # MediaConfig.model_dump()
    telemetry_config_updated = Signal(dict)            # TelemetryConfig.model_dump()
    audio_config_updated = Signal(dict)                # AudioConfig.model_dump()
    peripherals_config_updated = Signal(dict)          # PeripheralsConfig.model_dump()

    # =========================================================================
    # Домен: Жизненный цикл модулей и Dev Hot-Reload (Lifecycle)
    # =========================================================================
    # ShowcaseView / DevTools -> MainWindow / ModuleHost
    module_reload_requested = Signal(str)              # module_id
    # MainWindow / ModuleHost -> ShowcaseView
    module_reload_finished = Signal(str, bool, str)    # module_id, success, message

    def __new__(cls, *args: Any, **kwargs: Any) -> "EventBus":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        super().__init__()
        self._initialized = True
        self._tracker_enabled = True
        self._connect_counts: dict[str, int] = defaultdict(int)
        self._disconnect_counts: dict[str, int] = defaultdict(int)
        self._signal_signatures: dict[str, str] = self._build_signal_signature_map()

    def _build_signal_signature_map(self) -> dict[str, str]:
        """Собирает карту {signal_name: SIGNAL('signature(...)')} из QMetaObject для подсчёта receivers."""
        signatures: dict[str, str] = {}
        meta = self.metaObject()
        for idx in range(meta.methodCount()):
            method = meta.method(idx)
            if method.methodType() != QMetaMethod.MethodType.Signal:
                continue
            name = method.name().data().decode("utf-8", errors="ignore")
            if name in _SIGNAL_TO_DOMAIN:
                sig_str = method.methodSignature().data().decode("utf-8", errors="ignore")
                signatures[name] = SIGNAL(sig_str)
        return signatures

    # -------------------------------------------------------------------------
    # Диагностический трекер подписок (Dev Diagnostics)
    # -------------------------------------------------------------------------
    def enable_tracker(self, enabled: bool = True) -> None:
        """Включает или выключает подсчёт connect/disconnect событий."""
        self._tracker_enabled = bool(enabled)

    def reset_tracker_stats(self) -> None:
        """Сбрасывает накопленные счётчики connect/disconnect."""
        self._connect_counts.clear()
        self._disconnect_counts.clear()

    def connectNotify(self, signal: QMetaMethod) -> None:  # noqa: N802
        super().connectNotify(signal)
        if not getattr(self, "_tracker_enabled", False):
            return
        try:
            name = signal.name().data().decode("utf-8", errors="ignore")
            if name in self._signal_signatures:
                self._connect_counts[name] += 1
        except RuntimeError:
            pass

    def disconnectNotify(self, signal: QMetaMethod) -> None:  # noqa: N802
        super().disconnectNotify(signal)
        if not getattr(self, "_tracker_enabled", False):
            return
        try:
            name = signal.name().data().decode("utf-8", errors="ignore")
            if name in self._signal_signatures:
                self._disconnect_counts[name] += 1
        except RuntimeError:
            pass

    def get_receiver_count(self, signal_name: str) -> int:
        """Возвращает текущее число активных подписчиков на сигнал по данным Qt QObject.receivers()."""
        sig_bytes = self._signal_signatures.get(signal_name)
        if not sig_bytes:
            return 0
        try:
            return int(self.receivers(sig_bytes))
        except RuntimeError:
            return 0

    def snapshot_subscriptions(self) -> dict[str, int]:
        """Возвращает снимок {signal_name: active_receivers} для всех сигналов с >0 подписчиками."""
        snapshot: dict[str, int] = {}
        for name in self._signal_signatures:
            count = self.get_receiver_count(name)
            if count > 0:
                snapshot[name] = count
        return snapshot

    def diff_subscriptions(
        self,
        before: dict[str, int],
        after: dict[str, int] | None = None,
    ) -> dict[str, int]:
        """
        Сравнивает два снимка подписок и возвращает только те сигналы,
        где число активных подписчиков выросло (потенциальная утечка после unmount/reload).
        """
        current = self.snapshot_subscriptions() if after is None else after
        leaks: dict[str, int] = {}
        for sig, after_cnt in current.items():
            before_cnt = before.get(sig, 0)
            if after_cnt > before_cnt:
                leaks[sig] = after_cnt - before_cnt
        return leaks

    def get_subscription_stats(self) -> dict[str, dict[str, int]]:
        """Возвращает диагностическую статистику (connects, disconnects, active) по сигналам."""
        stats: dict[str, dict[str, int]] = {}
        for name in self._signal_signatures:
            active = self.get_receiver_count(name)
            connects = self._connect_counts.get(name, 0)
            disconnects = self._disconnect_counts.get(name, 0)
            if active > 0 or connects > 0 or disconnects > 0:
                stats[name] = {
                    "connects": connects,
                    "disconnects": disconnects,
                    "active": active,
                }
        return stats


# Глобальный экземпляр
bus = EventBus()
