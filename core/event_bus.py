"""
Централизованная шина событий (EventBus) для слабой связанности компонентов.
Основана на сигналах PySide6 QtCore.QObject.
"""
from typing import Any, Dict, Tuple
from PySide6.QtCore import QObject, Signal

class EventBus(QObject):
    """
    Синглтон шины событий DuckDock.
    Обеспечивает слабую связанность между UI, сервисами WinAPI и датчиками.
    """
    _instance = None

    # Навигация и переключение вкладок
    tab_changed = Signal(int)  # index страницы (0: Media, 1: Sensors, 2: External/happ, 3: Audio, 4: Showcase)

    # Оболочка DuckMain и Dual-Theme
    shell_mode_changed = Signal(str)       # "classic" | "duckmain"
    theme_changed = Signal(str)            # "obsidian" | "duckmain"
    open_app_requested = Signal(str)       # module_id или "app:<process_name>"
    home_requested = Signal()              # возврат на рабочий стол HomeView
    dashboard_toggle_requested = Signal()  # переключение Home Grid <-> Dashboard

    # Управление яркостью (Dimmer)
    dimmer_opacity_changed = Signal(float)  # 0.0 - 0.95
    dimmer_toggle_requested = Signal()
    dimmer_preview_requested = Signal(float)  # временный предпросмотр яркости (0.0 - 0.95)

    # Режим ввода текста / Stealth Focus
    input_lock_toggled = Signal(bool)  # True = lock input (disable stealth), False = stealth on

    # Телеметрия датчиков
    sensors_updated = Signal(dict)  # {"cpu_temp": 45, "gpu_temp": 50, ...}

    # Внешние окна
    external_window_tiled = Signal(str, int)  # app_name, hwnd

    # Аудиомикшер
    master_volume_changed = Signal(float, bool)  # level (0.0-1.0), is_muted
    session_volume_changed = Signal(int, float, bool)  # pid, level (0.0-1.0), is_muted
    playback_device_changed = Signal(str, str)  # device_name, device_id
    mic_mute_changed = Signal(bool)  # is_muted
    audio_command_requested = Signal(object)  # DTO команды управления аудио (из Deck и др.)

    # Единый центр настроек (навигация)
    open_settings_requested = Signal(str, dict)  # module_id, context (e.g. {"page_id": ...})

    # Медиаплеер и Universal Media / SMTC Hub
    media_state_changed = Signal(dict)       # {"title": str, "artist": str, "is_playing": bool, ...}
    media_action_requested = Signal(str)     # "toggle_play", "next", "prev", "toggle_shuffle", "cycle_repeat"
    media_seek_requested = Signal(int)       # position_ms
    media_session_volume_changed = Signal(float, bool)  # level (0.0-1.0), is_muted
    media_sessions_updated = Signal(list)    # list[SmtcSessionInfo]
    embedded_sources_updated = Signal(list)  # list[dict] встроенных веб-источников
    media_source_selected = Signal(str)      # "auto" | "embedded" | "embedded:<id>" | "smtc:<session_id>"
    media_refresh_requested = Signal()       # запрос актуального состояния трека и списка SMTC-сессий
    media_auth_updated = Signal()            # обновление сессии/cookies в WebProfileManager
    media_secrets_updated = Signal()         # обновление защищённых токенов (без передачи секрета в payload)

    # Макро-колодка DuckDeck (Спринт 6)
    deck_notification = Signal(str)  # трансляция сообщений в тикер панели
    deck_page_changed = Signal(str)  # синхронизация смены активного профиля / страницы
    deck_config_updated = Signal()   # горячая перезагрузка конфигурации макро-панели DuckDeck
    deck_action_requested = Signal(dict)  # {"button_id": str, "page_id": str, "slot_index": int, "title": str}
    deck_action_started = Signal(str)  # button_id
    deck_action_finished = Signal(str, bool, str)  # button_id, success, message
    deck_snapshot_requested = Signal()  # запрос снимка страниц и кнопок Deck (Dashboard -> Deck)
    deck_snapshot_updated = Signal(dict)  # {"active_profile": str, "pages": [...]}

    # Локализация и интернационализация (i18n)
    language_changed = Signal(str)  # код активного языка ("ru", "en")

    # Единый центр настроек (SettingsCenter)
    app_config_updated = Signal(dict)        # AppConfig.model_dump()
    media_config_updated = Signal(dict)      # MediaConfig.model_dump()
    telemetry_config_updated = Signal(dict)  # TelemetryConfig.model_dump()
    audio_config_updated = Signal(dict)      # AudioConfig.model_dump()
    peripherals_config_updated = Signal(dict)  # PeripheralsConfig.model_dump()

    # Монитор беспроводной периферии (modules/peripherals)
    peripherals_updated = Signal(list)           # list[dict] сериализованных PeripheralBatteryInfo
    peripherals_refresh_requested = Signal()     # запрос внеочередного опроса батарей
    peripherals_snapshot_requested = Signal()    # запрос мгновенной выдачи кэша известных устройств
    peripherals_alert_sound_requested = Signal() # запрос звукового оповещения о низком заряде

    # События тача и фокуса
    touch_detected = Signal(int, int)  # x, y на 2-м экране
    primary_focus_lost = Signal(int)   # hwnd потерявшего фокус окна на основном экране

    # Dev Hot-Reload модулей
    module_reload_requested = Signal(str)             # module_id
    module_reload_finished = Signal(str, bool, str)   # module_id, success, message

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(EventBus, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        super().__init__()

# Глобальный экземпляр
bus = EventBus()
