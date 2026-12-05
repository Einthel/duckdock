# DuckDock / TouchWM: Архитектурная спецификация модулей

> **Статус:** v0.7.9 (**Релиз 4 Чистое ядро & Систематизация EventBus**: удалены все 18 legacy-шимов из `core/`, 100% соблюдение `The Dependency Rule` (`ui -> modules -> core`) без исключений, `EventBus` структурирован по 10 доменам (`SIGNAL_DOMAINS`) с диагностическим трекером подписок `connectNotify`/`disconnectNotify`, `ruff check .` = 0, **744 тестов PASS**)  
> **Целевая среда:** Windows 10/11 x64, 27" Primary (dGPU) + 7" 1024×600 JRP7813S Touchscreen (iGPU AMD Radeon Graphics).

---

## 1. Схема взаимодействия подсистем

```mermaid
flowchart TD
    subgraph Bootstrap ["Точка входа & Платформа"]
        Main["main.py"] -->|1. Init DPI V2| DPI["core.dpi.init_dpi_awareness()"]
        Main -->|2. iGPU Chromium Flags| Env["os.environ (QTWEBENGINE_CHROMIUM_FLAGS)"]
        Main -->|3. Load Config| Cfg["core.config_schema.load_config()"]
        Main -->|4. Launch Qt| App["QApplication"]
        App --> Win["ui.main_window.MainWindow (1024x600)"]
        Main -->|CLI: --editor / --deck-editor| EditorWin["modules.deck.editor.DeckEditorWindow"]
        Main -->|CLI: --module <id>| DevRunner["ui.dev_module_runner.DevModuleRunnerWindow"]
    end

    subgraph CoreFoundation ["Слой фундамента (core/ - Foundation Layer)"]
        Bus["core.event_bus.bus (Central EventBus)"]
        I18N["core.i18n.I18nManager (t, tp, plural)"]
        FG["core.focus_guardian.FocusGuardian"]
        WM["core.window_manager.WindowManager & ProcessWatcher"]
        MB["core.mouse_barrier.MouseBarrier"]
        TF["core.touch_filter.TouchCursorFilter (Swipe Engine)"]
        UIB["core.ui_base.TouchModuleView (Qt.NoFocus & cleanup)"]
        ModReg["core.module_registry (module_id & extension slots)"]
        ModHost["core.module_host.ModuleHost & ModuleContext"]
        SetBase["core.settings_base.BaseSettingsTab"]
        CoreWidgets["core.widgets (TouchSlider, MarqueeLabel, SparklineWidget)"]
        ColorUtils["core.color_utils (extract_cover_palette)"]
        SecretStore["core.secret_store (Windows DPAPI)"]
        WTheme["core.window_theme.apply_immersive_dark_titlebar"]
        Bus -.->|Signal: language_changed| UIB
        Bus -.->|Signals: audio_command_requested, open_settings_requested| Win
        Bus -.->|Signals: app/audio/media/telemetry/peripherals_config_updated| Win
    end

    subgraph FeatureModules ["Слой функциональных модулей (modules/ - Feature Layer)"]
        BootstrapMod["modules.bootstrap.bootstrap_builtin_modules()"]
        subgraph ModAudio ["modules.audio"]
            AM["service.AudioManager"]
            ASwitch["platform.device_switcher (COM IPolicyConfig)"]
            AModels["models.AudioDeviceInfo & AudioSessionInfo"]
            AView["view.AudioMixerView (TouchModuleView)"]
            AM --> ASwitch
            AM --> AModels
        end

        subgraph ModTelemetry ["modules.telemetry"]
            HM["hardware_monitor.HardwareMonitor (Ring 0 / psutil)"]
            AIDA["aida_reader.AidaReader"]
            TW["worker.TelemetryWorker (QThread 1000ms)"]
            TH["history.TelemetryHistory & RingBuffer"]
            TM["models.TelemetrySnapshot"]
            TView["view.SensorsView (TouchModuleView)"]
            TW --> HM
            TW -.-> TM
            TView -.-> TH
        end

        subgraph ModMedia ["modules.media"]
            WP["web_profile.WebProfileManager"]
            ABI["interceptor.AdBlockInterceptor"]
            SMTC["smtc_bridge.SmtcBridge (WinRT asyncio)"]
            YMSvc["yandex_service.YandexMusicService (QThreadPool)"]
            MCoord["coordinator.MediaCoordinator"]
            MSvc["service.MediaService (Single Bridge Owner)"]
            MBar["widgets.mini_media_bar.MiniMediaBar"]
            MView["view.WebAppView (TouchModuleView, Lazy WebEngine)"]
            WP --> ABI
            MSvc --> MCoord
            MSvc --> SMTC
            MView --> MSvc
            MCoord --> SMTC
            MCoord --> YMSvc
        end

        subgraph ModDeck ["modules.deck"]
            DeckDisp["action_dispatcher.DeckActionDispatcher"]
            DeckSound["sound_engine.DeckSoundEngine (QSoundEffect)"]
            DeckActs["actions.* (Hotkey / Process / HTTP / Screen)"]
            DeckModels["models.DeckRootConfig, SoundSettings & ActionParams"]
            DeckView["view.DeckView (TouchModuleView, 944x600)"]
            DeckGrid["widgets.deck_grid.DeckGrid (944x372, 2x5)"]
            DeckPanel["widgets.interactive_panel.DeckInteractivePanel (920x216)"]
            DeckSwipe["widgets.swipe_detector.DeckSwipeDetector"]
            DeckDisp --> DeckActs
            DeckDisp -.-> DeckModels
            DeckView --> DeckGrid
            DeckView --> DeckPanel
            DeckView --> DeckSound
            DeckSound -.-> DeckModels
            DeckGrid --> DeckSwipe
            DeckPanel --> DeckSwipe
        end

        subgraph ModDeckEditor ["modules.deck.editor (WYSIWYG Configurator)"]
            EditorMgr["manager.DeckEditorManager (Singleton, 27'' Primary)"]
            EditorWin["DeckEditorWindow (QMainWindow, 1080x740)"]
            EditorAdapter["adapter.DeckConfigAdapter (Atomic I/O & Mapping)"]
            EditorHBar["widgets.header_bar.EditorHeaderBar (52px & Save Button)"]
            EditorCanvas["widgets.deck_canvas.DeckCanvasWidget (2x5 Grid + 3-Section Touchbar)"]
            EditorPaging["widgets.pagination_bar.PageNavigationBar (36px)"]
            EditorInsp["widgets.property_inspector.KeyPropertyInspector (Stacked 0..4)"]
            EditorDrawer["widgets.action_drawer.ActionLibraryDrawer (Search + Accordion)"]
            EditorCatalog["icon_catalog.IconCatalog & IconCache (Bilingual Search)"]
            EditorIconDlg["widgets.icon_library_dialog.IconLibraryDialog (580x640)"]
            EditorCommands["commands.* (QUndoStack & QUndoCommand)"]
            EditorDTO["dto.* (ButtonSlotDTO, Touchbar*DTO, ActionItemDTO)"]
            EditorDemo["demo_data & demo_launcher"]
            EditorMgr --> EditorWin
            EditorWin --> EditorHBar
            EditorWin --> EditorCanvas
            EditorWin --> EditorPaging
            EditorWin --> EditorInsp
            EditorWin --> EditorDrawer
            EditorWin --> EditorCommands
            EditorInsp --> EditorIconDlg
            EditorIconDlg --> EditorCatalog
            EditorWin -.-> EditorAdapter
            EditorWin -.-> EditorDTO
            EditorDemo -.-> EditorWin
        end

        subgraph ModSettings ["modules.settings"]
            SConfig["config.AppConfig (shim -> core.config_schema)"]
            SCenterMgr["center.manager.SettingsCenterManager (Singleton, 27'' Primary)"]
            SCenterWin["center.window.SettingsCenterWindow (1160x760, 6 Tabs)"]
            SGenTab["center.general_tab.GeneralSettingsTab"]
            SCenterMgr --> SCenterWin
            SCenterWin --> SGenTab
        end

        subgraph ModPeripherals ["modules.peripherals (Wireless Battery Monitor)"]
            PModels["models.PeripheralBatteryInfo & PeripheralCategory"]
            PSvc["service.PeripheralsService (Dedup & Polling)"]
            PProv["providers.* (PnP, XInput, GATT, HID Ajazz)"]
            PTab["settings_tab.PeripheralsSettingsTab"]
            PSvc --> PProv
            PSvc -.-> PModels
            SCenterWin --> PTab
        end
    end

    subgraph PresentationShell ["Слой шелла (ui/ - Presentation Shell)"]
        Win --> DockStack["left_dock_stack (80x600)"]
        DockStack --> SB["ui.sidebar.SidebarDock (Classic)"]
        DockStack --> CDock["ui.duckmain_dock.DuckMainDock (MRU + Status)"]
        SB --> MBar
        Win --> WHost["workspace_host (944x600)"]
        WHost --> Stack["workspace QStackedWidget (Modules)"]
        WHost --> HomeV["ui.home_view.HomeView (4x2 Squircle Grid + Wallpapers)"]
        WHost --> DashV["ui.dashboard_view.DashboardView (Split View)"]
        WHost --> MusicV["modules.media.music_view.MusicView (SMTC Now Playing)"]
        Win --> Popover["ui.control_popover.ControlPopover"]
        Win --> Dimmer["ui.dimmer_overlay.DimmerOverlay"]
        Win --> Show["ui.showcase_view.ShowcaseView"]

        Win -->|Lifecycle & Services| ModHost
        ModHost -->|Register Built-ins| BootstrapMod
        BootstrapMod --> ModAudio
        BootstrapMod --> ModMedia
        BootstrapMod --> ModTelemetry
        BootstrapMod --> ModDeck
        BootstrapMod --> ModPeripherals
        BootstrapMod --> ModSettings

        Stack --> MView
        Stack --> TView
        Stack --> DeckView
        Stack --> AView
        Stack --> Show

        TView --> SPK["ui.widgets.sparkline.SparklineWidget"]
        AView --> TSL["ui.widgets.touch_slider.TouchSlider"]
        MBar --> ML["ui.widgets.marquee_label.MarqueeLabel"]
    end

    %% Межмодульные связи через EventBus и интерфейсы
    Win -.->|WS_EX_NOACTIVATE / Focus Hook| FG
    Win -.->|Tile / Strip / Hide / Show| WM
    Win -.->|ClipCursor / Screen Boundary| MB
    Win -.->|Touch Message Filter| TF
    TF -.->|Signal: tab_changed (2-finger swipe)| Bus
    SB -.->|Signals: tab_changed, lock| Bus
    TW -.->|Signal: sensors_updated| Bus
    TW -.->|Signal: snapshot_ready| TView
    DeckDisp -.->|Request device toggle| Bus
    DeckPanel -.->|Click ⚙ -> open_editor| EditorMgr
    EditorWin -.->|Save / Ctrl+S: emit deck_config_updated| Bus
    Bus -.->|Signal: deck_config_updated (Hot Reload)| DeckView
    Bus -.->|playback_device_changed| AView
    Bus -.->|playback_device_changed| DeckView
    Bus -.->|Signal: language_changed| EditorWin
    MBar -.->|Signal: media_action_requested| Bus
    MView -.->|Signal: media_state_changed| Bus
    MusicV -.->|Signal: media_refresh_requested| Bus
    DashV -.->|Signals: media_seek_requested, audio_command_requested| Bus
    Bus -.->|media_state_changed / sessions_updated| MusicV
    Bus -.->|media_state_changed / media_session_volume_changed| DashV
    PSvc -.->|Signals: peripherals_updated, alert_sound| Bus
    Bus -.->|peripherals_updated| Show
    Bus -.->|peripherals_updated| TView
    Bus -.->|peripherals_updated| DeckView
    Bus -.->|Dispatch| Win
```

---

## 2. Архитектурные законы модульности (Modularity Laws)

1. **The Dependency Rule (Иерархия зависимостей):**  
   Зависимости строго направлены: `ui (Shell) -> modules (Features) -> core (Foundation)`.  
   - Слой `core/` изолирован и **НИКОГДА** не импортирует модули из `modules/` или компоненты шелла из `ui/`.
   - Модули в `modules/` не зависят от компонентов шелла из `ui/`.
2. **Sibling Modules Isolation (Изоляция соседних модулей):**  
   Прямой импорт между соседними функциональными модулями запрещен. Связь реализуется исключительно через события шины `core.event_bus.bus` и DTO.
3. **Audio Platform Decoupling (Разрыв циклической связи Audio <-> Deck):**  
   - Драйвер переключения Windows Core Audio вынесен в `modules/audio/platform/device_switcher.py`.
   - Модель `AudioDeviceInfo` размещена в `modules/audio/models.py`.
   - Диспетчер DuckDeck вызывает переключение через шину событий или внедренный экземпляр (DI).
4. **Stealth Focus & Reactive i18n Invariant (`TouchModuleView`):**  
   Все экраны модулей наследуются от `core.ui_base.TouchModuleView`, где принудительно задается `self.setFocusPolicy(Qt.NoFocus)`, автоматическая подписка на `bus.language_changed`, реализация `retranslate_ui()` и метод `cleanup()`.
5. **Re-export Shims & Backward Compatibility:**  
   Для сохранения обратной совместимости файлов старых версий настроены легковесные фасады в `core/` и `ui/modules/` с алиасингом `sys.modules`.
6. **Bilingual & Localization-First (i18n Law):**  
   Любые новые окна, панели, карточки, виджеты и кнопки обязаны с самого начала создаваться на двух языках (RU/EN) с выносом строк в `locales/*.json` (100% паритет ключей) и запретом хардкода строк в UI коде.

---

## 3. Спецификация модулей (Feature Modules)

### `modules.audio` — Сенсорный аудиомикшер и управление устройствами

- `service.AudioManager`: Потокобезопасный синглтон-фасад к Windows Core Audio API (WASAPI) через `pycaw`.
  - `get_master_volume() -> float` & `set_master_volume(level: float)`: Общая громкость.
  - `is_master_muted() -> bool` & `set_master_mute(muted: bool)`: Состояние мастер-Mute.
  - `get_sessions() -> List[AudioSessionInfo]`: Перечисление сессий приложений со сбором иконок.
  - `set_session_volume(pid, level)` & `set_session_mute(pid, muted)`: Управление звуком процесса.
  - `get_playback_devices() -> List[AudioDeviceInfo]`: Активные устройства вывода (`eRender`).
  - `set_default_playback_device(device_id)`: Переключение дефолтного устройства вывода.
  - `toggle_playback_device(targets)`: Циклическое сенсорное переключение (Наушники 🎧 <-> Колонки 🔊).
  - `is_mic_muted()`, `set_mic_mute()`, `toggle_mic_mute()`: Управление микрофоном (`eCapture`).
- `platform.device_switcher`: Прямой COM-клиент `IPolicyConfigClient` для ролей `eConsole`, `eMultimedia`, `eCommunications`.
- `models.py`: Pydantic V2 модели `AudioSessionInfo` и `AudioDeviceInfo`.
- `view.py`: `AudioMixerView(TouchModuleView)` с кнопкой быстрого переключения эндпоинта `btn_switch_device`, карточкой мастера, динамическими сессиями с `TouchSlider` и обработчиком `target == "media_session"` (`_handle_media_session_command`: `set_volume`, `toggle_mute`, `get_volume` с нечётким матчингом `_find_media_session` / `_MEDIA_APP_ALIASES` включая `ruyandexdesktopmusic`, публикацией `bus.media_session_volume_changed` и fallback на `master`). `AudioManager` создаётся как сервис `ModuleHost` (`"audio_manager"` в `ModuleContext`) и передаётся в `AudioMixerView` и `DeckSettingsTab` (`audio_devices_provider`) независимо от view.

### `modules.bootstrap` — Регистрация встроенных модулей

- `bootstrap_builtin_modules(host: ModuleHost, parent=None, *, init_services=True)`: регистрирует в `ModuleHost` встроенные модули (`media`, `youtube`, `youtube_music`, `twitch`, `telemetry`, `deck`, `audio`, `peripherals`, `duckmain`), их сервисы (`media_service`, `audio_manager`, `peripherals_service`) и фабрики вкладок настроек, а также регистрирует в `ModuleContext` провайдеры `audio_devices_provider` и `custom_web_view_factory`. Размещён в слое `modules/` для соблюдения The Dependency Rule (`ui -> modules -> core`).

### `modules.telemetry` — Аппаратный мониторинг и NOC-дашборд

- `hardware_monitor.HardwareMonitor`: Ring 0 опрос через `LibreHardwareMonitorLib.dll` (pythonnet) с fallback на `psutil`. Поддержка AMD Ryzen (`Tctl/Tdie`), Hotspot dGPU, NVMe.
- `aida_reader.AidaReader`: Синхронизация с памятью AIDA64 mmap (XML).
- `worker.TelemetryWorker`: Фоновый поток `QThread` (интервал 1000 мс) с неблокирующим TCP-пингом `measure_network_latency()`.
- `history.TelemetryHistory` & `history.RingBuffer`: Кольцевой буфер 60 точек метрик без утечек памяти.
- `models.TelemetrySnapshot`: Типизированная схема метрик CPU, GPU, RAM, Storage, Fan, Net, Ping.
- `view.SensorsView(TouchModuleView)`: Полноэкранный NOC-дашборд 944×600 (оркестрация и пресеты раскладки `noc_2_4` / `compact_6` / `hero_only`).
- `widgets/`: Декомпозированные доменные карточки и форматтеры:
  - `header_bar.py` (`TelemetryHeaderBar`), `formatters.py` (`_format_uptime`, `_format_net_speed`, `_temp_color_hex`, `_format_temp`)
  - `cpu_card.py` (`CpuMasterCard`), `gpu_card.py` (`GpuMasterCard`), `ram_card.py` (`RamCard`), `network_card.py` (`NetworkCard`), `storage_card.py` (`StorageCard`), `chassis_card.py` (`ChassisCard`).

### `modules.media` — Универсальный медиа-хаб (`Web` + WinRT SMTC `Now Playing`)

- `models.py`: Pydantic v2 DTO `MediaTrackState` (включая `module_id`, `position_ms`, `duration_ms`, `shuffle_active`, `repeat_mode`, `like_state`, `can_seek`, `can_shuffle`, `can_repeat`, `can_like`), `SmtcSessionInfo` и `WebAppSpec`.
- `service.py` (`MediaService`): Единый владелец `SmtcBridge` и `MediaCoordinator` на уровне `MainWindow`; реестр нескольких встроенных источников (`register_embedded_source`, `unregister_embedded_source`) и централизованный `cleanup()`.
- `smtc_bridge.SmtcBridge`: Асинхронный WinRT SMTC-мост в выделенном `asyncio`-потоке с `HAS_WINRT` fallback, Anti-Echo Guard (фильтрация собственного PID и `QtWebEngineProcess`), сжатием обложек через `QImage` (`<= 512×512 px`), LRU-кэшем (32 записи), чтением `timeline_properties` и `playback_info`, подпиской на `timeline_properties_changed`, поддержкой `seek(position_ms)`, `toggle_shuffle`, `cycle_repeat` и fallback `try_pause_async()`/`try_play_async()`.
- `yandex_service.YandexMusicService`: Фоновый клиент на базе `QThreadPool` / `QRunnable` с опциональным импортом `yandex-music` (`HAS_YANDEX_MUSIC`), определением клиента (`is_yandex_music_app`), `OrderedDict` LRU-кэшем `track_id` (`MAX_TRACK_CACHE_SIZE = 256`), кэшированием лайков, `DEFAULT_DEBOUNCE_MS = 300`, обработкой `like` / `dislike` (с авто-скипом `next` при дизлайке) и изоляцией токена от логов.
- `coordinator.MediaCoordinator`: Единая точка арбитража (`embedded` с учётом активного `module_id` vs `smtc`), обогащение `MediaTrackState` статусом Яндекс.Музыки (`like_state`, `can_like`), дифф-эмиссии `bus.media_state_changed` и маршрутизация `bus.media_action_requested`, `bus.media_seek_requested`, `bus.media_source_selected`, `bus.media_secrets_updated`.
- `settings_tab.py` (`MediaSettingsTab`, `MediaServiceDialog`): Вкладка настроек медиа-хаба с переключателями модулей (`disabled_modules`), управлением сервисами и диалогом добавления пользовательских веб-модулей (`web:<id>`, URL/ID-валидация, иконка, `accent_color`, `register_as_module`), проверкой cookies домена и write-only вводом OAuth-токена Яндекс.Музыки в Windows DPAPI (`core/secret_store.py`).
- `web_profile.WebProfileManager`: Изолированный постоянный профиль Chromium `%LOCALAPPDATA%/DuckDock/web_profile` с инжекцией `resources/js/media_bridge.js` и скриптов блокировки рекламы, проверкой статуса cookies по домену и отслеживанием авторизации.
- `interceptor.AdBlockInterceptor`: Сетевой фильтр (`QWebEngineUrlRequestInterceptor`), блокирующий трекеры и рекламу.
- `widgets.mini_media_bar.MiniMediaBar`: Сенсорный виджет управления медиа в сайдбаре (64×54px) с бегущей строкой `MarqueeLabel` и кнопками ⏮ ⏯ ⏭.
- `view.WebAppView(TouchModuleView)` (алиасы `YouTubeMediaView` / `MediaHubView` / `YouTubeView`): Параметризованный `WebAppSpec`-контейнер с ленивым созданием `QWebEngineView` при первом `showEvent()` / `ensure_loaded()`, автоперезагрузкой по `bus.media_auth_updated`, ответом на `bus.media_refresh_requested` и поддержкой динамических модулей `web:<id>`.

### `modules.deck` — Сенсорная макро-панель DuckDeck v0.6.4

- `models.py`: Pydantic V2 модели конфигурации DuckDeck (`DeckRootConfig`, `DeckPageConfig`, `DeckButtonConfig`, `DeckActionConfig`, `SoundSettings`, `AudioActionParams`, `LaunchActionParams`, `SystemActionParams`, `HotkeyActionParams`). Пространство действий сведено к 8 ортогональным примитивам (`hotkey`, `launch`, `audio`, `media`, `text`, `system`, `deck_nav`, `macro`). Прозрачный нормализатор `DeckActionNormalizer` автоматически мигрирует 18+ устаревших типов конфигураций при загрузке. Чистый первый запуск (Factory Default): ровно 1 пустая страница без демо-данных.
- `presets.py`: Реестр эталонных пресетов `ActionPresetsRegistry` (Единый источник правды — SSOT): 7 системных категорий таксономии (саундборд удалён, `macro_sequence` сохранён с `is_wip=True`) с типизированными `base_action`, сериализацией `params` с `exclude_none=True`, цветами акцента и `status_source`. Устаревший `actions_registry.py` переведен на фасад над `ActionPresetsRegistry.get_categories_dto()`.
- `custom_library.py` (`CustomLibraryStorage`): Хранилище пользовательской библиотеки (`CustomTabConfig`, `CustomButtonPreset`, `CustomLibraryData`) с атомарным чтением/записью (`.tmp` + `os.replace`) в `config/deck_custom_library.json` изолированно от системных пресетов.
- `action_dispatcher.DeckActionDispatcher`: Асинхронный диспетчер задач в пуле `QThreadPool` на базе чистого `match-case` по 8 базовым примитивам с антидребезгом (250 мс), сторожевым таймером (5000 мс), режимом заглушек `simulation_mode` и изоляцией COM-аудио. Маршрутизация навигации `next_page` / `prev_page` / `folder_back` через `DeckNavExecutor` с безопасным фолбэком.
- `sound_engine.DeckSoundEngine`: Звуковой движок интерфейса (Zero-Latency Audio) на базе `PySide6.QtMultimedia.QSoundEffect` с предзагрузкой семплов в RAM (tap, page_switch, offline/error, online/success), регулировкой громкости, поддержкой индивидуального `sound_override` и предпрослушкой `preview_sound`.
- `actions/`:
  - `hotkey_sender.py`: Аппаратные скан-коды `SendInput` (`KEYEVENTF_SCANCODE`) с восстановлением фокуса целевого окна.
  - `process_launcher.py`: Detached-запуск процессов и URL-схем (`CREATE_NO_WINDOW`, `DETACHED_PROCESS`).
  - `http_client.py`: Неблокирующие REST-запросы к локальным сервисам (Home Assistant, OpenRGB, OBS).
  - `screen_capture.py`: Захват экрана 1 (2560×1440) через `QScreen` / `BitBlt` в буфер обмена.
- `widgets/`:
  - `deck_button.py` (`DeckButtonWidget`): Сенсорный тайл 174×168 px с полиморфным рендерингом `_render_icon()` (`QPixmap` для кастомных PNG/SVG иконок и фолбэк на Unicode/эмодзи), тактильной анимацией вдавливания (+2 px), защитой от дребезга, шейком ошибки, авто-сбросом при горизонтальном сдвиге $|dx| \ge 20$ px и подавлением ложных кликов.
  - `deck_grid.py` (`DeckGrid`): Сетка 944×372 px (2 строки × 5 колонок = 10 кнопок), плавная Fade-In анимация (160 мс) при смене страниц.
  - `interactive_panel.py` (`DeckInteractivePanel`): Нижняя панель 920×216 px из 3 секций:
    - Левая (280 px): медиа-пульт (обложка, `MarqueeLabel`, кнопки ⏮ ⏯ ⏭).
    - Центральная (360 px): часы HH:mm, дата, сенсорный трек свайпа и `DotPagingWidget` (● ○ ○) с кинетической анимацией активной точки (220 мс, OutCubic) и световой вспышкой шевронов.
    - Правая (280 px): мини-датчики CPU/GPU, бегущий `NotificationTicker` (3с затухание) и сенсорная кнопка настроек ⚙.
  - `swipe_detector.py` (`DeckSwipeDetector`): Кинематический сенсорный детектор 1-пальцевого свайпа ($dt \le 600$ мс, $|dx| \ge 60$ px, $|dx| > 1.5 \cdot |dy|$) с изоляцией от глобального 2-пальцевого фильтра `TouchCursorFilter`.
- `view.DeckView(TouchModuleView)`: Сенсорный экран 944×600 px (формула: $12 + 168 + 12 + 168 + 12 + 216 + 12 = 600$ px), двусторонняя реактивность пагинации (`deck_page_changed`), перелистывание страниц свайпом, кликом по точкам и через действия `deck_nav`.

### `modules.deck.editor` — Визуальный конфигуратор DuckDeck (WYSIWYG Configurator)

- `manager.py` (`DeckEditorManager`):
  - Потокобезопасный синглтон-менеджер жизненного цикла окна конфигуратора (`open_editor()`, `get_instance()`, `close_editor()`).
  - Центрирование окна (1080×740) в доступной рабочей области `primaryScreen` (27" dGPU).
  - Сохранение архитектурного инварианта Stealth Focus: `parent=None`, независимое top-level окно ОС, не передающее фокус тачскрину.
- `adapter.py` (`DeckConfigAdapter`):
  - Двусторонний адаптер трансляции моделей Pydantic v2 (`DeckRootConfig`, `DeckButtonConfig`) и презентационных `ButtonSlotDTO` со 100% сохранением расширенных полей (`status_source`, `color_accent`, `sound_override`, `toggle_action`) и поддержкой 8 базовых примитивов.
  - Методы `load_page_slots()` и `apply_slots_to_page()` с полной изоляцией многостраничной структуры (Pages 1..N).
  - Атомарное сохранение `save_deck_config_atomic()`: безопасная запись в `.tmp` со сбросом системных буферов (`os.fsync`), создание `.bak` и атомарная замена через `os.replace()`.
- `window.py` (`DeckEditorWindow(QMainWindow)`):
  - Главное окно конфигуратора (1080×740, min 960×640), центрирование на основном 27" экране.
  - Двухпанельная компоновка на базе `QSplitter(Qt.Horizontal)` с пропорцией 70/30 (рабочая область 756 px / каталог действий 324 px, `childrenCollapsible=False`).
  - Реактивный протокол Localization-First: метод `retranslate_ui()`, каскадный перевод дочерних компонентов и подписка на `bus.language_changed`.
  - Публичный API слотов-плейсхолдеров: `set_header_bar()`, `set_canvas_widget()`, `set_pagination_bar()`, `set_inspector_widget()`, `set_action_drawer()`.
  - Поддержка истории отмены `QUndoStack` (Undo/Redo), индикация несохраненных изменений `_is_dirty` и безопасный `closeEvent`.
- `styles.py`:
  - Дизайн-система Dark Obsidian: палитра (`#0f0f11`, `#18181b`, `#222227`, `#27272a`, `#3f3f46`, `#71717a`, `#9ca3af`, `#f4f4f5`, акценты `#0078d4`, `#38bdf8`, семантические `#10b981`, `#ef4444`).
  - Полная таблица стилей `EDITOR_MAIN_QSS` (окно, сплиттер 2px, выпадающие списки `QComboBox`, всплывающие меню, карточки, инпуты, тултипы, скроллбары 6px).
  - Безопасная функция Win32 DWM `apply_immersive_dark_titlebar(window)` с защитой от `OSError`.
  - Фасад применения темы `apply_editor_theme(window)`.
- `dto.py`:
  - Презентационные DTO структуры: `ButtonSlotDTO`, `TouchbarMediaDTO`, `TouchbarClockDTO`, `TouchbarTelemetryDTO`, `ActionItemDTO`, `ActionCategoryDTO`.
  - Метод `ActionItemDTO.get_title()` с поддержкой локализации через `t(self.title_key)`.
  - Двуязычные списки `keywords` (RU/EN) для моментальной фильтрации действий.
- `presets/`:
  - Реестр `ActionPresetsRegistry` с генерацией категорий пресетов для `ActionLibraryDrawer` и быстрого выпадающего меню «⚡ Шаблоны...».
- `widgets/`:
  - `header_bar.py` (`EditorHeaderBar`): Верхняя панель 52 px с селекторами устройств (`DeviceComboBox`) и профилей (`ProfileComboBox`), сохранением `userData` и каскадным `retranslate_ui()` без сброса `currentIndex`.
  - `deck_canvas.py` (`DeckCanvasWidget`): Холст макро-панели (сетка 2×5 из 10 ячеек `EditorGridCell` 80×80 px и полоса тачбара из 3 секций `TouchbarSectionWidget`). Поддержка Drag-and-Drop назначения пресетов и обмена слотов.
  - `grid_cell.py` (`EditorGridCell`): Интерактивная ячейка сетки с поддержкой состояний `empty` (`+`), иконки, заголовка, категории, цвета акцента и бейджа статуса.
  - `touchbar_section.py` (`TouchbarSectionWidget`): Интерактивный блок тачбара (Media, Clock, Telemetry).
  - `pagination_bar.py` (`PageNavigationBar`): Нижняя панель пагинации 36 px со стрелками и точечными индикаторами (`● ○ ○`).
  - `property_inspector.py` (`KeyPropertyInspector`): Инспектор свойств на базе `QStackedWidget` в карточном стиле Dark Obsidian v2 (`border: 1px solid BORDER_SURFACE_1`, `border-radius: 10px`) с бюджетом высоты `INSPECTOR_HEIGHT = 260 px`.
  - `button_property_form.py`:
    - `ButtonPropertyForm`: Комбобокс выбора 8 чистых примитивов (`hotkey`, `launch`, `audio`, `media`, `text`, `system`, `deck_nav`, `macro`), кнопка сохранения в библиотеку `⭐` (`btnSaveToLibrary`, `Qt.NoFocus`), компактные подформы параметров высотой `INPUT_HEIGHT = 28 px` (`HotkeySubform`, `LaunchSubform`, `AudioSubform` с DI-списком аудиоустройств через `set_audio_devices()`, `MediaSubform`, `TextSubform`, `SystemSubform`, `DeckNavSubform`, `MacroSubform`, `UnconfiguredSubform`).
    - Прямая маршрутизация `stack_idx` строго по `action_type` (`0..7`) и `unconfigured` (`8`) без legacy-эвристик; `FORM_LABEL_WIDTH = 96` (отсутствие обрезки «Живой статус:» / «Параметры:»), симметричная строка 3 без layout-сдвигов, `formVerticalSeparator` и `feedbackSeparator`.
    - `ColorAccentPicker`: Компактный стрип свотчей шириной `82 px` (свотчи `14 px`, шаг `3 px`) под плитку превью `84 px`.
  - `action_drawer.py` (`ActionLibraryDrawer`) & `action_item.py` (`ActionItemWidget`): Панель каталога пресетов с кнопкой `+ Вкладка` (`btnAddTab`), строкой поиска `ActionSearchBar` и аккордеоном системных категорий (`ActionPresetsRegistry`) + пользовательских вкладок (`CustomLibraryStorage`). Поддержка контекстного меню переименования/удаления вкладок и карточек, WIP-маркировки (`macro_sequence`) и полного Drag-and-Drop пользовательских кнопок на холст.
  - `Pure DND Invariant`: Назначение пресетов на кнопки холста производится строго через Drag & Drop. Клик по карточке в шторке нейтрализован (No-Op), исключая случайную перезапись выделенного или свободного слота. При Drop карточки на ячейку холста выполняется автоматическое выделение слота в `KeyPropertyInspector`.
  - Дорожные карты и архивация: Исторические планы `edit_action.md` и `edit_deckv2.md` перемещены в архив `.md/.archive/deck/`. Актуальные дорожные карты разработки: `.md/deck/edit_atrib1.md` (стабилизация ядра и типов) и `.md/deck/edit_atrib2.md` (спецификация и редизайн инспектора).

### `modules.peripherals` — Монитор заряда беспроводной периферии

- `models.py`: Pydantic v2 DTO `PeripheralBatteryInfo`, перечисления `PeripheralCategory` (`mouse`, `keyboard`, `headset`, `gamepad`, `other`) и `BatteryProviderType` (`pnp`, `xinput`, `gatt`, `hid`).
- `providers/`:
  - `pnp_provider.py` (`PnpBatteryProvider`): чтение уровня заряда из Windows PnP (`DEVPKEY_Device_BatteryLevel`) и BLE-устройств.
  - `xinput_provider.py` (`XInputBatteryProvider`): опрос геймпадов через `XInputGetBatteryInformation`.
  - `gatt_provider.py` (`GattBatteryProvider`): асинхронный WinRT BLE GATT опрос сервиса батареи (`0x180F` / `0x2A19`).
  - `hid_provider.py` (`HidVendorBatteryProvider`): вендорный HID Feature/Output Report опрос 2.4 ГГц мышей (включая **Ajazz AJ159 Apex**).
- `service.py` (`PeripheralsService`): агрегация провайдеров, дедупликация по `device_key`, фильтрация скрытых устройств и алиасов из `PeripheralsConfig`, трекинг низкого заряда и трансляция `bus.peripherals_updated` / `bus.peripherals_alert_sound_requested`, а также метод мгновенной выдачи кэша известных устройств при открытии настроек.
- `widgets/`:
  - `battery_card.py` (`BatteryCard`), `battery_panel.py` (`BatteryPanel` для `ShowcaseView`), `battery_badge_strip.py` (`BatteryBadgeStrip` для `DeckRightSection` и `PeripheralsSensorsWidget` для `SensorsView` через слоты расширений `core.module_registry`).
- `settings_tab.py` (`PeripheralsSettingsTab`): вкладка в `SettingsCenterWindow` для настройки порога, интервала, звука, категорий, алиасов и скрытия устройств.

### `modules.settings` — Управление конфигурацией и Единый центр настроек

- `config.py`: Re-export фасад над `core/config_schema.py` (`AppConfig`, `DisplayConfig`, `StealthConfig`, `PeripheralsConfig`, `load_config()`, `save_config()`).
- `center/`:
  - `manager.py` (`SettingsCenterManager`): потокобезопасный синглтон-менеджер окна настроек на основном 27" мониторе (Parentless Stealth Focus), включая `refresh_tab(tab_index, factory)` для безопасного пересоздания открытой вкладки при Dev Hot-Reload.
  - `window.py` (`SettingsCenterWindow`, 1160×760): единый центр настроек с левой навигацией на **7 вкладок** в порядке `SETTINGS_TAB_ORDER` (`media`, `telemetry`, `deck`, `audio`, `general`, `peripherals`, `duckmain`), отслеживанием `dirty`-состояния и атомарным сохранением без гонок lost-update.
  - `general_tab.py` (`GeneralSettingsTab`): двухколоночная панель настроек (`grp_system` + `grp_dimmer`, `grp_display` + `grp_stealth`, `grp_diagnostics`), редактирование языка, автозагрузки (`is_windows_autostart_enabled()`), `ui_shell_mode`/`ui_theme`, процентного диммера с превью (`dimmer_preview_requested`), Stealth-пресетов (`mouse_barrier_enabled`), спойлера `fallback_geometry`, диагностики и сброса к дефолтам; виджет `_DisplayTopologyPreview` (`modules/settings/widgets/display_topology.py`).
  - `duckmain_tab.py` (`DuckMainSettingsTab`): размер и закреплённые слоты дока, видимость модулей на главном экране (`hidden_home_modules`), выбор/копирование обоев (`wallpaper_path`), окна/тайлинг и таблица `TrackedAppConfig` (с сохранением `base.ui_shell_mode` и `base.ui_theme` без гонок).

### `modules.media.music_view`, `ui.dashboard` & `ui.home_view` — Экран «Музыка», Dashboard и рабочий стол DuckMain

- `ui/dashboard_view.py` + пакет `ui/dashboard/` (`styles.py`, `now_playing_card.py`, `quick_deck_card.py`, `telemetry_card.py`): Split View 55%/45% (`NowPlayingCard`, `QuickDeckCard`, `TelemetryPeripheralsCard`). `QuickDeckCard` полностью изолирован от `modules.deck.*` и взаимодействует с `DeckView` через `EventBus` (`deck_snapshot_requested`, `deck_snapshot_updated`, `deck_action_requested`, `deck_action_started`, `deck_action_finished`) или провайдер `deck_provider` из `ModuleContext` (с резервным чтением JSON). В `DashboardView` оставлены компоновка, свайп-навигация, Dual-Theme, `retranslate_ui()` и `cleanup()`.
- `modules/media/music_view.py` (`MusicView(TouchModuleView)`): экран SMTC Now Playing (обложка 160×160, бейдж источника, транспорт `⏮ ⏯ ⏭`, переключатели `Auto / Web / SMTC`, список SMTC-сессий), взаимодействующий через `EventBus` с соблюдением Sibling Isolation. В `ui/music_view.py` оставлен совместимый re-export shim.
- `ui/home_view.py` (`HomeView(TouchModuleView)`): рабочий стол 4×2 со сквирклами `AppSquircleTile` (`96×96 px`, векторные SVG-иконки `resources/icons/apple/*.svg`), фильтрацией `hidden_home_modules`, чистыми плитками `telemetry`/`audio` и кэшированной отрисовкой пользовательских обоев (`KeepAspectRatioByExpanding` + crop, fallback на `pal.wallpaper_gradient`).

### `ui.showcase_view` & `ui.dev_module_runner` — Диагностика подсистем, Dev Hot-Reload и изолированный раннер

- `showcase_view.py` (`ShowcaseView(TouchModuleView)`): Экран витрины диагностики подсистем и инвариантов DuckDock (DPI, Stealth Touch Guardian, Borderless Tiling, QoL Services, ночной режим/диммер) с интегрированной сенсорной карточкой выбора языка интерфейса (`btn_lang_ru` / `btn_lang_en`), визуальной подсветкой активного языка (`active="true"`), атомарным сохранением в `config.json`, мгновенной сменой локали всего приложения через `bus.language_changed`, а также секцией **Dev Hot-Reload** (`cmb_reload_module`, `btn_reload_module`, `lbl_reload_status` с `Qt.NoFocus` и RU/EN i18n), отправляющей `bus.module_reload_requested` и отображающей результат `bus.module_reload_finished`.
- `dev_module_runner.py` (`DevModuleRunnerWindow(QMainWindow)`, `create_dev_module_runner()`, `get_available_dev_module_ids()`): Облегчённое изолированное dev-окно (`944×600`, `Qt.WA_ShowWithoutActivating`, `Qt.NoFocus`) для запуска одного модуля через `python main.py --module <module_id>` с верхней панелью быстрого релоада (`ModuleHost.reload_module()`) без старта полного `MainWindow`.

---

## 4. Слой фундамента ядра (`core/`)

- `theme.py`: Единая дизайн-система и Dual-Theme (`THEME_OBSIDIAN`, `THEME_DUCKMAIN`, `ThemePalette`, `get_theme()`), токены `SURFACE_0_CANVAS..3_HOVER`, `BORDER_*`, `TEXT_*`, `RADIUS_SQUIRCLE = 22`, `RADIUS_SQUIRCLE_SM = 13`, `TOUCH_MIN_SIZE = 44`, `apply_touch_scroll(scroll_area)` и QSS-генераторы `build_dock_qss` (`#duckmain_dock`), `build_popover_qss`, `build_dashboard_card_qss`, `build_home_qss` (`#duckmain_home_view`).
- `color_utils.py`: Извлечение адаптивной тёмной палитры из `QPixmap` (`CoverPalette`, `extract_cover_palette()`, `default_cover_palette()`) через уменьшение до `24×24 QImage` в HSV с fallback на токены `core/theme.py`.
- `secret_store.py`: Защищённое локальное хранилище секретов на базе Windows DPAPI (`CryptProtectData`/`CryptUnprotectData` в `%APPDATA%\DuckDock\secrets.dpapi`) для `YANDEX_MUSIC_TOKEN_KEY`, с авто-миграцией `migrate_yandex_token_from_config()`.
- `module_registry.py`: Декларативный реестр модулей (`MODULE_REGISTRY`, `ModuleDescriptor` с `icon_path`, `SIDEBAR_MODULES` (7 вкладок `0..6`: `youtube`, `youtube_music`, `twitch`, `telemetry`, `deck`, `audio`, `showcase`), `HOME_MODULES` (9 элементов), `SETTINGS_MODULES`, `SETTINGS_TAB_ORDER`), хелперы `is_module_enabled()`, `resolve_resource_path()` и `to_relative_resource_path()` (dev + `sys._MEIPASS`) и реестр слотов расширений (`register_extension_widget` / `create_extension_widget`).
- `module_host.py`: Контейнер жизненного цикла модулей (изолирован в `core/`, без импортов `ui/` и `modules/`):
  - `ModuleContext`: доступ к `AppConfig`, `bus` и реестру сервисов/провайдеров (`register_service()`, `get_service()`, `has_service()`, `service_names()`, идемпотентный `cleanup_services()`).
  - `ModulePlugin` (алиас `ModuleFactorySpec`): декларативная спецификация модуля (`module_id`, `view_factory`, `settings_tab_factory`, `service_factory`, `service_name`, `supports_hot_reload`, `lazy_mount`, `settings_tab_id`).
  - `ModuleHost`: регистрация плагинов с защитой от дублей (`register_plugin()`), управление сервисами (`ensure_service()`, `ensure_all_services()`), монтирование view с принудительной проверкой `Qt.NoFocus` и поддержкой `respect_lazy` (`mount_view()`, `mount_eager_views()`), регистрация вкладок настроек (`register_settings_tabs()`, `resolve_settings_tab_id()`), `unmount()`, управляемый Dev Hot-Reload `reload_module(module_id, *, stack_widget=None, bootstrap_fn=None, settings_tab_updater=None) -> tuple[bool, str]` (проверка `supports_hot_reload` — `False` для `media`/`youtube`/`youtube_music`/`twitch`/`telemetry` и `True` для `audio`/`deck`/`peripherals`/`duckmain`; синхронный `cleanup()` и удаление старого view; очистка `sys.modules` строго для `modules.<pkg>.*` с защитой `core.*`, `ui.*`, `EventBus`, `modules.bootstrap`; повторный `bootstrap_fn`, обновление вкладки настроек, монтирование с `Qt.NoFocus`, вызов `retranslate_ui()` и `apply_theme()`) и централизованный `cleanup_all()`.
- `config_schema.py` & `settings_base.py`: Базовые схемы `AppConfig` (`ui_shell_mode`, `ui_theme`, `disabled_modules`, `StealthConfig.mouse_barrier_enabled`, `DuckMainConfig` с `hidden_home_modules` и `wallpaper_path`, `MediaServiceConfig` с `icon_path`/`accent_color`/`register_as_module`, `TrackedAppConfig` с `exe_path`/`icon_path`/`show_on_home`/`pin_to_dock`/`launch_on_click` и миграцией `tab_index in (5, 6) -> 7, 8`), хелперы `resolve_config_path()`, `resolve_config_dir()` и `resolve_wallpaper_path()`, `@model_validator(mode="before")` для обратной совместимости старых `config.json` (`dockplay`/`carplay` → `duckmain`) и контракт вкладок `BaseSettingsTab`.
- `widgets/` (`core/widgets/`): Переиспользуемые тач-примитивы `SparklineWidget`, `TouchSlider`, `MarqueeLabel` (в `ui/widgets/` сохранены re-export шимы).
- `dpi.py`: Инициализация Per-Monitor DPI Awareness V2 (`SetProcessDpiAwarenessContext(-4)`) и диагностика `get_dpi_awareness_status() -> str`.
- `i18n/`: Полнофункциональный движок интернационализации и локализации (I18n):
  - `manager.py` (`I18nManager`): Потокобезопасный синглтон с предзагрузкой словарей `locales/*.json` в плоскую хэш-таблицу dot-notation ($O(1)$ поиск), симметричным fallback-каскадом (RU <-> EN -> raw_key) и защищенным форматтером `SafeFormatter`.
  - `plural.py`: Вычисление грамматических форм множественных чисел для RU (`one`, `few`, `many`) и EN (`one`, `other`).
  - Экспорт функций быстрого доступа `t(key, **kwargs)` и `tp(key, count, **kwargs)`.
- `event_bus.py`: Централизованная шина сигналов Qt `bus`, структурированная по 10 доменам (`SIGNAL_DOMAINS`, `get_signal_domain()`) с контрактами «Источник → Подписчики»:
  - `navigation` (`tab_changed`, `shell_mode_changed`, `theme_changed`, `open_app_requested`, `home_requested`, `dashboard_toggle_requested`, `open_settings_requested`, `external_window_tiled`);
  - `dimmer` (`dimmer_opacity_changed`, `dimmer_toggle_requested`, `dimmer_preview_requested`);
  - `focus_input` (`input_lock_toggled`, `touch_detected`, `primary_focus_lost`);
  - `audio` (`master_volume_changed`, `session_volume_changed`, `playback_device_changed`, `mic_mute_changed`, `audio_command_requested`);
  - `media` (`media_state_changed`, `media_action_requested`, `media_seek_requested`, `media_session_volume_changed`, `media_sessions_updated`, `embedded_sources_updated`, `media_source_selected`, `media_refresh_requested`, `media_auth_updated`, `media_secrets_updated`);
  - `telemetry` (`sensors_updated`);
  - `deck` (`deck_notification`, `deck_page_changed`, `deck_config_updated`, `deck_action_requested`, `deck_action_started`, `deck_action_finished`, `deck_snapshot_requested`, `deck_snapshot_updated`);
  - `peripherals` (`peripherals_updated`, `peripherals_refresh_requested`, `peripherals_snapshot_requested`, `peripherals_alert_sound_requested`);
  - `config_i18n` (`language_changed`, `app_config_updated`, `media_config_updated`, `telemetry_config_updated`, `audio_config_updated`, `peripherals_config_updated`);
  - `lifecycle` (`module_reload_requested`, `module_reload_finished`).
  - Диагностический трекер подписок (`connectNotify`/`disconnectNotify` + `QObject.receivers(SIGNAL(...))`): `get_receiver_count()`, `snapshot_subscriptions()`, `diff_subscriptions()`, `get_subscription_stats()`, `reset_tracker_stats()`, `enable_tracker()`, интегрированный с `ModuleHost.reload_module()`.
- `focus_guardian.py`: Защита от перехвата фокуса и восстановление курсора мыши (`WS_EX_NOACTIVATE`, `SetWinEventHook`).
- `mouse_barrier.py`: Аппаратный барьер курсора мыши (`ClipCursor`) с автоопределением физических границ основного монитора (`MonitorFromPoint` / `GetMonitorInfoW`, защита от искажения DPI-масштабом Qt) и переприменением границ (`set_primary_rect`) для предотвращения случайного вылета на второй экран.
- `touch_filter.py`: Перехват сенсорных касаний и движок двухпальцевого вертикального свайпа (Swipe Engine).
- `window_manager.py`: WinAPI фасад управления внешними окнами, удаление рамок и тайлинг на 944×600.
- `ui_base.py`: Базовый класс экранов `TouchModuleView(QWidget)` с `Qt.NoFocus`, автоматической подпиской на `bus.language_changed`, виртуальным методом `retranslate_ui()` и гарантированной отпиской в `cleanup()`.

---

## 5. Общие сенсорные виджеты (`ui/widgets/`)

- `sparkline.py` (`SparklineWidget`): Отрисовка графиков телеметрии на `QPainter` с кривыми Безье и адаптивной палитрой (Cyan/Amber/Crimson).
- `touch_slider.py` (`TouchSlider`): Сенсорный слайдер громкости с `Qt.NoFocus` и мгновенным расчетом позиции касания `sliderValueFromPosition`.
- `marquee_label.py` (`MarqueeLabel`): Бегущая строка для длинных названий треков с плавной анимацией по таймеру.
