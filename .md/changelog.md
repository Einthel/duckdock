# Changelog: DuckDock / TouchWM

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.7.9] - 2026-12-06

### Added

- **Систематизация `EventBus` и диагностический трекер подписок (`core/event_bus.py`, `core/module_host.py`)**:
  - Сигналы `EventBus` сгруппированы по 10 доменам (`SIGNAL_DOMAINS`, `get_signal_domain()`) с контрактами «Источник → Подписчики».
  - Добавлен легковесный трекер подписок на базе `connectNotify` / `disconnectNotify` и `QObject.receivers(SIGNAL(...))`: `get_receiver_count()`, `snapshot_subscriptions()`, `diff_subscriptions()`, `get_subscription_stats()`, `reset_tracker_stats()`, `enable_tracker()`.
  - В `ModuleHost.reload_module()` добавлена диагностика роста подписок `EventBus` после горячей перезагрузки с предупреждением в лог при обнаружении утечек.
- **Тесты (`tests/core/test_event_bus_and_architecture.py`)**:
  - Добавлены AST-проверка отсутствия импортов `ui` / `modules` в `core/`, проверка 100% покрытия сигналов `EventBus` в `SIGNAL_DOMAINS` и тест трекера подписок `diff_subscriptions()` (итого **744 passed** в `pytest tests/`, `test_i18n_linter.py` = 6/6, `ruff check .` = 0).

### Changed

- **Миграция тестов на прямые импорты `modules.*`**:
  - Переведены оставшиеся ссылки с legacy-шимов `core.*` на `modules.audio.service`, `modules.deck.actions.*`, `modules.media.interceptor` и `modules.media.web_profile` в `tests/modules/`.

### Removed

- **Удаление legacy-шимов из `core/` (Релиз 4 `.md/module_fix.md`)**:
  - Удалены 18 переходных шимов (`core/audio_manager.py`, `core/hardware_monitor.py`, `core/aida_reader.py`, `core/telemetry_*.py`, `core/web_*.py`, `core/deck/*`); правило зависимостей `ui -> modules -> core` соблюдается на 100%.

### Fixed

- **Стабилизация `cleanup()` и изоляции тестов**:
  - Добавлен вызов `super().cleanup()` в `AudioMixerView.cleanup()` и `SensorsView.cleanup()`.
  - Добавлено корректное завершение виджетов верхнего уровня и `app.shutdown()` в сессионной фикстуре `qapp` (`tests/conftest.py`).
  - Тест `test_winrt_import_does_not_require_windows_media_package` переведён на изолированную загрузку модуля без `importlib.reload(smtc_bridge)`.

## [0.7.8] - 2026-12-06

### Added

- **Декомпозиция `DashboardView` и перенос `MusicView` (Релиз 3 `.md/module_fix.md`)**:
  - **Пакет `ui/dashboard/` (`styles.py`, `now_playing_card.py`, `quick_deck_card.py`, `telemetry_card.py`)**:
    - Карточки `NowPlayingCard`, `QuickDeckCard`, `TelemetryPeripheralsCard` и общие QSS/утилиты вынесены из монолитного `ui/dashboard_view.py` (1769 → 195 строк).
  - **Сигналы `EventBus` для `QuickDeckCard` (`core/event_bus.py`, `modules/deck/view.py`)**:
    - Добавлены сигналы `deck_action_requested(dict)`, `deck_action_started(str)`, `deck_action_finished(str, bool, str)`, `deck_snapshot_requested()`, `deck_snapshot_updated(dict)`.
    - `DeckView` подключён к `deck_action_requested` и `deck_snapshot_requested`, публикует снимки и статусы исполнения макросов в шину.
  - **Тестирование**: добавлены AST-проверка отсутствия прямых импортов `modules.*` в `ui/dashboard*`, интеграционный тест `QuickDeckCard` ↔ `DeckView` через `EventBus` и проверка `cleanup()` `QuickDeckCard` (итого **742 passed** в `pytest tests/`, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Changed

- **Перенос `MusicView` (`modules/media/music_view.py`, `ui/music_view.py`)**:
  - Реализация `MusicView` и `build_music_qss` перенесена в `modules/media/music_view.py` (и реэкспортирована в `modules/media/__init__.py`); в `ui/music_view.py` оставлен тонкий re-export shim.
- **Изоляция `DashboardView` (`ui/dashboard_view.py`, `ui/main_window.py`)**:
  - Убраны все прямые импорты `modules.deck.*` из `ui/dashboard_view.py` и `ui/dashboard/`; взаимодействие `QuickDeckCard` переведено на `EventBus` и опциональный `deck_provider` из `ModuleContext`.

### Fixed

- Изолирован `SmtcBridge.start` в `tests/integration/test_deck_integration.py` для исключения влияния живых медиа-сессий ОС на последующий `test_i18n_hot_reload_end_to_end`.

## [0.7.7] - 2026-12-06

### Added

- **Изолированный dev-раннер `--module <id>` и управляемый Dev Hot-Reload (Релиз 2 `.md/module_fix.md`)**:
  - **Управляемый `ModuleHost.reload_module()` (`core/module_host.py`)**:
    - Реализована горячая перезагрузка pure-Python модулей с проверкой `supports_hot_reload` (`False` для `media`, `youtube`, `youtube_music`, `twitch`, `telemetry`; `True` для `audio`, `deck`, `peripherals`, `duckmain`), синхронным вызовом `cleanup()`, удалением старого виджета из `QStackedWidget` и очисткой `sys.modules` строго для пакета `modules.<pkg>.*` с жёсткой защитой `core.*`, `ui.*`, `EventBus` и `modules.bootstrap`.
    - После повторного импорта и `bootstrap_fn` выполняется обновление открытой вкладки настроек через `SettingsCenterManager.refresh_tab()`, повторное монтирование с гарантией `Qt.NoFocus`, вызов `retranslate_ui()` и `apply_theme()`.
  - **Изолированный dev-раннер `ui/dev_module_runner.py` и CLI `main.py --module <module_id>`**:
    - Добавлен CLI-флаг `--module <module_id>` в `main.py` для запуска облегчённого окна `DevModuleRunnerWindow` (`944×600`, `Qt.WA_ShowWithoutActivating`, `Qt.NoFocus`) с панелью быстрого релоада одного модуля.
  - **Сигналы `EventBus` и dev-секция `ShowcaseView` (`core/event_bus.py`, `ui/showcase_view.py`, `locales/ru.json`, `locales/en.json`)**:
    - В `EventBus` добавлены сигналы `module_reload_requested(str)` и `module_reload_finished(str, bool, str)`.
    - В `ShowcaseView` добавлена карточка Dev Hot-Reload модулей (`cmb_reload_module`, `btn_reload_module`, `lbl_reload_status`) с `Qt.NoFocus` и 100% двуязычной локализацией RU/EN.
  - **Тестирование**: добавлен набор `tests/core/test_module_hot_reload.py` (**7 новых тестов**; итого **739 passed** в `pytest tests/`, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Changed

- **Поддержка живого обновления вкладок и интеграция релоада в `MainWindow` (`modules/settings/center/manager.py`, `ui/main_window.py`)**:
  - В `SettingsCenterManager` добавлен метод `refresh_tab(tab_index, factory)` для безопасного пересоздания открытой вкладки настроек после `reload_module()`.
  - `MainWindow` подключён к `bus.module_reload_requested` и транслирует результат в `bus.module_reload_finished`.

## [0.7.6] - 2026-12-06

### Added

- **Архитектурный фундамент `ModuleHost` и `modules/bootstrap.py` (Релиз 1 `.md/module_fix.md`)**:
  - **Контейнер жизненного цикла модулей (`core/module_host.py`)**:
    - Реализованы `ModuleContext` (доступ к `AppConfig`, `bus`, реестр сервисов/провайдеров уровня оболочки `register_service()`, `get_service()`, `cleanup_services()`), декларативный контракт `ModulePlugin` (алиас `ModuleFactorySpec`: `view_factory`, `settings_tab_factory`, `service_factory`, `service_name`, `supports_hot_reload`, `lazy_mount`, `settings_tab_id`) и `ModuleHost` (`register_plugin()`, `ensure_service()`, `ensure_all_services()`, `mount_view()` с гарантией `Qt.NoFocus` и поддержкой `respect_lazy`, `mount_eager_views()`, `register_settings_tabs()`, `unmount()`, `cleanup_all()`).
    - Реализована интеграция с `core/module_registry.py` (`resolve_settings_tab_id` через `MODULES_BY_ID`) при строгом соблюдении The Dependency Rule (`core/` не импортирует `ui/` и `modules/`).
  - **Реестр инициализации встроенных модулей (`modules/bootstrap.py`)**:
    - Вынесена регистрация всех встроенных модулей (`media`, `youtube`, `youtube_music`, `twitch`, `telemetry`, `deck`, `audio`, `peripherals`, `duckmain`), их сервисов (`media_service`, `audio_manager`, `peripherals_service`) и фабрик вкладок настроек в `bootstrap_builtin_modules()`.
    - В `ModuleContext` зарегистрированы провайдеры `audio_devices_provider` и `custom_web_view_factory`.
  - **Тестирование**: добавлены unit-тесты `tests/core/test_module_host.py` (**6 новых тестов**; итого **732 passed**, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Changed

- **Разгрузка `ui/main_window.py` и отделение сервисов от View**:
  - `MainWindow._init_ui()`, `_cleanup()` и регистрация вкладок в `SettingsCenterManager` переведены на `ModuleHost` и `bootstrap_builtin_modules()` с сохранением eager mount по умолчанию для активных `SIDEBAR_MODULES`.
  - Из `ui/main_window.py` удалены прямые импорты конкретных view и `settings_tab` модулей.
  - Получение `audio_manager` и списка устройств вывода (`audio_devices_provider`) для `DeckSettingsTab` отделено от `AudioMixerView` (`self.page_audio`) и переведено на `ModuleContext`.

## [0.7.5] - 2026-12-05

### Added

- **Разделение веб-модулей (`YouTube` / `YouTube Music` / `Twitch`) и единый `MediaService` (`.md/WebMediaHub.md`)**:
  - **Централизованный `MediaService` (`modules/media/service.py`) и арбитраж источников (`modules/media/coordinator.py`)**:
    - Выделен единый владелец `SmtcBridge` и `MediaCoordinator` на уровне `MainWindow` (`MediaService`) с поддержкой регистрации нескольких встроенных веб-источников (`register_embedded_source`, `unregister_embedded_source`).
    - В `MediaCoordinator` добавлен приоритет активного embedded-источника с передачей `module_id` в `bus.media_state_changed` для корректной маршрутизации live-бейджей на `HomeView` и в `DuckMainDock`.
  - **Параметризованный `WebAppView` с ленивой инициализацией (`modules/media/view.py`)**:
    - Введён `WebAppSpec` и компонент `WebAppView(TouchModuleView)` (с сохранением алиасов `YouTubeMediaView` / `MediaHubView` / `YouTubeView`) с отложенным созданием `QWebEngineView` до первого показа (`showEvent` / `ensure_loaded()`), общим `WebProfileManager` и `resources/js/media_bridge.js`.
  - **Раздельный `MODULE_REGISTRY` и фильтрация `disabled_modules` (`core/module_registry.py`, `core/config_schema.py`, `ui/sidebar.py`, `ui/main_window.py`)**:
    - `SIDEBAR_MODULES` расширен до 7 модулей (`0..6`: `youtube`, `youtube_music`, `twitch`, `telemetry`, `deck`, `audio`, `showcase`); `HOME_MODULES` — до 9 элементов (добавлены `youtube`, `youtube_music`, `twitch` с SVG-иконками, `media` переведён в `show_on_home=False`).
    - Добавлены `AppConfig.disabled_modules`, `is_module_enabled()`, автоматическая миграция legacy `tracked_apps` с `tab_index in (5, 6)` в `7, 8` и адаптивная высота кнопок сайдбара.
  - **Пользовательские веб-модули `web:<id>` (`modules/media/settings_tab.py`, `core/config_schema.py`, `ui/main_window.py`)**:
    - `MediaServiceConfig` расширен полями `icon_path`, `accent_color` и `register_as_module`.
    - Добавлен диалог `MediaServiceDialog` с валидацией URL/ID, выбором иконки/цвета, флагом регистрации и проверкой cookies домена; реализовано динамическое создание/удаление `WebAppView` (`web:<id>`) без перезапуска и без коллизий индексов с `tracked_apps`.
  - **Тестирование**: актуализированы интеграционные, UI, i18n и media-тесты; добавлены тесты на ленивую инициализацию `WebAppView`, арбитраж 3 источников, `disabled_modules`, `MediaServiceDialog`, `web:<id>` и `_config_path=None` (**726 passed**, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Fixed

- **Teardown `MediaOAuthDialog` и флаги Chromium (`main.py`, `modules/media/settings_tab.py`)**:
  - Из `QTWEBENGINE_CHROMIUM_FLAGS` в `main.py` удалён конфликтный флаг `--enable-zero-copy` при активном `--disable-gpu-compositing`, устраняющий ошибки `SharedImageManager::ProduceMemory: Trying to Produce a Memory representation from a non-existent mailbox.` при закрытии веб-вью.
  - В `MediaOAuthDialog._cleanup_web_view()` добавлена идемпотентность (`_cleaned_up`), отписка от сигналов `urlChanged`/`loadFinished`, вызов `view.stop()`/`view.hide()` и раздельное `deleteLater()` для `_OAuthWebPage` и `QWebEngineView`; в `closeEvent()` убран дублирующий `self.deleteLater()`.
- **Авторизация и логирование `vk_video` (`modules/media/web_profile.py`)**:
  - В `WebProfileManager.get_account_status()` добавлено явное правило для `vk_video` (домены `vkvideo.ru`, `vk.com`, `id.vk.com`; auth-cookies `remixsid`, `remixsid6`, `remixnsid`, `remixdsid`), чтобы анонимные cookies `vkvideo.ru` не засчитывались как вход в аккаунт.
  - В `_on_cookie_added()` / `_on_cookie_removed()` добавлено логирование `[MediaAuth]` для доменов `vk.com` и `vkvideo.ru` (`_LOGGED_COOKIE_DOMAINS`), а в `tests/modules/media/test_media_settings_tab.py` добавлены unit-тесты на оба исправления.

## [0.7.4] - 2026-12-05

### Added

- **Модернизация вкладки «Общие» Единого центра настроек (`GeneralSettingsTab`, `.md/setting2_fix.md`)**:
  - **Конфигурация, рантайм и ядро (`core/config_schema.py`, `core/event_bus.py`, `core/dpi.py`, `ui/main_window.py`)**:
    - В `StealthConfig` добавлено поле `mouse_barrier_enabled: bool = Field(default=True)` с привязкой `MouseBarrier.enable()` / `disable()` при старте и в `MainWindow._on_app_config_updated()`; в `core/config_schema.py` экспортирован `resolve_config_path`.
    - В `EventBus` добавлен управляющий сигнал `dimmer_preview_requested = Signal(float)`, подключённый к `MainWindow.dimmer.set_dimmer_level(level, animated=True)` с гарантированной отпиской в `_cleanup()`.
    - В `core/dpi.py` добавлена функция диагностики `get_dpi_awareness_status() -> str`.
  - **Интерактивная топология мониторов (`modules/settings/widgets/display_topology.py`)**:
    - Реализован виджет `_DisplayTopologyPreview` для `QGuiApplication.screens()` с поддержкой 1 и 2+ экранов, отрицательных координат, пустого списка экранов, выбором экрана кликом (синхронизация с `cmb_screen_index`) и отпиской от `screenAdded`/`screenRemoved` в `cleanup()`.
  - **Быстрые пресеты, тест диммера и блок диагностики (`modules/settings/center/general_tab.py`, `styles.py`)**:
    - Добавлены пресеты Stealth Focus («Игры / IDE (Stealth)» и «Ввод текста») с автоподсветкой `[active="true"]`, бейджи `⟳ Перезапуск` и helper-тексты под Stealth-опциями.
    - Добавлена кнопка «Тест затемнения (2с)» через `bus.dimmer_preview_requested` с одноразовым `QTimer(2000)` и гарантированным сбросом в `cleanup()`.
    - Добавлена карточка «Конфигурация и диагностика» (`grp_diagnostics`): версия (`importlib.metadata` → `pyproject.toml` → `"dev"`), статус `DPI V2`, `iGPU / CASO`, активный `QScreen` и `DPR`, путь к `config.json`, кнопка «Открыть папку» и «Сбросить настройки» через `_confirm_reset_defaults()`.
    - В `locales/ru.json` и `locales/en.json` добавлены RU/EN ключи `settings.center.general.*` со 100% паритетом.
  - **Тестирование**: актуализированы и расширены `tests/ui/test_general_settings_tab.py`, `tests/ui/test_duckmain_settings_tab.py`, `tests/integration/test_i18n_hot_reload.py`, `tests/integration/test_phase2_prod_integrity.py` и `tests/modules/settings/test_settings_language.py` (**711 passed**, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Changed

- **Двухколоночная приборная панель `GeneralSettingsTab` (`modules/settings/center/general_tab.py`, `duckmain_tab.py`)**:
  - Верхний ряд `1:1` (`grp_system` + `grp_dimmer`) и средний ряд `1:1` (`grp_display` + `grp_stealth`): редактирование `ui_shell_mode` и `ui_theme` перенесено из `DuckMainSettingsTab` в `GeneralSettingsTab` (без гонок сохранения в `build_config()`).
  - Слайдеры диммера переведены на процентную шкалу `0%–95%` с шагом в `%` и конвертацией `% <-> float`; к спинбоксам добавлены суффиксы `px` / `мс` (`ms`).
  - `fallback_geometry` (`X/Y/W/H`) скрыт в сворачиваемый спойлер `btn_fallback_spoiler` рядом с кнопкой `btn_fill_from_screen`, кнопка `btn_test_screen` вынесена в строку `cmb_screen_index`, удалён мёртвый контрол `spn_target_fps` (поле `DisplayConfig.target_fps` сохранено в схеме для обратной совместимости), а `chk_autostart` синхронизирован с `is_windows_autostart_enabled()`.

## [0.7.3] - 2026-12-04

### Added

- **Адаптивная музыкальная карточка `NowPlayingCard` и интеграция с Яндекс.Музыкой (`.md/duck_yamu.md`)**:
  - **Расширение SMTC и шины (`modules/media/models.py`, `modules/media/smtc_bridge.py`, `core/event_bus.py`, `modules/media/coordinator.py`)**:
    - В `MediaTrackState` добавлены поля `position_ms`, `duration_ms`, `shuffle_active`, `repeat_mode`, `like_state`, `can_seek`, `can_shuffle`, `can_repeat`, `can_like`.
    - В `SmtcBridge` увеличено разрешение обложек `MAX_THUMBNAIL_SIZE = 512`, добавлены чтение `timeline_properties` и `playback_info`, подписка на `timeline_properties_changed`, команды `seek(position_ms)`, `toggle_shuffle` и `cycle_repeat`.
    - В `EventBus` добавлены сигналы `media_seek_requested(int)`, `media_session_volume_changed(float, bool)` и `media_secrets_updated()`.
  - **Per-App громкость музыки (`modules/audio/view.py`)**:
    - В `AudioMixerView._on_audio_command_requested` добавлена обработка `target == "media_session"` (`set_volume`, `toggle_mute`, `get_volume`) с нечётким матчингом по `source_app` / `app_id` и `_MEDIA_APP_ALIASES` (включая `ruyandexdesktopmusic`), публикацией `bus.media_session_volume_changed` и fallback на `master`.
  - **Адаптивная палитра и редизайн `NowPlayingCard` (`core/color_utils.py`, `ui/dashboard_view.py`, `core/theme.py`)**:
    - Создан модуль `core/color_utils.py` (`CoverPalette`, `extract_cover_palette()`, `default_cover_palette()`) для расчёта доминантного тёмного градиента и акцентной кнопки из `QPixmap` (`24×24` в HSV).
    - Карточка `NowPlayingCard` переработана 1-в-1: плавный градиент через `QVariantAnimation` (`280 ms`), верхняя панель капсул (`_SourceIconBadge`, `_AudioOutputIconButton`, кнопка открытия плеера), обложка `180×180 px`, интерактивный прогресс-бар `_MediaProgressBar` с перемоткой `seek`, 7-кнопочный транспорт (`dislike`, `shuffle`, `prev`, `play/pause`, `next`, `repeat`, `like`), нижний слайдер громкости `_MediaVolumeSlider` и `cleanup()`.
    - В `locales/ru.json` и `locales/en.json` добавлены RU/EN ключи для новых элементов карточки и настроек Яндекс.Музыки со 100% паритетом.
  - **Адаптер Яндекс.Музыки и DPAPI-хранилище секретов (`modules/media/yandex_service.py`, `core/secret_store.py`, `modules/media/settings_tab.py`)**:
    - Создан `YandexMusicService` на базе `QThreadPool` / `QRunnable` с опциональным импортом `yandex-music` (`HAS_YANDEX_MUSIC`), `OrderedDict` LRU-кэшем `track_id`, кэшем лайков, debounce `300 ms` и авто-скипом при `dislike`; пакет `yandex-music>=2.2.0` добавлен в `requirements.txt` и `pyproject.toml`.
    - Создано защищённое хранилище `core/secret_store.py` на базе Windows DPAPI (`%APPDATA%\DuckDock\secrets.dpapi`) и добавлена секция write-only настройки OAuth-токена в `MediaSettingsTab` с авто-миграцией из `config.json`.
  - **Тестирование**: добавлены `tests/core/test_secret_store.py` и `tests/modules/media/test_yandex_service.py`, расширены `tests/modules/audio/test_audio_view.py`, `tests/modules/media/test_media_coordinator.py`, `tests/modules/media/test_smtc_bridge.py` и `tests/ui/test_dashboard_view.py` (**692 passed**, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Fixed

- **Залипание переключения аудиовыхода (`modules/audio/platform/device_switcher.py`, `modules/audio/view.py`)**:
  - В `toggle_audio_device()` добавлен словарь двуязычных алиасов `_DEVICE_TARGET_ALIASES` (RU/EN: `"наушники"` ↔ `headset`/`headphone`/`earphone`, `"динамики"` ↔ `speaker`/`speakers`) и защита от залипания при совпадении только текущего активного устройства.
  - В `AudioMixerView._on_audio_command_requested` добавлен приоритетный выбор `quick_toggle_device_ids` (через `_toggle_by_quick_ids()`) для команд `toggle_device` без явного фильтра устройств (например, с кнопки `DashboardView`).

## [0.7.2] - 2026-12-03

### Added

- **Кастомизация `DuckMain` (`.md/deck/DuckMain.md`)**:
  - **Векторные SVG-иконки в стиле Apple (`resources/icons/apple/`)**: добавлен набор из 13 SVG-иконок (`youtube.svg`, `monitoring.svg`, `duckdeck.svg`, `audio.svg`, `showcase.svg`, `settings.svg`, `music.svg`, `home.svg`, `dashboard.svg`, `dimmer.svg`, `lock.svg`, `volume.svg`, `mute.svg`) с `viewBox="0 0 24 24"` без `currentColor`; в `core/module_registry.py` добавлены `resolve_resource_path()` (с поддержкой `sys._MEIPASS`) и поле `ModuleDescriptor.icon_path`; иконки подключены в `HomeView`, `DuckMainDock` и `ControlPopover` (убраны дублирующие emoji при наличии SVG), а в `DuckDock.spec` добавлены `resources/icons` и `PySide6.QtSvg`.
  - **Выделенный модуль «Музыка» (`ui/music_view.py`, `MusicView(TouchModuleView)`)**: экран `Now Playing` (SMTC-плеер, обложка 160×160, транспорт `⏮ ⏯ ⏭`, переключатели источника `Auto / Web / SMTC`, список SMTC-сессий, кнопка возврата на Home) вынесен в `ui/music_view.py` с полной изоляцией от `modules.media` через `EventBus` (добавлен сигнал `bus.media_refresh_requested`).
  - **Плитка «Настройки» на главном экране**: в `core/module_registry.py` для `module_id="general"` включён `show_on_home=True`; клик в `MainWindow._on_open_app_requested()` сразу открывает `SettingsCenterWindow` на вкладке `general` без добавления в MRU.
  - **Обои рабочего стола и фильтрация модулей**:
    - В `DuckMainConfig` (`core/config_schema.py`) добавлены `hidden_home_modules: List[str]`, `wallpaper_path: Optional[str]` и хелперы `resolve_config_dir()`, `resolve_wallpaper_path()`.
    - В `DuckMainSettingsTab` (`modules/settings/center/duckmain_tab.py`) добавлены секция чекбоксов `grp_home_modules` (видимость плиток `HOME_MODULES` на главном экране) и секция `grp_wallpaper` (выбор через `QFileDialog`, отложенное копирование в `<config_dir>/wallpapers/<stem>_<hash8><ext>` при `apply_changes()`, сброс и Anti Lost-Update).
    - В `HomeView` (`ui/home_view.py`) реализованы кэширование `QPixmap` (`KeepAspectRatioByExpanding` + crop), отрисовка обоев в `paintEvent()` с затемняющей подложкой и fallback на градиент темы через `PE_Widget`.
  - **Тестирование**: добавлен `tests/ui/test_music_view.py`, обновлены и расширены `tests/core/test_config.py`, `tests/integration/test_phase3_architecture.py`, `tests/ui/test_home_view.py`, `tests/modules/media/test_media_hub_view.py`, `tests/ui/test_dashboard_view.py`, `tests/ui/test_duckmain_settings_tab.py`, `tests/ui/test_main_window.py`, `tests/ui/test_duckmain_dock.py`, `tests/ui/test_i18n_ui.py`, `tests/integration/test_i18n_hot_reload.py` и `tests/integration/test_deck_integration.py` (**672 passed**, `ruff check .` = 0, `test_i18n_linter.py` = 6/6).

### Changed

- **Чистый Web-хаб `YouTubeMediaView` (`modules/media/view.py`)**: удалена вкладка `Now Playing` (`btn_tab_web`, `btn_tab_now_playing`, `now_playing_page`), модуль оставлен чистым Web-хабом, а `DashboardView` (`ui/dashboard_view.py`) перенаправляет `now_playing_card.open_requested` на `"music"`.
- **Чистые плитки `HomeView` и переименования в локалях (`locales/ru.json`, `locales/en.json`)**: убраны числовые бейджи температуры (`°C`) и громкости/MUTE (`%`) с плиток `telemetry` и `audio` (включая `retranslate_ui()`), при сохранении live-бейджей для `media` и `showcase`; вкладки/плитки переименованы в `YouTube`, `DuckDeck`, `Monitoring`, добавлен `Музыка`/`Music` и ключи `settings.center.duckmain.*`.
- **Унификация оболочки под именем `DuckMain` (`.md/deck/duck_main.md`)**:
  - **Ядро и конфигурация (`core/config_schema.py`, `core/module_registry.py`, `core/event_bus.py`, `core/theme.py`, `config.json`)**:
    - `DockPlayConfig` переименован в `DuckMainConfig`, поле `AppConfig.dockplay` → `AppConfig.duckmain`, значения `ui_shell_mode` и `ui_theme` переведены с `"carplay"` на `"duckmain"`.
    - Добавлен `@model_validator(mode="before")` `_migrate_legacy_carplay_dockplay` для прозрачной автомиграции старых `config.json` (`dockplay` → `duckmain`, `"carplay"` → `"duckmain"`).
    - В `core/module_registry.py` и `core/event_bus.py` идентификатор модуля/вкладки и комментарии сигналов переведены на `"duckmain"`.
    - В `core/theme.py` `THEME_CARPLAY` переименован в `THEME_DUCKMAIN` (`name="duckmain"`), QSS-селекторы `#carplay_dock` и `#carplay_home_view` обновлены на `#duckmain_dock` и `#duckmain_home_view`.
  - **Локализация (`locales/ru.json`, `locales/en.json`)**:
    - Пространства ключей `carplay.*` и `settings.center.dockplay.*` перенесены в `duckmain.*` и `settings.center.duckmain.*`, обновлены `tabs.duckmain`, `shell_mode_duckmain`, `ui_theme_duckmain` (100% паритет RU/EN).
  - **UI-оболочка и Центр настроек (`ui/`, `modules/settings/center/`)**:
    - `ui/carplay_dock.py` (`CarPlayDock`) перенесён в `ui/duckmain_dock.py` (`DuckMainDock`, `objectName="duckmain_dock"`).
    - Обновлены `ui/home_view.py`, `ui/dashboard_view.py`, `ui/control_popover.py` и `ui/main_window.py` под `DuckMain` и ключи `duckmain.*`.
    - `modules/settings/center/dockplay_tab.py` (`DockPlaySettingsTab`) перенесён в `modules/settings/center/duckmain_tab.py` (`DuckMainSettingsTab`), обновлены `general_tab.py` и `manager.py`.
  - **Тестирование**: `tests/ui/test_carplay_dock.py` и `tests/ui/test_dockplay_settings_tab.py` перенесены в `tests/ui/test_duckmain_dock.py` и `tests/ui/test_duckmain_settings_tab.py`; добавлен тест миграции `test_legacy_carplay_dockplay_config_migration` в `tests/core/test_config.py`.

### Fixed

- **Сброс `QIcon` в MRU-слотах `DuckMainDock._refresh_mru_slots` (`ui/duckmain_dock.py`)**: при переключении слота со встроенного модуля на внешнее приложение `app:<process>` или пустой слот явно вызывается `btn.setIcon(QIcon())`, исключая утечку старой иконки.

### Removed

- Удалены устаревшие файлы `ui/carplay_dock.py`, `modules/settings/center/dockplay_tab.py`, `tests/ui/test_carplay_dock.py` и `tests/ui/test_dockplay_settings_tab.py`.

## [0.7.1] - 2026-12-01

### Added

- **Вкладка настроек `DockPlaySettingsTab` (7-я вкладка `SettingsCenterWindow`)**:
  - В `core/config_schema.py` добавлен `DockPlayConfig` (`dock_size_preset`, `default_start_view`, `pinned_dock_apps`, `auto_hide_inactive_windows`, `strip_window_decorations`) и поля `pin_to_dock`, `launch_on_click` в `TrackedAppConfig`.
  - В `core/module_registry.py`, `modules/settings/center/manager.py` и `ui/main_window.py` зарегистрирован модуль `"dockplay"` в `SETTINGS_TAB_ORDER`.
  - В `modules/settings/center/dockplay_tab.py` реализована вкладка `DockPlaySettingsTab` с секциями оболочки/дока, окон/тайлинга и таблицей `TrackedAppConfig` (выбор `.exe` и иконок через `QFileDialog`, перестановка строк `↑/↓`, Anti Lost-Update).
  - В `ui/main_window.py` подключено применение `DockPlayConfig` (`_resolve_dock_width`, `_apply_dockplay_config`, `default_start_view`, `auto_hide_inactive_windows`, `strip_window_decorations`, `launch_on_click`).
  - Добавлены RU/EN ключи `settings.center.tabs.dockplay` и `settings.center.dockplay.*` в `locales/ru.json` и `locales/en.json` со 100% паритетом.
  - Написаны тесты `tests/ui/test_dockplay_settings_tab.py`, обновлены `tests/ui/test_general_settings_tab.py`, `tests/ui/test_carplay_dock.py`, `tests/modules/deck/test_deck_view.py`, `tests/core/test_config.py`, `tests/ui/test_main_window.py` и `tests/modules/test_peripherals_settings_tab.py` (**659 passed**).

### Changed

- **Увеличенный левый док `CarPlayDock` (`104 px`) и адаптивная сетка `DeckView` (`920 px`)**:
  - В `core/config_schema.py` дефолты `LayoutConfig` обновлены на `sidebar_width = 104` и `workspace_width = 920`.
  - В `core/theme.py` (`build_dock_qss`) увеличены шрифты и тач-зоны: `#dock_clock` (`21px`, bold), `#dock_indicators` (`16px`), `[dockSlot="true"]` и `#dock_home_btn` (`min-width: 76px; min-height: 72px; font-size: 24px`).
  - В `ui/carplay_dock.py` добавлена параметризация ширины (`dock_width = 104`, `set_dock_width()`): `btn_status` `88×86 px`, слоты MRU и `btn_home` `76×72 px`.
  - В `ui/main_window.py` и `ui/control_popover.py` убран хардкод `80px`/`88px` (позиционирование шторки `dock_width + 8`, синхронное обновление ширины `left_dock_stack`, `sidebar`, `carplay_dock`, `workspace_host`, `workspace`, `page_deck`).
  - В `modules/deck/` (`view.py`, `deck_grid.py`, `deck_button.py`, `header_bar.py`) жёсткие `944 px` и `174 px` заменены на адаптивный расчёт от `workspace_width` (`920 px` → тайлы `170×168 px`, отступы/промежутки `10 px`).
  - Управление `ui_shell_mode`, `ui_theme` и `tbl_tracked` перенесено из `GeneralSettingsTab` в `DockPlaySettingsTab` с сохранением Anti Lost-Update.

### Fixed

- **Кликабельность кнопок в `ControlPopover` (`ui/control_popover.py`)**: в `eventFilter` игнорируются события не-`QWidget` (`QWindow`), а автозакрытие проверяет иерархию и глобальные координаты мыши/тача относительно шторки и `dock_status_btn`.
- **Стабильный порядок иконок в `CarPlayDock.push_mru()` (`ui/carplay_dock.py`)**: уже добавленные приложения не перемещаются при переключении, а новые вытесняют самый старый неактивный и незакреплённый слот на его текущем индексе (добавлен `_mru_order` и `set_pinned_apps()`).

## [0.7.0] - 2026-11-30

### Added

- **CarPlay Shell & Dual-Theme (`.md/car_play.md`)**:
  - **Конфигурация и Dual-Theme (`core/config_schema.py`, `core/theme.py`, `core/module_registry.py`, `core/event_bus.py`)**:
    - В `AppConfig` добавлены `ui_shell_mode` (`"classic"` | `"carplay"`) и `ui_theme` (`"obsidian"` | `"carplay"`), в `TrackedAppConfig` — `exe_path`, `icon_path`, `show_on_home`.
    - В `core/theme.py` реализованы палитры `ThemePalette` (`THEME_OBSIDIAN` / `THEME_CARPLAY`), токены сквирклов (`RADIUS_SQUIRCLE = 22`, `RADIUS_SQUIRCLE_SM = 13`) и QSS-генераторы `build_dock_qss`, `build_popover_qss`, `build_dashboard_card_qss`, `build_home_qss` без sticky `:hover`.
    - Расширены `ModuleDescriptor` (`icon_bg_gradient`, `accent_color`, `show_on_home`, `HOME_MODULES`) и `EventBus` (`shell_mode_changed`, `theme_changed`, `open_app_requested`, `home_requested`, `dashboard_toggle_requested`).
  - **Левый док и шторка быстрых действий (`ui/carplay_dock.py`, `ui/control_popover.py`)**:
    - `CarPlayDock` (`80×600 px`, `Qt.NoFocus`): интерактивный Status Bar (часы `HH:MM`, индикаторы mute / низкий заряд / input lock), MRU-стек на 4 слота и кнопка Home / Dashboard (`⊞` ↔ `◫`).
    - `ControlPopover` (`Qt.NoFocus`): компактная шторка быстрых действий (Диммер экрана, Input Lock, Настройки) с автозакрытием по тапу вне области.
  - **Рабочий стол 4×2 и нативный запуск `tracked_apps` (`ui/home_view.py`, `ui/main_window.py`)**:
    - `HomeView(TouchModuleView)` с сеткой 4×2, сквирклами `AppSquircleTile` (`96×96 px`, `border-radius: 22 px`), Live Badges (температура, громкость/mute, медиа, заряд периферии) и горизонтальным свайп-пейджером с Page Dots.
    - Горячее переключение `Classic` ↔ `CarPlay` в `MainWindow`, запуск `exe_path` через `subprocess.Popen` с подхватом `ProcessWatcher` и гарантированным скрытием внешних окон при возврате на Home/Dashboard.
  - **CarPlay Dashboard Split View (`ui/dashboard_view.py`)**:
    - `DashboardView(TouchModuleView)` (55% / 45%): `NowPlayingCard` (обложка, SMTC-состояние, транспорт `⏮ ⏯ ⏭`, переключатель аудиовыхода), `QuickDeckCard` (сетка 2×2 быстрых макросов через `DeckActionDispatcher`), `TelemetryPeripheralsCard` (температуры CPU/GPU и заряд беспроводной периферии).
  - **Настройки и локализация (`modules/settings/center/general_tab.py`, `locales/ru.json`, `locales/en.json`)**:
    - В `GeneralSettingsTab` добавлены селекторы режима оболочки и темы, а также колонки `exe_path` и `show_on_home` в таблице `tracked_apps` с поддержкой Anti Lost-Update.
    - Добавлены RU/EN переводы `carplay.*` и `settings.center.general.*` со 100% паритетом ключей.
  - **Тестирование**: добавлены `tests/ui/test_carplay_dock.py`, `tests/ui/test_home_view.py`, `tests/ui/test_dashboard_view.py`, расширены `tests/core/test_config.py`, `tests/core/test_theme.py`, `tests/ui/test_general_settings_tab.py` и `tests/ui/test_main_window.py` (всего **652 passed**).

### Fixed

- **`MainWindow.reposition_to_subscreen()` и `_hide_all_tracked_apps()` (`ui/main_window.py`)**: добавлена проверка `workspace_host.currentWidget() is self.workspace` при перепозиционировании экрана и скрытие `show_on_home`-приложений с `auto_tile=False` при возврате на Home/Dashboard.

## [0.6.6] - 2026-11-29

### Added

- **Единая дизайн-система `core/theme.py` (Dark Obsidian v2)**:
  - Централизованы цветовые токены (`SURFACE_*`, `BORDER_*`, `TEXT_*`, статусные/акцентные цвета), радиусы, шрифты, стандарт `TOUCH_MIN_SIZE = 44` и helper `apply_touch_scroll()`.
  - Все 7" представления, `DeckEditor`, `SettingsCenter` и поповеры переведены на единые токены темы; мелкие тач-кнопки увеличены до `>=44×44 px`, залипающие `:hover` заменены на `:pressed` и `[active="true"]`.

### Changed

- **Декомпозиция God-файлов (Шаг 5.1)**:
  - `modules/deck/widgets/interactive_panel.py` (928 → 127 строк) разнесён в `dot_paging.py`, `center_section.py`, `left_section.py`, `right_section.py` с сохранением реэкспортов.
  - `modules/telemetry/view.py` (1357 → 593 строки) декомпозирован на `SensorsView` и доменные виджеты в `modules/telemetry/widgets/` (`formatters.py`, `header_bar.py`, `cpu_card.py`, `gpu_card.py`, `ram_card.py`, `network_card.py`, `storage_card.py`, `chassis_card.py`).
  - `modules/deck/editor/widgets/button_property_form.py` (1876 → 729 строк) разбит на координатор `ButtonPropertyForm` и подмодули в `modules/deck/editor/widgets/property_subforms/` (`constants.py`, `color_accent_picker.py`, `input_subforms.py`, `audio_media_subforms.py`, `system_deck_subforms.py`, `routing.py`).
- **Синхронизация версий и документации (Шаг 5.2)**:
  - Версия проекта синхронизирована до `0.7.0` в `pyproject.toml`, `main.py` и `.md/backend.md`; в `.md/backend.md` задокументированы 6 вкладок `SettingsCenterWindow`, `modules/peripherals`, `core/theme.py` и `core/module_registry.py`.

### Fixed

- **i18n-чистота**: вынесены остаточные хардкодные строки до `retranslate_ui()` в `modules/audio/view.py`, `modules/telemetry/widgets/`, `modules/deck/widgets/right_section.py` и `modules/deck/editor/widgets/touchbar_section.py` в `locales/ru.json` и `locales/en.json` (100% паритет).

## [0.6.5] - 2026-11-29

### Changed

- **Архитектурный рефакторинг Фазы 3 (Dependency Rule & Sibling Isolation)**:
  - **Вынос контрактов и виджетов в `core/`**: `AppConfig` / `load_config` / `save_config` перенесены в `core/config_schema.py`, `BaseSettingsTab` — в `core/settings_base.py`, общие тач-виджеты (`TouchSlider`, `MarqueeLabel`, `SparklineWidget`) — в `core/widgets/` (с сохранением re-export шимов обратной совместимости); вызов `win32api.GetCursorPos()` инкапсулирован в `MouseBarrier.get_cursor_pos()`.
  - **Развязка `modules/deck` через `EventBus`**: добавлены сигналы `bus.audio_command_requested` (`Signal(object)`) и `bus.open_settings_requested` (`Signal(str, dict)`). `AudioExecutor`, `SystemExecutor`, `DeckView` и `DeckInteractivePanel` больше не импортируют `modules.audio.*` или `modules.settings.*` напрямую.
  - **Единый реестр модулей (`core/module_registry.py`)**: введены строковые `module_id` (`media`, `telemetry`, `deck`, `audio`, `showcase`, `general`, `peripherals`), декларативные дескрипторы `MODULE_REGISTRY` и слоты расширений (`register_extension_widget` / `create_extension_widget`) для `PeripheralsSensorsWidget` и `BatteryBadgeStrip` без ручной инъекции в `MainWindow`.
  - **Логирование и тесты**: операционные `except Exception: pass` в `core/focus_guardian.py`, `modules/telemetry/hardware_monitor.py`, `modules/deck/sound_engine.py` и `modules/media/smtc_bridge.py` заменены на `logger.debug(...)`; добавлены интеграционные тесты `tests/integration/test_phase3_architecture.py` (всего **630 passed**).

### Removed

- Удалены неиспользуемые шимы `ui/modules/{audio_view,deck_view,sensors_view,youtube_view}.py` и устаревший `modules/settings/view.py` (`SettingsView`); 16 шимов в `core/` помечены `[DEPRECATED]`.

## [0.6.4] - 2026-11-29

### Added

- **Монитор заряда беспроводной периферии (`modules/peripherals/`, `.md/deck/plans/05_wireless_battery_monitor.md`)**:
  - **Модели и конфигурация (`modules/peripherals/models.py`, `modules/settings/config.py`, `config.json`)**: Pydantic v2 DTO `PeripheralBatteryInfo`, enum `PeripheralCategory` (`mouse`, `keyboard`, `headset`, `gamepad`, `other`) и `BatteryProviderType` (`pnp`, `xinput`, `gatt`, `hid`), а также секция `PeripheralsConfig` в `AppConfig` (порог низкого заряда, интервал опроса, звук оповещения, алиасы, категории и скрытые устройства).
  - **Многоуровневые провайдеры (`modules/peripherals/providers/`)**:
    - `PnpBatteryProvider`: опрос Windows PnP Device Property (`DEVPKEY_Device_BatteryLevel`) и BLE-устройств.
    - `XInputBatteryProvider`: опрос геймпадов Xbox / XInput через `XInputGetBatteryInformation`.
    - `GattBatteryProvider`: опрос Bluetooth Low Energy GATT Battery Service (`0x180F` / `0x2A19`) через WinRT в изолированном потоке.
    - `HidVendorBatteryProvider`: вендорный HID Feature/Output Report опрос для 2.4 ГГц беспроводных мышей (включая **Ajazz AJ159 Apex**, VID `0x195D` / `0x3554`).
  - **Сервис и воркер (`modules/peripherals/service.py`)**: `PeripheralsService` с дедупликацией по `device_key`, сглаживанием, отслеживанием низкого заряда и фоновым опросом.
  - **Сквозная интеграция UI и EventBus (`core/event_bus.py`, `ui/showcase_view.py`, `modules/telemetry/view.py`, `modules/deck/`, `modules/settings/center/`)**:
    - 4 новых сигнала `EventBus`: `peripherals_config_updated`, `peripherals_updated`, `peripherals_refresh_requested`, `peripherals_alert_sound_requested`.
    - Интеграция карточек/индикаторов батарей в `ShowcaseView`, `SensorsView` (`modules/telemetry/view.py`), `DeckInteractivePanel` и `DeckView` (`modules/deck/`).
    - Вкладка `PeripheralsSettingsTab` в `SettingsCenterWindow` (`modules/settings/center/window.py`) для управления порогами, интервалом, алиасами и видимостью устройств.
    - В `modules/deck/presets.py` и редакторе (`modules/deck/editor/`) добавлена поддержка источника статуса периферии и переводов `peripherals.*` в `locales/ru.json` и `locales/en.json` (100% паритет).
  - **Тестирование**: добавлены `tests/modules/test_peripherals_providers.py`, `tests/modules/test_peripherals_service.py`, `tests/modules/test_peripherals_settings_tab.py`, `tests/ui/test_deck_peripherals.py`, `tests/ui/test_peripherals_views.py` (всего **619 passed**).
- **Бэклог (`.md/deck/plans/new_func.md`)**: зафиксирована идея реализации провайдера Apple AirPods AAP/BLE (`AirPodsBatteryProvider`).

### Changed

- **Архитектура и качество кода**: проведена очистка всех предупреждений `ruff check .` (`All checks passed!`) в модулях `core/`, `modules/`, `ui/` и `tests/`.

### Fixed

- **Стабильность тестового набора**: устранены `DeprecationWarning` и `RuntimeWarning` в тестах (`tests/modules/audio/`, `tests/modules/media/`, `tests/modules/deck/`, `tests/unit/`).

## [0.6.3] - 2026-11-29

### Added

- **Universal Media & SMTC Hub (`modules/media/`, `.md/deck/plans/01_universal_media_smtc.md`)**:
  - **Модели и WinRT SMTC-мост (`modules/media/models.py`, `modules/media/smtc_bridge.py`)**: Pydantic v2 DTO (`MediaTrackState`, `SmtcSessionInfo`), асинхронный `SmtcBridge` в выделенном `asyncio`-потоке с `HAS_WINRT` fallback, Anti-Echo Guard (фильтрация собственного процесса и `QtWebEngineProcess`), сжатием обложек через `QImage` (`<= 128×128 px`) и LRU-кэшем (32 записи), а также fallback `try_pause_async()` / `try_play_async()` для `toggle_play`.
  - **Координатор и шина событий (`modules/media/coordinator.py`, `core/event_bus.py`)**: сигналы `media_sessions_updated`, `media_source_selected`, `media_auth_updated`; `MediaCoordinator` с арбитражем `embedded` vs `smtc`, дифф-эмиссией `bus.media_state_changed` и эксклюзивной маршрутизацией `bus.media_action_requested`.
  - **`MediaHubView` (`modules/media/view.py`)**: эволюция `YouTubeView` → `MediaHubView` (с алиасом `YouTubeView = MediaHubView`), переключатель `Веб` | `Сейчас играет` (`QStackedWidget`), экран `Now Playing` (обложка `160×160`, бейдж `source_app`, кнопки `⏮ ⏯ ⏭` `>= 56×56 px`, выбор источника и список SMTC-сессий), отображение `source_app` в `DeckLeftSection` и `MiniMediaBar`, переводы `media.hub.*` и `media.smtc.*` в `locales/ru.json` и `locales/en.json`.
  - **Тестирование**: добавлены `tests/modules/media/test_smtc_bridge.py`, `tests/modules/media/test_media_coordinator.py`, `tests/modules/media/test_media_hub_view.py`.

### Changed

- **Упрощение панели медиа и отказ от веб-OAuth Яндекс.Музыки (`modules/media/view.py`, `modules/media/settings_tab.py`, `modules/media/web_profile.py`, `config.json`)**:
  - Скрыта дублирующая кнопка `btn_login` на верхней панели `quick_bar`; реализована автоперезагрузка веб-страницы по `bus.media_auth_updated` после входа/сброса cookies в Настройках.
  - Удалены веб-интеграция и OAuth-пресет Яндекс.Музыки (из-за отсутствия AAC в стоковом PySide6 `QtWebEngine`); управление приложением Яндекс.Музыки (`ru.yandex.desktop.music`) переведено на системный WinRT SMTC.
- **Сборка PyInstaller (`DuckDock.spec`, `build_exe.py`)**: добавлены `collect_all('winrt')`, `hiddenimports` для `winrt.*` и упаковка каталога `locales`.

### Fixed

- **Кнопка «Воспроизведение / Пауза» в DuckDeck (`modules/deck/executors.py`)**: исправлен виртуальный код `MediaExecutor.VK_MAP["play_pause"]` с ошибочного `0xCD` на `0xB3` (`VK_MEDIA_PLAY_PAUSE`).

## [0.6.2] - 2026-11-28

### Added

- **Единый центр настроек `SettingsCenterWindow` (`.md/deck/setting.md`, Этапы 1–5)**:
  - **Расширение Pydantic-схем (`modules/settings/config.py`)**: добавлены `MediaServiceConfig`, `MediaConfig`, `TelemetryCardConfig`, `TelemetryConfig`, `AudioConfig`, подключены в `AppConfig` через `Field(default_factory=...)` с обратной совместимостью для старых `config.json` и экспортом в `__all__`.
  - **Новые сигналы `EventBus` (`core/event_bus.py`)**: `app_config_updated`, `media_config_updated`, `telemetry_config_updated`, `audio_config_updated` (`Signal(dict)`).
  - **Каркас `modules/settings/center/`**: `BaseSettingsTab`, `PlaceholderSettingsTab`, `SettingsCenterWindow` (Dark Obsidian v2, `1160×760`, 5 вкладок, проверка `has_unsaved_changes()` в `closeEvent()`, реактивный `retranslate_ui()`), потокобезопасный синглтон `SettingsCenterManager` (`parent=None`, `register_tab_factory()`).
  - **Точки входа на 7" экране**: кнопка `⚙` (`Qt.NoFocus`) в `ui/sidebar.py` (иконка `btn_showcase` обновлена на `📊`) и кнопка «Открыть полный центр настроек» в `modules/settings/view.py`.
  - **Вкладка 1 (`MediaSettingsTab` + ленивый OAuth и статус учётных записей)**: в `WebProfileManager` и `AdBlockInterceptor` добавлены `set_adblock_enabled()`, `set_user_agent_mode()`, `clear_http_cache()`, `clear_cookies()`, `reload_cookies()`, отслеживание `QNetworkCookie` (`SIDCC`, `__Secure-*PSIDCC`, `Session_id`, `auth-token`) и кэш `accounts.json`; `YouTubeView` подписан на `bus.media_config_updated` (плюс фикс `runJavaScript(..., 0, ...)` для PySide6 6.7.2); в `MediaSettingsTab` добавлена таблица статусов авторизации и ленивый `MediaOAuthDialog`.
  - **Вкладка 2 (`TelemetrySettingsTab` + конструктор `SensorsView`)**: в `TelemetryWorker` добавлен `set_interval()`, в `SensorsView` — `apply_telemetry_config()` (пресеты `noc_2_4` / `compact_6` / `hero_only` без пересоздания карточек, пороги `warn_temp`/`crit_temp`, `°C`/`°F`).
  - **Вкладка 3 (`DeckEditorWidget` + `DeckSettingsTab`)**: выделен `DeckEditorWidget(QSplitter)` в `modules/deck/editor/widget.py` с `Qt.WidgetWithChildrenShortcut`, `dirty_changed` и `cleanup()`; `DeckEditorWindow` сохранён как полная обёртка; `DeckInteractivePanel` перенаправлен на `SettingsCenterManager.open_settings(tab_index=2)`.
  - **Вкладка 4 (`AudioSettingsTab`) и `eCapture` стек**: в `device_switcher.py` вынесен общий `_enumerate_devices()` для `eRender`/`eCapture` (`{0.0.1.00000000}.`), добавлены `get_capture_devices()`, `get_default_capture_device_id()` и защита от `RPC_E_CHANGED_MODE`; в `AudioManager` добавлены `set_default_capture_device()` (с `invalidate_cache()`), `get_mic_volume()`, `set_mic_volume()`; `AudioMixerView` подписан на `bus.audio_config_updated` для фильтрации `hidden_process_names` и `quick_toggle_device_ids`.
  - **Вкладка 5 (`GeneralSettingsTab`) и горячее применение**: редактирование `Language`, `DisplayConfig`, `StealthConfig`, `DimmerConfig`, `TrackedApps` и подписка `MainWindow` на `bus.app_config_updated`.

### Changed

- **Вынос темы заголовка Win32**: `apply_immersive_dark_titlebar()` перенесена в `core/window_theme.py` с re-export в `modules/deck/editor/styles.py` для соблюдения Dependency Rule и Sibling Isolation.
- **Тестирование и локализация**: добавлены переводы `settings.center.*` (100% паритет RU/EN), тесты `tests/core/test_config.py`, `tests/ui/test_settings_center.py`, `tests/ui/test_general_settings_tab.py`, `tests/modules/media/test_media_settings_tab.py`, `tests/modules/telemetry/test_telemetry_settings_tab.py` и unit-тесты аудиостека; исправлен импорт `MarqueeLabel`/`MiniMediaBar` в `tests/modules/media/test_youtube_view.py`; полный прогон `pytest tests/` — **586 passed**.

## [0.6.1] - 2026-11-26

### Fixed

- **Барьер курсора `MouseBarrier` на HiDPI-мониторах (`core/mouse_barrier.py`, `ui/main_window.py`)**:
  - Устранено ошибочное ограничение курсора в левом верхнем прямоугольнике (например, `2048×1152` при масштабе Windows 125% на экране `2560×1440` или дефолтном `1920×1080`), возникавшее из-за передачи логических координат `QScreen.geometry()` в WinAPI `ClipCursor`.
  - В `MouseBarrier` добавлен метод `get_physical_primary_rect()` (через `MonitorFromPoint(..., MONITOR_DEFAULTTOPRIMARY)` + `GetMonitorInfoW` с fallback на `GetSystemMetrics`), автоопределение физических границ в `__init__` и метод `set_primary_rect()` с мгновенным переприменением активного `ClipCursor`.
  - В `MainWindow.reposition_to_subscreen()` выбор основного экрана переведён на `QGuiApplication.primaryScreen()`, а обновление `mouse_barrier` — на физические пиксели (WinAPI или `QScreen.geometry() * devicePixelRatio()`).
  - Добавлены модульные и регрессионные тесты в `tests/core/test_mouse_barrier.py` и `tests/ui/test_main_window.py` (`555 passed`).

## [0.6.0] - 2026-11-25

### Added

- **Кастомная библиотека кнопок и пользовательские вкладки (`modules/deck/custom_library.py`)**:
  - Реализовано хранилище `CustomLibraryStorage` (Pydantic v2 модели `CustomTabConfig`, `CustomButtonPreset`, `CustomLibraryData`) с атомарной записью в `config/deck_custom_library.json` (изолированно от системных пресетов).
  - В правой панели `ActionLibraryDrawer` добавлена кнопка `+ Вкладка` (`btnAddTab`), контекстное меню переименования/удаления вкладок (`ActionCategorySection`) и пользовательских карточек (`ActionItemWidget`).
  - В шапке инспектора `ButtonPropertyForm` добавлена кнопка `⭐` (`btnSaveToLibrary`) и пункт «Сохранить в библиотеку...» в контекстном меню `EditorGridCell` с поддержкой полного Drag-and-Drop кастомных кнопок на холст.
  - В `dto.py` добавлены `raw_title` и `is_custom` для обхода `t()` у пользовательских названий при сохранении 100% чистоты `test_i18n_linter.py`.

### Changed

- **Переработка системы действий, инспектора и геометрии Dark Obsidian v2 (Фазы 0–5 по `.md/deck/edit_atrib2.md`)**:
  - **Модели, исполнители и пресеты**: удалён дефолтный список `devices` в `AudioActionParams`, полностью вычищен саундборд (`soundboard_play`/`soundboard_stop`, `SoundboardSubform`), оставлены 7 категорий пресетов с сериализацией `exclude_none=True`, `macro_sequence` сохранён как заготовка (`is_wip=True`). Синхронизированы `AudioExecutor`, `SystemActionParams` и передача `audio_manager` в тестовый запуск `▶`.
  - **8 чистых подформ инспектора (`ButtonPropertyForm`) и `DeckConfigAdapter`**: удалены `btn_presets_menu`, `LEGACY_ACTION_KEYS` и разрозненные подформы; реализованы 8 ортогональных подформ (`HotkeySubform`, `LaunchSubform`, `AudioSubform` с DI-списком аудиоустройств, `MediaSubform`, `TextSubform`, `SystemSubform`, `DeckNavSubform`, `MacroSubform`) и чистая маршрутизация `stack_idx` без cross-contamination параметров.
  - **Геометрия и визуальный полиш Dark Obsidian v2**: `FORM_LABEL_WIDTH = 96` (устранена обрезка «Живой статус:» и «Параметры:» в RU/EN), карточный контур `KeyPropertyInspector` (`border-radius: 10px`), компактный `ColorAccentPicker` (`82 px`), симметричная строка 3 без layout-сдвигов, `formVerticalSeparator`, `feedbackSeparator` и неоновая подсветка фокуса с сохранением `Qt.NoFocus` на кнопках.
  - **Локализация и тестирование**: удалены устаревшие ключи `soundboard` и `actions_presets` из `locales/ru.json` и `locales/en.json`; все 552 теста (`pytest tests/`) и 6 проверок `test_i18n_linter.py` пройдены со статусом **100% PASS**.

### Fixed

- **Рендеринг кастомных графических иконок в `DeckButtonWidget`**: внедрён полиморфный метод `_render_icon()` с проверкой файла (абсолютный путь, относительно `cwd` и `resources/`) и масштабированием `QPixmap` вместо вывода текстового пути на экран.

## [0.5.10] - 2026-11-24

### Fixed

- **Архитектурная стабилизация редактора кнопок DuckDeck (Фазы 1–5 по `.md/deck/edit_atrib1.md`)**:
  - **Разрыв циклического импорта и коллизии хоткеев**: ленивый импорт DTO в `presets.py`, инверсия приоритета `norm_type == "hotkey"` в `DeckConfigAdapter.dto_to_slot`, принудительный сброс `hotkey` при выборе других примитивов в `ButtonPropertyForm` и при Drag-and-Drop.
  - **Единый источник правды (SSOT) и чистка каталога**: `actions_registry.py` (`get_default_action_catalog()`) переведен на фасад над `ActionPresetsRegistry.get_categories_dto()`; удалены фантомные действия (`create_folder`, `brightness`, `page_indicator`, `folder_open`); `switch_profile` заблокирован заглушкой под будущие авто-профили; `macro_sequence` помечен как WIP (`is_wip=True`, opacity `0.5`, блокировка клика и DND).
  - **Детерминированная маршрутизация подформ**: реализован `ButtonPropertyForm.resolve_subform_route`, синхронизированы команды `SystemSubform` (`dimmer`/`toggle_dimmer`, `lock_pc`/`lock_workstation`), `ScreenshotSubform`, `VolumeSubform` и `PathUrlSubform`.
  - **Изоляция `action_params`**: добавлены `_default_params_for_type`, `_reset_inactive_subforms` и валидация `DeckConfigAdapter._is_params_valid_for_type` против взаимного загрязнения словарей при смене типа действия.
  - **Локализация RU/EN и тесты**: удалены устаревшие ключи локалей, добавлены ключи WIP/тултипов, пройдены все 553 теста (`pytest tests/`) и линтер локализации (`test_i18n_linter.py`).

## [0.5.9] - 2026-11-24

### Changed

- **Архивирование и консолидация дорожных карт DuckDeck**:
  - Документы `edit_action.md` (первоначальный аудит дефектов) и `edit_deckv2.md` (генеральный мастер-план) перенесены в архив `.md/.archive/deck/` в связи со 100% выполнением Спринтов 6–7 и декомпозицией оставшихся задач.
  - В качестве единых актуальных дорожных карт зафиксированы:
    - [`.md/deck/edit_atrib1.md`](file:///d:/Projects_X/duckdock/.md/deck/edit_atrib1.md) — 5-фазный план стабилизации редактора, ликвидации циклического импорта, инверсии приоритета hotkey и утверждения `ActionPresetsRegistry` как SSOT.
    - [`.md/deck/edit_atrib2.md`](file:///d:/Projects_X/duckdock/.md/deck/edit_atrib2.md) — спецификация и редизайн панели инспектора `ButtonPropertyForm`.
- **Синхронизация контекста памяти**:
  - Актуализированы слепки архитектуры в семантической памяти Serena (`deck_editor`, `deck_architecture`).
  - Обновлены файлы Memory Bank проекта `duckdock` (`activeContext.md`, `progress.md`).
  - Актуализирована спецификация в `.md/backend.md`.

## [0.5.8] - 2026-11-24

### Added

- **Контекстное меню кнопок в редакторе DuckDeck (`EditorGridCell`)**:
  - Вызов по нажатию правой кнопки мыши (ПКМ) или клавише вызова меню на любой из 10 ячеек сетки.
  - Автоматическая подсветка и фокусировка ячейки в `KeyPropertyInspector` при клике ПКМ.
  - Действие «Удалить» (`deck.editor.canvas.context_menu.delete`) для быстрой очистки данных кнопки со слота.
  - Заготовки под будущие операции: «Копировать» (`copy`), «Вырезать» (`cut`), «Вставить» (`paste`), «Дублировать» (`duplicate`) в состоянии `disabled`.
  - Стилизация меню в соответствии с дизайн-системой Dark Obsidian v2 (`SURFACE_1_PANEL`, неоновый фокус, скругление 8px, разделители).
  - 100% двуязычная локализация RU/EN (`deck.editor.canvas.context_menu.*`) с паритетом ключей.

### Fixed

- **Сквозная интеграция очистки слота холста (`ClearSlotCommand` в UndoStack)**:
  - В `EditorGridCell` реализован сигнал `clear_requested(slot_index)`.
  - В `DeckCanvasWidget` добавлен сигнал `slot_clear_requested(slot_index)`.
  - В `DeckEditorWindow` сигнал подключен к обработчику `_on_inspector_slot_cleared`, активирующему команду `ClearSlotCommand` в `_undo_stack`. Очистка слота поддерживает отмену по Ctrl+Z (Undo) и повтор по Ctrl+Y (Redo), сбрасывая инспектор к плейсхолдеру и синхронизируя модель `ButtonSlotDTO`.
- **Автоматическое тестирование**:
  - Написаны модульные и интеграционные тесты для контекстного меню ячейки, сигналов очистки и отмены Undo: 543 теста со статусом **100% PASS** (543 passed, 0 failed, 29 warnings).

## [0.5.7] - 2026-11-23

### Added

- **Предустановки URL и приложений в реестре (`ActionPresetsRegistry`)**:
  - Карточка `open_url` (`id="open_url"`, иконка 🔗, `target="https://"`, тип действия `launch` с `kind="url"`).
  - Карточка `launch_app` (`id="launch_app"`, иконка 🚀, тип действия `launch` с `kind="app"`).
  - Полная двуязычная локализация для новых пресетов в `locales/ru.json` и `locales/en.json` (100% паритет ключей).

### Fixed

- **Безопасный Drag-and-Drop в библиотеке действий редактора (`Pure DND Invariant`)**:
  - Устранено случайное автоматическое назначение карточки действия на первый свободный слот или замена выделенной кнопки при обычном клике на карточку в правой панели `ActionLibraryDrawer`.
  - Метод `_on_action_drawer_action_picked` нейтрализован (No-Op): клик по карточке в шторке не перезаписывает кнопки холста. Назначение шаблонов осуществляется строго через Drag & Drop в ячейку.
  - В `ActionItemWidget` удалена преждевременная эмиссия сигнала `item_clicked` в `mousePressEvent` (перенесено в `mouseReleaseEvent` при отсутствии драга с вычислением через `event.position().toPoint()`).
  - При успешном Drop карточки на холст (`_on_canvas_action_dropped`) целевой слот автоматически выделяется в `KeyPropertyInspector` для мгновенной настройки.
- **Интеграция полной матрицы пресетов в шторку действий редактора**:
  - Правая панель `ActionLibraryDrawer` переведена с абстрактного каталога сырых типов на полный реестр готовых карточек-шаблонов `ActionPresetsRegistry.get_categories_dto()` (33 преднастроенных шаблона по 8 категориям).
- **Относительная навигация по страницам деки (`DeckView` & `DeckNavExecutor`)**:
  - Исправлена маршрутизация переходов `next_page`, `prev_page` и `folder_back` в `DeckNavExecutor` и `DeckView`: относительные переходы вызывают `self.next_page()` и `self.prev_page()` без ложных попыток резолва несуществующей страницы `default`.
  - В `DeckView.set_active_page` добавлен безопасный фолбэк на первую доступную страницу (`display_pages[0]`) при отсутствии явной страницы `default` без вывода предупреждений в логи.
- **Стабильность EventFilter холста редактора (`DeckCanvasWidget`)**:
  - Безопасный доступ к `grid_container` через `getattr(self, "grid_container", None)` в `eventFilter` до завершения инициализации дочерних компонентов.
- **Качество и автоматическое тестирование**:
  - Все 539 тестов репозитория имеют статус **100% PASS** (539 passed, 0 failed, 28 warnings).
  - Полное соответствие и 100% паритет словарей локализации (`pytest tests/core/test_i18n_linter.py` -> 6/6 PASS).

## [0.5.6] - 2026-11-23

### Added

- **Реорганизация действий DuckDeck и эталонная матрица пресетов (Этапы 1–4, `.md/deck/deck_action.md`)**:
  - **8 базовых примитивов (`modules/deck/models.py`)**: Сокращение пространства действий до 8 ортогональных примитивов: `hotkey`, `launch`, `audio`, `media`, `text`, `system`, `deck_nav`, `macro` со строгой Pydantic v2 валидацией параметров без `Any`.
  - **Реестр пресетов `ActionPresetsRegistry` (`modules/deck/presets/`)**: Каталог из 6 категорий (`system_tools`, `audio_comm`, `media_control`, `apps_launch`, `navigation`, `macros`) и 20+ преднастроенных карточек с предзаполненными иконками, цветами акцента, статусами и параметрами.
  - **Прозрачный нормализатор `DeckActionNormalizer`**: Автоматическая бесшовная миграция всех 18+ устаревших типов конфигураций (`website`, `volume_control`, `audio_device`, `play_audio`, `stop_audio`, `open_path` и др.) в 8 базовых примитивов при загрузке.
  - **Инвариант чистого первого запуска (Factory Default)**: `DeckConfigLoader.get_default_config()` возвращает ровно одну пустую страницу сетки без демо-данных.
  - **Диспетчер действий `ActionDispatcher`**: Полный рефакторинг на чистый `match-case` по 8 базовым примитивам, изоляция COM-аудио через `EventBus`, подавление дребезга (cooldown 250 мс) и сторожевой таймер.
  - **Компактный инспектор `ButtonPropertyForm` и выпадающее меню пресетов**: Выпадающий список пресетов «⚡ Шаблоны...», компактные подформы параметров высотой $\le 28$ px (`DeckNavSubform`, `UnconfiguredSubform`, `AudioSubform`, `LaunchSubform` и др.), бюджет высоты инспектора строго укладывается в 220 px.
  - **Шторка библиотеки пресетов `ActionLibraryDrawer`**: Интеграция 6 категорий пресетов с живым поиском по двуязычным тегам и кнопкой быстрого назначения на свободный слот.
  - **Связующий слой адаптера и холста (`DeckConfigAdapter`, `window.py`, `grid_cell.py`, `deck_canvas.py`)**: Поддержка сохранения и обновления цветов акцентов (`color_accent`), Drag-and-Drop пресетов на ячейки холста с полной инициализацией параметров слота, поддержка истории Undo/Redo при смене пресетов.
  - **Сквозное E2E тестирование (`tests/integration/test_deck_editor_e2e.py`)**: Сценарии полного цикла (выбор слота, применение пресета, кастомизация, атомарное сохранение, Drag & Drop и Undo/Redo) и верификация обратной совместимости legacy-конфигов.
  - **Качество и локализация**: 100% паритет ключей `locales/ru.json` и `locales/en.json`, проверенный AST-линтером, 538 тестов со статусом 100% PASS (0 failed, 36 deprecation warnings).

## [0.5.5] - 2026-11-22

### Added

- **Кастомизация типографики и всплывающее меню шрифтов (Спринт 7.1, `FontCustomizationPopover`)**:
  - Создан компонент `FontCustomizationPopover(QWidget)` с флагами `Qt.Popup | Qt.FramelessWindowHint`, `Qt.WA_ShowWithoutActivating` и `Qt.NoFocus`, строго сохраняющий инвариант Stealth Focus без отбора активности у основного 27" монитора.
  - Настройка размера шрифта заголовка (9, 11, 13, 15 px), выравнивания (снизу, по центру, сверху), цветовых чипов (5 фирменных свотчей + Reset) и опции скрытия заголовка (`hide_title`).
  - Расширение моделей `DeckButtonConfig` и `ButtonSlotDTO` полями `font_size`, `font_color`, `text_alignment`, `hide_title` с двусторонним мапингом в `DeckConfigAdapter`.
  - Реактивное отображение типографики на ячейках холста редактора `EditorGridCell` и на 7" сенсорных плитках `DeckButtonWidget`.
- **Саундборд и кастомизация звука клика кнопки (Спринт 7.2, `DeckSoundEngine` & `SoundboardSubform`)**:
  - Расширение звукового движка `DeckSoundEngine` методами `play_soundboard(file_path, volume, stop_others)`, `stop_soundboard()`, `preview_sound()` и `stop_preview()`.
  - Реализован пул воспроизведения дорожек саундборда до 8 параллельных эффектов с авто-очисткой завершенных.
  - Поддержка действий каталога `play_audio` и `stop_audio`, модель параметров `SoundboardParams` и компактная подформа инспектора `SoundboardSubform` (28 px).
  - Потокобезопасная маршрутизация аудио через сигналы `play_sound_requested` и `stop_sound_requested` из `ActionRunnable` в GUI-поток `DeckActionDispatcher`.
  - Настройка индивидуального звука клика кнопки (`sound_override`: по умолчанию, без звука / muted, кастомный аудиофайл).
- **Живые динамические тайлы Live Status Tiles (Спринт 7.3, `Live Tiles Engine`)**:
  - Комбобокс `combo_status_source` в форме инспектора с источниками: `none`, `mic_mute`, `audio_device`, `dimmer`, `cpu_temp`, `gpu_temp`.
  - Динамические бейджи статуса в `EditorGridCell` и `DeckButtonWidget.update_status()` с поддержкой цветового акцента `badge_color`.
  - Подписка `DeckView` на шину событий `bus.sensors_updated` с цветовой градацией телеметрии: `<60°C` (изумрудный `#10b981`), `60-74°C` (янтарный `#f59e0b`), `>=75°C` (рубиновый `#ef4444` + значок тревоги `⚠️`).
  - Гарантированная отписка от шины `bus.sensors_updated` при вызове `DeckView.cleanup()`.
- **Локализация и автоматическое тестирование**:
  - 100% паритет словарей локализации `locales/ru.json` и `locales/en.json` без хардкода строковых литералов в UI.
  - Новые тестовые наборы: `test_deck_font_popover.py`, `test_deck_soundboard.py`, `test_deck_live_tiles.py`.
  - Все 479 тестов репозитория имеют статус **100% PASS** (473 passed, 6 skipped).

## [0.5.4] - 2026-11-22

### Added

- **DuckDeck Editor Undo/Redo Engine & Safe UX (`modules/deck/editor/commands.py`, `window.py`)**:
  - Атомарные команды `QUndoCommand`: `AssignActionCommand` (назначение действия из каталога), `ClearSlotCommand` (очистка корзиной), `SwapButtonsCommand` (обмен и копирование с зажатым `Ctrl`), `UpdatePropertyCommand` (реактивное изменение свойств).
  - Стек истории `QUndoStack` с привязкой к хоткеям `Ctrl+Z`, `Ctrl+Y`, `Ctrl+Shift+Z`.
  - Отслеживание несохраненных изменений (`Dirty State`): индикация звездочкой `*` в заголовке окна и сброс при сохранении.
  - Интерактивный диалог подтверждения `closeEvent` (Сохранить / Не сохранять / Отмена) с флагом `_skip_close_dialog` для безопасного запуска в тестовых окружениях.
  - Архитектурная гигиена памяти: автоматический сброс стека `_undo_stack.clear()` при смене страниц (локально или через `bus.deck_page_changed`), сбросе страницы и перезагрузке конфигурации.
- **Нативный Drag-and-Drop на холсте конфигуратора (`widgets/grid_cell.py`, `widgets/action_item.py`, `widgets/deck_canvas.py`)**:
  - Перенос действий из библиотеки на ячейки сетки через MIME-тип `"application/x-duckdeck-action"`.
  - Перемещение и обмен слотов между ячейками и копирование слота с зажатым `Ctrl` через MIME-тип `"application/x-duckdeck-slot"`.
  - Защитная валидация payload (Defensive Programming): строгая проверка типов (`isinstance(dict)`), обязательного ключа `id`, диапазона слотов `0 <= src_slot < 10` и предотвращение сброса на самого себя (`Self-Drop`).
  - Визуальный отклик `drag_hover` с гарантированным снятием подсветки.
- **Инфраструктурные исправления и тестовый раннер**:
  - Устранена блокировка модального Event Loop Qt в `DeckEditorWindow.closeEvent()` при автоматическом прогоне тестов.
  - Корректный сброс выделения активной ячейки холста при очистке слота.
  - 100% покрытие новыми модульными тестами (`test_deck_editor_undo.py`, `test_deck_editor_dnd.py`).
  - Все 455 тестов репозитория имеют статус **100% PASS** (0 failed, 6 skipped).
  - 100% паритет словарей локализации RU/EN, подтвержденный AST-линтером.

## [0.5.3] - 2026-11-22

### Added

- **DuckDeck Editor Ergonomics & Live Autosave (Доработки редактора и верстки)**:
  - **Автосохранение при смене страниц (`modules/deck/editor/window.py`)**:
    - Интеллектуальное автосохранение `save_configuration()` при перелистывании страниц в пагинаторе, клике на кнопку `+` и удаленной смене страниц с сенсорной панели DuckDeck (срабатывает только при наличии несохраненных изменений `_is_dirty`).
    - Автоматическая синхронизация активной страницы `self.active_page_id` при открытии редактора и загрузке конфигурации.
  - **Расширение геометрии редактируемой зоны инспектора (`modules/deck/editor/styles.py`, `button_property_form.py`)**:
    - Увеличение высоты инспектора `INSPECTOR_HEIGHT` и `INSPECTOR_SLOT_HEIGHT` с 220 px до 260 px.
    - Переработан `ColorAccentPicker`: высота увеличена с 20 до 28 px, диаметр свотчей с 18 до 20 px, скругление 10 px, отступы (0, 2, 0, 2), что полностью устранило обрезание нижнего края кнопок палитры.
    - Оптимизированы внутренние отступы `ButtonPropertyForm` (вертикальный спейсинг 8 px) для комфортного отображения всех полей и подформ параметров.
  - **Крупные и контрастные иконки кнопок (`styles.py`, `grid_cell.py`, `deck_button.py`, `key_preview_tile.py`)**:
    - В ячейках сетки холста редактора `EditorGridCell` размер шрифта `CellIconLabel` увеличен с 26 px до 40 px (~+54% полезной площади).
    - В `EditorGridCell` добавлена поддержка масштабирования и отрисовки растровых/векторных файлов иконок (`QPixmap`) с сглаживанием `SmoothTransformation` (48x48 px).
    - На сенсорной панели деки `DeckButtonWidget` размер шрифта иконки увеличен с 38 до 52 px (сетка 2x5) и с 28 до 42 px (сетка 4x6).
    - В плитке предварительного просмотра `KeyPreviewTile` размер шрифта увеличен с 32 до 40 px.
- **DuckDeck Editor Extended Actions, Dynamic Inspector & Full E2E Journey (Спринты 4 и 5 из `.md/deck/edit_func.md`)**:
  - **Расширенный каталог действий (12 новых действий в `actions_registry.py`)**:
    - `website`: открытие URL в веб-браузере по умолчанию с автоподстановкой `https://`.
    - `hotkey_switch`: двухпозиционный переключатель хоткеев с независимыми состояниями State 1 и State 2 (заголовок, иконка, клавиши).
    - `open_path`: запуск/открытие папок или документов через `os.startfile`.
    - `open_app`: изолированный запуск бинарников через `subprocess.Popen(shell=False)` с аргументами и рабочей папкой.
    - `close_window`: мягкое закрытие активного окна Windows через сообщение `WM_CLOSE` (`PostMessageW`).
    - `text_macro`: быстрая вставка текста с поддержкой Unicode/кириллицы через буфер обмена и опциональным Enter.
    - `multimedia`: мультимедийные клавиши Windows через фасады `keybd_event` (Play/Pause, Next, Prev, Stop, Mute, Vol Up/Down).
    - `volume_control`: неблокирующее управление звуком (фокусный процесс, мастер-громкость, микрофон) через Core Audio.
  - **Дискриминированные Pydantic v2 модели параметров (`modules/deck/models.py`)**:
    - Добавлены модели `WebsiteParams`, `HotkeySwitchState`, `HotkeySwitchParams`, `OpenPathParams`, `OpenAppParams`, `CloseWindowParams`, `TextMacroParams`, `MultimediaParams`, `VolumeControlParams` с расширением `ActionType` и фабрикой `DeckActionConfig.get_typed_params()`.
  - **Динамический стек подформ инспектора свойств (`button_property_form.py`)**:
    - Архитектура `QStackedLayout` для бесшовного переключения подформ параметров без вертикального скроллбара (строгое соблюдение бюджета высоты 220 px).
    - `ColorAccentPicker`: горизонтальная панель выбора 5 фирменных неоновых акцентов кнопки (Cyan `#38bdf8`, Emerald `#10b981`, Amber `#f59e0b`, Rose `#f43f5e`, Violet `#a855f7`).
  - **Комплексный сквозной интеграционный сценарий полного цикла E2E (`tests/integration/test_deck_editor_e2e.py`)**:
    - Фазы A..E: Тап ⚙ на 7" экране -> открытие `DeckEditorWindow` на 27" -> настройка Website -> выбор иконки и неонового акцента -> сохранение конфигурации (атомарная запись `.tmp` -> `.bak`) -> реактивный Hot Reload в `DeckView` с сохранением инварианта Stealth Focus (`Qt.NoFocus`).
  - **Полный пакет модульного тестирования ядра и компонентов**:
    - `test_deck_config_adapter.py`: сохранение расширенных полей, изоляция многостраничности, атомарность I/O, восстановление из `.bak`.
    - `test_deck_actions_extended.py`: безопасность Pydantic валидации, мокирование WinAPI, мультимедиа-коды, запуск процессов.
    - `test_deck_property_form_subforms.py`: переключение подформ, выбор цвета акцента, in-place retranslate без потери введенных данных.
    - `test_deck_icon_dialog.py`: модальность, живой поиск, зум 24..64 px, выбор, переключение языка.
  - **Bilingual Localization-First**:
    - 100% паритет RU/EN в `locales/ru.json` и `locales/en.json`, подтвержденный AST-сканером `test_i18n_linter.py`.
  - **Релизные метрики качества**:
    - 418 тестов со статусом **100% PASS** (0 failures, 0 regressions).
- **DuckDeck Editor Icon Ecosystem (Спринт 3 из `.md/deck/edit_func.md`)**:
  - **Контекстное меню быстрого доступа кнопки 'v' (`modules/deck/editor/widgets/key_preview_tile.py`)**:
    - Интерактивное меню `QMenu` в стиле Dark Obsidian v2 под микро-кнопкой `btn_menu`.
    - Пункты: неактивный заголовок `🎨 Иконка кнопки`, `📁 Выбрать из файла...` (системный `QFileDialog`, копирование в `resources/deck/custom_icons/` с генерацией безопасного пути), `📚 Открыть библиотеку иконок...` (`open_library_requested`), `📂 Открыть папку пользовательских иконок` (`os.startfile`), `🗑️ Сбросить иконку`.
    - Новые сигналы `icon_selected = Signal(str)` и `open_library_requested = Signal()`.
  - **Каталог иконок и кэш пиксмапов (`modules/deck/editor/icon_catalog.py`)**:
    - Синглтон `IconCatalog` и потокобезопасный in-memory кэш `IconCache` с предмасштабированием `SmoothTransformation` (устранение задержек GUI при скроллинге).
    - Встроенная библиотека иконок: категории `system`, `apps`, `media`, `glyphs` с рендерингом эмодзи/глифов через `QPainter` на прозрачном фоне.
    - Автосканирование и безопасное копирование пользовательских иконок `resources/deck/custom_icons/` (`.png`, `.svg`, `.ico`, `.jpg`, `.webp`) с разрешением коллизий имен.
    - Двуязычный полнотекстовый поиск (без учета регистра) по ключевым словам `keywords_ru` и `keywords_en`.
  - **Модальный диалог библиотеки иконок (`modules/deck/editor/widgets/icon_library_dialog.py`)**:
    - Диалог `IconLibraryDialog(QDialog)` (580×640 px, модальность `Qt.ApplicationModal`, центрирование на 27" экране).
    - Шапка `HeaderBar` с локализованным заголовком, бейджем счетчика найденных иконок и кнопкой `✕`.
    - Поле живого поиска `SearchBar` с кнопкой мгновенной очистки.
    - Лента категорий (Pills Strip): кнопки-чипы со счетчиками для мгновенной фильтрации.
    - Сетка карточек `IconTileWidget`: подсветка Surface 3 при наведении, неоновый контур `#38bdf8`, одинарный клик для выбора, двойной клик для немедленного подтверждения (`accept()`).
    - Подвал `FooterBar`: переключатель зума сетки (`[-]` 36 px, `[=]` 48 px, `[+]` 60 px), кнопка добавления своих иконок, кнопки «Отмена» и «Выбрать».
  - **Сквозная интеграция событий выбора иконки (`button_property_form.py`, `window.py`, `deck_canvas.py`)**:
    - Вызов библиотеки из инспектора через кнопку `+` и меню `v`, трансляция выбранной иконки в форму, в DTO активного слота и моментальное обновление ячейки на холсте через `canvas.update_cell_icon()`.
  - **Bilingual Localization-First (`locales/ru.json`, `locales/en.json`)**:
    - Пространства `deck.editor.menu.icon` и `deck.editor.dialog.icon_library` со 100% паритетом RU/EN ключей и параметров.
  - **Тестовое покрытие каталога и диалога (`tests/unit/test_deck_icon_catalog.py`, `test_deck_icon_dialog.py`)**:
    - 12 новых тестов на синглтон, категории, двуязычный поиск, кэширование пиксмапов, сканирование папки, геометрию диалога, фильтрацию, зум, выбор и сигналы превью-плитки.
    - Общий объём тестового набора увеличился до **376 passed (100% PASS)**.

## [0.5.2] - 2026-11-22

### Added

- **DuckDeck Editor Core & I/O Integration (Спринт 2 из `.md/deck/edit_func.md`)**:
  - **Singleton-менеджер жизненного цикла (`modules/deck/editor/manager.py`)**:
    - Класс `DeckEditorManager` (потокобезопасный синглтон с методами `open_editor()`, `get_instance()`, `close_editor()`).
    - Автоматическое центрирование окна конфигуратора (1080×740) в рабочей области `primaryScreen` (27" dGPU).
    - Сохранение архитектурного инварианта Stealth Focus: окно создается без родителя (`parent=None`, `isWindow() == True`), не передает клавиатурный фокус на 7" тачскрин.
  - **Интеграция кнопки настроек ⚙ (`modules/deck/widgets/interactive_panel.py`)**:
    - Замена плейсхолдера в `_on_settings_clicked()` на вызов `DeckEditorManager.open_editor(page_id=...)` с отложенным импортом.
    - Тактильная нотификация в бегущей строке: `"Запуск редактора на основном экране..."` / `"Opening editor on primary display..."`.
  - **Двусторонний адаптер данных `DeckConfigAdapter` (`modules/deck/editor/adapter.py`)**:
    - Конвертация `slot_to_dto()` и `dto_to_slot()` со 100% сохранением расширенных полей Pydantic v2 (`status_source`, `color_accent`, `sound_override`, `toggle_action`).
    - Изоляция многостраничной структуры: `load_page_slots()` и `apply_slots_to_page()` предотвращают взаимную утечку данных между страницами (Pages 1..N).
    - Атомарное сохранение `save_deck_config_atomic()`: безопасная запись через временный файл `.tmp` со сбросом системных буферов (`os.fsync`), создание бэкапа `.bak` и атомарная замена `os.replace()`. Защита от повреждения файла при сбоях ввода-вывода.
  - **Кнопка сохранения и хоткей Ctrl+S (`widgets/header_bar.py`, `window.py`)**:
    - Кнопка «💾 Сохранить» в `EditorHeaderBar` со стилями Dark Obsidian v2.
    - Динамическая тактильная индикация успеха сохранения (`"✓ Сохранено!"`, изумрудный цвет, таймер отката 2000 мс).
    - Привязка системного хоткея `QShortcut("Ctrl+S")` в `DeckEditorWindow` с вызовом адаптера и генерацией события шины.
  - **Реактивный Hot Reload макро-панели (`core/event_bus.py`, `modules/deck/view.py`)**:
    - Регистрация глобального сигнала `bus.deck_config_updated`.
    - Подписка `DeckView` с бесшовным in-place обновлением существующих тайлов 2×5 без пересоздания виджетов и мерцания холста.
    - Вывод статуса `"Конфигурация DuckDeck успешно обновлена"` в тикер интерактивной панели.
    - Гарантированная отписка от шины при `cleanup()` без утечек памяти.
  - **Тестовое покрытие I/O и регрессионный сьют (`tests/unit/test_deck_editor_io.py`)**:
    - 10 комплексных тестов на жизненный цикл Singleton, инварианты Stealth Focus, 100% fidelity DTO/Config, изоляцию страниц, атомарность I/O и реактивность шины.
    - Общий объём тестового набора увеличен до **364 passed (100% PASS)**.

## [0.5.1] - 2026-11-22

### Added

- **Dark Obsidian v2 Design System & Editor Polish (Спринт 1 из `.md/deck/edit_func.md`)**:
  - **4-уровневая система поверхностей и палитра Slate (`modules/deck/editor/styles.py`)**:
    - Внедрены токены поверхностей `SURFACE_0_CANVAS` (`#0b0d13`), `SURFACE_1_PANEL` (`#0f141f`), `SURFACE_2_CARD` (`#141924`), `SURFACE_3_HOVER` (`#1c2940`).
    - Внедрена типографика Slate: `TEXT_SLOT_INDEX` (`#475569`), `TEXT_PRIMARY_HIGH` (`#f8fafc`), `TEXT_SECONDARY_MED` (`#94a3b8`), `TEXT_MUTED_SUBTLE` (`#64748b`).
    - Обеспечена 100% обратная совместимость через Re-export Shims (`BG_WINDOW`, `BG_PANEL`, `BG_CARD`, `BG_CELL`, `BORDER_SUBTLE` и др.).
  - **Рефакторинг ячеек сетки `EditorGridCell` (`modules/deck/editor/widgets/grid_cell.py`)**:
    - Устранены все инлайн-стили вызовами `setStyleSheet()`.
    - Добавлены селекторы классов `.CellIndexLabel`, `.CellIconLabel`, `.CellTitleLabel` для точной стилизации в `EDITOR_MAIN_QSS`.
    - Добавлен инвариант `setFocusPolicy(Qt.NoFocus)` для соблюдения Stealth Focus.
  - **Стилизация подложки холста и тачбара (`widgets/touchbar_strip.py`, `touchbar_section.py`)**:
    - Динамический селектор состояния выбора `TouchbarSectionWidget[selected="true"]` с акцентной неоновой окантовкой 2 px (`#38bdf8`).
    - Плавное фоновое выделение при наведении `:hover` (`SURFACE_3_HOVER` `#1c2940`).
  - **Инспектор свойств и превью-плитка (`widgets/key_preview_tile.py`, `button_property_form.py`)**:
    - Плитка `KeyPreviewTile` 84×84 px на базе `SURFACE_2_CARD` с микро-кнопками опций иконки 20×20 px.
    - Контрастный глубокий фон полей ввода `QLineEdit.InspectorLineEdit` (`#101522`) и алый акцент кнопки удаления `InspectorDeleteButton` (`#ef4444`).
  - **Каталог действий и строка поиска (`widgets/action_drawer.py`, `search_bar.py`, `action_category.py`, `action_item.py`)**:
    - Стилизация разделителя панели `QSplitter` с неоновым ховером.
    - Карточки действий `ActionItemCard` и подложки иконок `ActionItemIconBox`.
  - **Модульные тесты стилей и целостности QSS (`tests/unit/test_deck_editor_styles.py`)**:
    - Полная валидация токенов поверхностей, палитры Slate, HEX-форматов и shims.
    - Тесты переключения динамического свойства `selected` ячейки `EditorGridCell` и секции `TouchbarSectionWidget`.
    - Тестовый набор расширен до **329 passed (100% PASS)**.

## [0.5.0] - 2026-11-21

### Added

- **DuckDeck Button & Touchbar Editor (WYSIWYG Configurator, Фазы 1–6 из `.md/deck/edit_but.md`)**:
  - **Каркас окна и стилизация (`modules/deck/editor/window.py`, `styles.py`)**:
    - Класс `DeckEditorWindow` (1080×740, min 960×640) с двухпанельной компоновкой `QSplitter` (соотношение 70/30: рабочая область 756 px / библиотека действий 324 px, `childrenCollapsible=False`).
    - Дизайн-система Dark Obsidian (`#0f0f11`, `#18181b`, `#222227`, `#27272a`, акценты `#38bdf8` / `#0078d4`, типографика Segoe UI, скругления 6 px, тонкие скроллбары 6 px).
    - Безопасная стилизация заголовка окна Win32 DWM `apply_immersive_dark_titlebar()` с изоляцией `OSError`.
    - Реактивный протокол Localization-First (`retranslate_ui()` и подписка на `bus.language_changed`).
  - **Верхняя панель устройств и профилей (`widgets/header_bar.py`)**:
    - Компонент `EditorHeaderBar` (высота 52 px) с кастомными селекторами `DeviceComboBox` и `ProfileComboBox`.
    - Сохранение стабильных `userData` и обновление текста при смене языка без сброса активного выбранного индекса.
    - Перехват пункта `+ New Profile...` с эмиссией сигнала `create_profile_requested`.
    - Сервисные кнопки тулбара (Notifications, Plugins, Settings, Profile) со всплывающими подсказками `QToolTip` в стиле Dark Obsidian.
  - **Интерактивный холст кнопок и тачбара (`widgets/deck_canvas.py`, `grid_cell.py`, `touchbar_section.py`, `pagination_bar.py`)**:
    - Сетка макро-кнопок 2×5: 10 ячеек `GridCellWidget` (80×80 px, отступы 10 px) с визуализацией иконки, заголовка, категории и состояния пустого слота (`+`).
    - Полоса тачбара (3-й ряд) с 3 интерактивными секциями: Media (обложка, трек, плеер), Clock (HH:mm, день недели, дата), Telemetry (CPU/GPU бейджи, график).
    - Подсветка активного выбора акцентной синей рамкой 2 px (`#38bdf8`) и сброс выделения по клику в нейтральный фон или по клавише `Escape`.
    - Панель пагинации `PageNavigationBar` с кнопками переключения страниц и точечными индикаторами (`● ○ ○`).
  - **Инспектор свойств (`widgets/property_inspector.py`, `inspector_widgets.py`)**:
    - Двухрежимный `KeyPropertyInspector` на базе `QStackedWidget`:
      - Режим 0: Плейсхолдер с центрированной подсказкой (`deck.editor.inspector.placeholder_no_selection`).
      - Режим 1: Форма параметров кнопки `ButtonPropertyForm` (превью `KeyPreviewTile`, поле `Title`, селектор `Action`, кнопка захвата хоткея `HotkeyCaptureButton` с интерактивным режимом перехвата и очисткой Backspace/Delete, кнопка удаления `🗑️`).
      - Режимы 2–4: Специализированные формы настройки секций тачбара (`TouchbarMediaForm`, `TouchbarClockForm`, `TouchbarTelemetryForm`).
  - **Библиотека действий и двуязычный поиск (`widgets/action_drawer.py`, `search_bar.py`, `action_category.py`, `action_item.py`, `actions_registry.py`)**:
    - Панель `ActionLibraryDrawer` со строкой поиска `ActionSearchBar` (микро-кнопка очистки `✕`, кнопка вида `☰`).
    - Аккордеон категорий `ActionCategorySection` с независимым сворачиванием секций (шевроны `›` / `⌄`).
    - Карточки действий `ActionItemWidget` с подложками иконок и каскадным переводом названий.
    - Мгновенная двуязычная фильтрация поиска по названию и ключевым тегам `keywords` на русском и английском языках (например, "хоткей" / "hotkey", "папка" / "folder").
    - Плейсхолдер пустого результата поиска с интерполяцией запроса (`deck.editor.drawer.no_results`).
    - Прямое назначение выбранного действия из каталога на выделенный слот холста.
  - **Демо-данные, лончер и CLI интеграция (`demo_data.py`, `demo_launcher.py`, `main.py`)**:
    - Фабрика эталонного датасета `get_demo_editor_profile()` по референсной раскладке.
    - Автономный запуск через `python -m modules.deck.editor.demo_launcher` с предварительной инициализацией Per-Monitor DPI Awareness V2.
    - Интеграция CLI флага `--editor` / `--deck-editor` в главную точку входа `main.py`.
  - **Автоматизированное тестирование (326 тестов, 100% PASS)**:
    - Модульные тесты каркаса окна (`test_deck_editor_window.py`).
    - Модульные тесты верхней панели (`test_deck_editor_header_bar.py`).
    - Модульные тесты холста, ячеек и тачбара (`test_deck_editor_canvas.py`).
    - Модульные тесты инспектора свойств и виджетов форм (`test_deck_editor_inspector.py`, `test_deck_editor_inspector_widgets.py`).
    - Модульные тесты строки поиска и библиотеки действий (`test_deck_editor_search_bar.py`, `test_deck_editor_action_drawer.py`).
    - Модульные тесты CLI флагов `main.py` (`test_main_cli.py`).
    - Сквозной E2E интеграционный тест полного пользовательского пути и Hot Reload (`tests/integration/test_deck_editor_e2e.py`).
    - Общий тестовый набор увеличен с 227 до **326 тестов (100% PASS)**.

## [0.4.2] - 2026-11-20

### Added

- **Подсистема интернационализации (I18n) и сквозная локализация интерфейса (Фазы 1–4)**:
  - **Ядро `core/i18n` (Foundation Layer)**:
    - `I18nManager` (Singleton) с потокобезопасным кэшем, развертыванием словарей в плоскую структуру dot-notation ($O(1)$ поиск) и предзагрузкой `locales/ru.json` и `locales/en.json`.
    - Безопасный форматтер `SafeFormatter` (отсутствие `KeyError`/`IndexError` при неполных аргументах).
    - Симметричный каскад fallback: активный язык $\to$ резервный язык $\to$ raw_key с `logger.warning`.
    - Плюрализация `tp()`: поддержка 3 грамматических форм в русском (`one`, `few`, `many`) и 2 форм в английском (`one`, `other`).
    - Публичный интерфейс ядра: экспорт функций `t()`, `tp()`, `resolve_plural_category()`.
  - **Реактивность UI-каркаса (`core.ui_base.TouchModuleView`)**:
    - Базовый класс экранов автоматически подписывается на сигнал `bus.language_changed`.
    - Виртуальный метод `retranslate_ui()` вызывается при смене языка и в конце сборки виджетов.
    - Гарантированная отписка в `cleanup()` без утечек памяти C++ объектов.
  - **Сквозная миграция всех модулей и экранов интерфейса**:
    - **Audio (`modules/audio`)**: локализация `AudioMixerView` и `SessionCardWidget`, плюрализация количества активных сессий процесса (`audio.sessions.count`), переключение аудиовыхода и Mute.
    - **Deck (`modules/deck`)**: локализация фоновых нотификаций `DeckActionDispatcher`, трех секций интерактивной панели `DeckInteractivePanel` (медиа-пульт, часы/календарь с двуязычным форматированием даты, тикер), `header_bar` и реактивных динамических тайлов (микрофон, аудиовыход, ночной режим).
    - **Telemetry (`modules/telemetry`)**: локализация NOC-дашборда `SensorsView` (шапка, Hero-карточки CPU/GPU, сетка чипов RAM/Net/SSD/Chassis, тултипы спарклайнов) с сохранением непрерывной работы `TelemetryWorker` без перезапуска потока.
    - **Media (`modules/media`)**: локализация навигации `YouTubeView` и элементов управления fallback-плеера.
    - **Showcase (`ui/showcase_view.py`)**: рефакторинг с переходом на наследование от `TouchModuleView`, регистрация карточек диагностики, полная локализация параметров и интеграция сенсорной карточки выбора языка интерфейса (`_create_language_card()`) с кнопками `[ 🇷🇺 Русский ]` и `[ 🇬🇧 English ]`, подсветкой активного состояния, сохранением в `config.json` и мгновенным хот-релоадом локали на вкладке шестеренки `⚙`.
    - **Settings (`modules/settings`)**: кнопки мгновенного переключения языка (`RU` / `EN`), атомарное сохранение в `config.json` и эмиссия сигнала `bus.language_changed`.
    - **Sidebar & Shell (`ui/sidebar.py`, `ui/widgets/mini_media_bar.py`)**: локализация тултипов вкладок сайдбара и кнопки блокировки экрана.
  - **Автоматизированная верификация и тестирование (227 тестов, 100% PASS)**:
    - Модульные тесты `tests/unit/test_i18n.py` (9 тестов).
    - Модульные тесты `tests/unit/test_audio_i18n.py` (3 теста), `tests/unit/test_deck_i18n.py` (3 теста), `tests/unit/test_telemetry_i18n.py` (1 тест), `tests/unit/test_media_i18n.py` (1 тест), `tests/unit/test_showcase_i18n.py` (2 теста), `tests/unit/test_settings_language.py` (7 тестов), `tests/unit/test_i18n_ui.py` (6 тестов), `tests/unit/test_locale_validation.py` (5 тестов).
    - Тест-линтер чистоты строк `tests/unit/test_i18n_completeness.py` (3 теста: 100% паритет ключей, консистентность плейсхолдеров интерполяции, AST-сканер отсутствия сырого кириллического хардкода в UI коде).
    - Сквозной интеграционный тест `tests/integration/test_i18n_hot_reload.py` (проверка полной смены языков RU -> EN -> RU во всех вкладках без перезапуска).
    - Общий тест-сьют увеличен со 181 до **227 тестов (100% PASS)**.

## [0.4.1] - 2026-11-19

### Added

- **DuckDeck v0.4.1 (Этап 4: Режим заглушек Stubs Mode, звуковой движок DeckSoundEngine и DoD верификация)**:
  - **Stubs Mode (`simulation_mode`)**:
    - В `modules/deck/action_dispatcher.py` внедрен флаг `simulation_mode: bool = False`.
    - В режиме симуляции при тапе по кнопке воспроизводится тактильный цикл (`action_started` -> `executing`, `action_finished` -> `success`) с трансляцией сообщения в `bus.deck_notification` без запуска задач в `QThreadPool`.
    - Изолированный антидребезг (cooldown 250 мс) по идентификаторам кнопок.
    - Корневой параметр `"simulation_mode": false` в `config/deck_config.json` с валидацией Pydantic v2.
  - **Звуковой движок интерфейса (`DeckSoundEngine`)**:
    - В `modules/deck/sound_engine.py` реализован движок аппаратных звуковых эффектов (Zero-Latency Audio) на базе `PySide6.QtMultimedia.QSoundEffect` с предзагрузкой семплов в RAM (0 мс задержка, без кражи фокуса и без блокировки Qt Event Loop):
      - `button_click.wav` (клик плитки / tap),
      - `button_sw_page.wav` (переключение страницы / page_switch),
      - `button_offline.wav` (ошибка / блокировка / error),
      - `button_online.wav` (успешное выполнение / success).
    - Управление громкостью (`0.0 .. 1.0`) и включением/выключением из модели `SoundSettings`.
    - Поддержка индивидуального переопределения звука кнопки (`sound_override`).
    - Создан фасад обратной совместимости `core/deck/sound_engine.py` (Re-export Shim) и экспорт в `modules/deck/__init__.py`.
  - **Связка с `DeckView` и жизненный цикл**:
    - Озвучивание тапов по плиткам, смены страниц (свайп/пагинация) и ошибок выполнения.
    - Каскадный метод `cleanup()` с гарантированной остановкой `QSoundEffect` и очисткой ресурсов.
  - **Модульное и интеграционное тестирование**:
    - Создан сьют `tests/unit/test_deck_sound_engine.py` (6 тестов).
    - Расширены сьюты `tests/unit/test_deck_actions.py` и `tests/unit/test_deck_panel.py`.
    - Рекурсивный аудит Stealth Focus (`test_deck_interactive_panel_full_stealth_focus_audit`) — 100% дочерних виджетов имеют `Qt.NoFocus`.
    - Проверка сохранности боевых экшенов `modules/deck/actions/` (`hotkey_sender`, `process_launcher`, `http_client`, `screen_capture`, `audio_device_switcher`).
    - Тест-сьют увеличен со 165 до **181 теста (100% PASS)**.

### Fixed

- **Стабилизация тайминга анимации диммера**:
  - В `tests/unit/test_dimmer.py` оптимизировано ожидание завершения анимации `DimmerOverlay` при высокой нагрузке на процессор во время прогона полного тест-сьюта.

## [0.4.0] - 2026-11-16

### Added

- **DuckDeck v0.4.0 (Этапы 1–3: Архитектурный фундамент, интерактивная панель и кинематика свайпа)**:
  - **Этап 1: Раскладка 2×5 и спецификация ресурсов:**
    - `core/event_bus.py`:
      - Зарегистрированы сигналы `deck_notification = Signal(str)` (трансляция сообщений в тикер панели) и `deck_page_changed = Signal(str)` (синхронизация смены активного профиля).
    - `modules/deck/models.py`:
      - Расширение Pydantic v2 модели `DeckButtonConfig`: `slot_index` (0..9), `category` (`system`, `shortcut`, `program`, `api`), `icon_size` (16..128 px), `icon_path`, `sound_override`.
      - Модель `SoundSettings` (`enabled`, `volume` 0.0..1.0, `default_tap_sound`, `page_switch_sound`, `error_sound`, `success_sound`).
      - Поддержка `simulation_mode` и `sound_settings` в `DeckRootConfig`.
    - `config/deck_config.json`:
      - Актуализация страниц `default` и `grid4x6` под строгую сетку 2x5 (ровно 10 кнопок на страницу со слотами 0..9).
    - `DuckDock.spec`:
      - Регистрация `resources/deck` и `config/deck_config.json` в `datas`, `PySide6.QtMultimedia` в `hiddenimports`.
    - `.gitignore`:
      - Белый список `!DuckDock.spec` для контроля спецификации сборки в Git.
  - **Этап 2: Интерактивная сенсорная панель (`DeckInteractivePanel`):**
    - `modules/deck/widgets/interactive_panel.py`:
      - Создана сенсорная панель 920×216 px (`TouchModuleView`, `Qt.NoFocus`, фон `#111622`, радиус 14 px) с 3 секциями:
        - Левая секция (280 px): медиа-пульт с обложкой 48×48 px, бегущей строкой `MarqueeLabel` и сенсорными кнопками ⏮ ⏯ ⏭ (`media_action_requested` / `media_state_changed`).
        - Центральная секция (360 px): моноширинные цифровые часы 34 px Bold `#38bdf8` с датой, сенсорный трек свайпа и точечная пагинация `DotPagingWidget` (● ○ ○) с кинетическим перекатом точки (220 мс, OutCubic) и световыми шевронами ‹ ›.
        - Правая секция (280 px): мини-индикаторы температур CPU/GPU (`sensors_updated`), `NotificationTicker` для системных уведомлений с затуханием 3с и кнопка настроек ⚙.
  - **Этап 3: Детекция горизонтального свайпа и кинематика переключения страниц:**
    - `modules/deck/widgets/swipe_detector.py`:
      - Реализован кинематический детектор 1-пальцевого горизонтального свайпа `DeckSwipeDetector` (пороги $dt \le 600$ мс, $|dx| \ge 60$ px, угловой фильтр $|dx| > 1.5 \cdot |dy|$).
      - Защита от синтетического клика мыши (`_suppress_mouse_release`).
      - Бесконфликтная изоляция с глобальным 2-пальцевым фильтром `TouchCursorFilter` (`len(points) > 1` беспрепятственно передается выше).
    - `modules/deck/widgets/deck_button.py`:
      - Автоматический сброс нажатия кнопки (`cancel_press()`, возврат в `"idle"`) при смещении пальца $|dx| \ge 20$ px с гарантированным подавлением клика при отпускании (`_swipe_consumed = True`).
    - `modules/deck/widgets/deck_grid.py`:
      - Интеграция `DeckSwipeDetector` на сетку и все кнопки тайлов, плавная Fade-In анимация (160 мс) при смене страниц.
    - `modules/deck/view.py`:
      - Связка свайпов сетки и панели с перелистыванием страниц `next_page()` / `prev_page()` и шиной `bus.deck_page_changed`.
  - **Тестирование и верификация:**
    - Новые сьюты: `tests/unit/test_deck_panel.py`, `tests/unit/test_deck_swipe_isolation.py`, `tests/unit/test_deck_swipe_paging.py`.
    - Общий тест-сьют увеличен до **165 тестов (100% PASS)** без регрессий.
- **Спринт 6: Переход на Feature-First модульную архитектуру и Foundation Decoupling**:
  - `core/ui_base.py`:
    - Базовый абстрактный класс `TouchModuleView(QWidget)` с принудительной политикой `setFocusPolicy(Qt.NoFocus)` и методом жизненного цикла `cleanup()`.
    - Все экранные модули (`SensorsView`, `YouTubeView`, `AudioMixerView`, `DeckView`, `SettingsView`) переведены на наследование от `TouchModuleView`.
  - `modules/` — автономная Feature-First структура модулей:
    - `modules/audio/`: сервис аудиомикшера `service.py` (`AudioManager`), модели `models.py` (`AudioSessionInfo`, `AudioDeviceInfo`), Win32/COM драйвер переключения конечных точек `platform/device_switcher.py`, экран `view.py` (`AudioMixerView`).
    - `modules/telemetry/`: Ring 0 мониторинг `hardware_monitor.py` (`HardwareMonitor`), сборщик XML `aida_reader.py`, фоновый поток `worker.py` (`TelemetryWorker`), буфер метрик `history.py` (`RingBuffer`, `TelemetryHistory`), DTO `models.py` (`TelemetrySnapshot`), NOC-экран `view.py` (`SensorsView`).
    - `modules/media/`: профиль браузера `web_profile.py` (`WebProfileManager`), блокировщик рекламы `interceptor.py` (`AdBlockInterceptor`), сквозной мини-плеер `widgets/mini_media_bar.py` (`MiniMediaBar`), плеер `view.py` (`YouTubeView`).
    - `modules/deck/`: диспетчер действий `action_dispatcher.py` (`DeckActionDispatcher`), Pydantic-модели `models.py`, драйверы `actions/` (`hotkey_sender`, `process_launcher`, `http_client`, `screen_capture`), виджеты `widgets/` (`DeckButtonWidget`, `DotPagingWidget`), экран `view.py` (`DeckView`).
    - `modules/settings/`: валидация и загрузка настроек `config.py` (`AppConfig`, `DisplayConfig`, `StealthConfig`, `load_config`), каркас экрана настроек `view.py` (`SettingsView`).
  - `ui/widgets/`:
    - Выделение переиспользуемых независимых UI-компонентов: `touch_slider.py` (`TouchSlider`), `marquee_label.py` (`MarqueeLabel`), `sparkline.py` (`SparklineWidget`).

### Changed

- **Shell Integration & Direct Imports**:
  - `main.py`: переключен на прямой импорт `load_config` из `modules.settings.config`.
  - `ui/main_window.py`: переключен на прямые импорты представлений экранов из `modules.*.view` (`SensorsView`, `YouTubeView`, `AudioMixerView`, `DeckView`) и конфигурации `AppConfig` из `modules.settings.config`.
  - `ui/sidebar.py`: переключен на прямой импорт `MiniMediaBar` из `modules.media.widgets.mini_media_bar`.
- **Decoupling Audio & Deck**:
  - Полностью устранена циклическая зависимость между `AudioManager` и `DeckActionDispatcher`.
  - Модель `AudioDeviceInfo` перемещена в `modules/audio/models.py`.
  - COM-драйвер `IPolicyConfigClient` изолирован в `modules/audio/platform/device_switcher.py`.
- **Re-export Shims & Backward Compatibility**:
  - Организованы прозрачные фасады обратной совместимости в `core/` и `ui/modules/` с динамическим алиасингом `sys.modules`, сохранившие 100% работоспособность всех внешних потребителей и тестов без регрессий.
- `pyproject.toml`:
  - Версия обновлена до `0.4.0`.
  - Сконфигурирован линтер ruff: исключения служебных папок, правила `E`, `F`, `W`, per-file-ignores для `main.py`, shims и тестов.

## [0.3.0] - 2026-11-15

### Added

- **Спринт 5: Сенсорная макро-панель DuckDeck и управление аудиоустройствами**:
  - `core/deck/`:
    - Модели данных `models.py`: Pydantic V2 схемы конфигурации DuckDeck (`DeckRootConfig`, `DeckPageConfig`, `DeckButtonConfig`, `DeckActionConfig`), типы параметров (`HotkeyParams`, `ProcessParams`, `HttpParams`, `ScreenshotParams`, `AudioDeviceParams`, `SystemParams`), типизированное представление `AudioDeviceInfo`.
    - Диспетчер действий `action_dispatcher.py` (`DeckActionDispatcher`):
      - Асинхронное выполнение задач в глобальном пуле потоков `QThreadPool`.
      - Защита от дребезга нажатий (cooldown 250 мс на тайл).
      - Сигналы обратной связи `action_started`, `action_finished` (успех/ошибка с описанием) и `page_switch_requested`.
    - Действия `core/deck/actions/`:
      - `hotkey_sender.py`: отправка аппаратных скан-кодов через `SendInput` (`KEYEVENTF_SCANCODE`) с поддержкой Win/Ctrl/Alt/Shift, очисткой модификаторов и предварительным восстановлением фокуса целевого окна без активации DuckDock.
      - `audio_device_switcher.py`: прямое управление аудиоустройствами по умолчанию Windows через нативный COM-интерфейс `IPolicyConfigClient` (`eConsole`, `eMultimedia`, `eCommunications`) и циклический переключатель `toggle_audio_device`.
      - `process_launcher.py`: detached-запуск процессов и протоколов (`os.startfile` / `subprocess.Popen` с `CREATE_NO_WINDOW | DETACHED_PROCESS`).
      - `http_client.py`: неблокирующие REST/HTTP-запросы (`urllib.request`) с таймаутами для локальных API (OpenRGB, Home Assistant, OBS).
      - `screen_capture.py`: чистый захват основного экрана 2560×1440 через `QScreen` / `BitBlt` напрямую в буфер обмена `QGuiApplication.clipboard()`.
  - `ui/modules/deck_view.py`:
    - Полноэкранный сенсорный интерфейс макро-панели 944×600 (`DeckView`):
      - Верхняя панель (Header Bar 48 px): динамический селектор страниц, кнопка перезагрузки JSON-конфига и статус.
      - Настраиваемая сетка кнопок (3×5 — 174×168 px или 4×6 — 145×124 px).
      - Сенсорные тайлы (`DeckButtonWidget`): крупные иконки (48×48 px), заголовки и субтитры, кинетическая тактильная обратная связь при нажатии (`_is_pressed`, `_is_executing`), анимация ошибки (тряска Shake) и защита от зависания через сторожевой таймер (Watchdog 5000 мс).
      - Реактивные динамические тайлы (`Live Tiles`): автоматическое обновление иконки и статуса переключателя аудиоустройств (`🎧`/`🔊`) и микрофона (`🎙`/`🔇`) через события `EventBus`.
  - `ui/sidebar.py`:
    - Кнопка вкладки 2 переименована в `btn_deck` с иконкой `🎛` и подсказкой `DuckDeck (Макро-панель и управление)`.
  - `ui/modules/audio_view.py`:
    - Сенсорная кнопка быстрого переключения вывода звука `btn_switch_device` в шапке микшера.
    - Мгновенная синхронизация мастер-громкости и списка сессий при смене устройства по умолчанию.
  - `config/deck_config.json`:
    - Готовая дефолтная конфигурация профилей: «Default» (звук, микрофон, диммер, скриншот, калькулятор, блокнот), «Dev / Tools» (VSCode, Windows Terminal, Chrome, Git GUI), «Gaming» (хоткеи Discord, оверлей, полноэкранный захват).
  - Тестирование:
    - Модульные тесты `tests/unit/test_deck_actions.py`, `tests/unit/test_deck_view.py`, `tests/unit/test_audio_device_switcher.py`.
    - Интеграционный тест `tests/integration/test_deck_integration.py` (сквозная проверка маршрутизации сигналов, микшера и DuckDeck).

### Changed

- `ui/main_window.py`:
  - Заменена статическая заглушка `page_happ` на интерактивную макро-панель `DeckView`.
  - Добавлен жизненный цикл `cleanup()` при закрытии окна.
- `config.json`:
  - Удален устаревший процесс `happ` из списка `tracked_apps`.
- `core/audio_manager.py`:
  - Интегрированы методы управления дефолтными эндпоинтами (`get_playback_devices`, `set_default_playback_device`, `toggle_playback_device`).
  - Добавлено управление состоянием микрофона (`is_mic_muted`, `set_mic_mute`, `toggle_mic_mute`).
  - Добавлено кэширование и метод `invalidate_cache()`.
- `core/event_bus.py`:
  - Добавлены сигналы `playback_device_changed(device_name, device_id)` и `mic_mute_changed(is_muted)`.

## [0.2.0] - 2026-11-14

### Added

- **Спринт 6: Тач-жесты (Swipe Engine), кинетика Dimmer и автономная сборка**:
  - `core/touch_filter.py`:
    - Движок распознавания двухпальцевого вертикального свайпа (`TouchCursorFilter`):
      - Свайп снизу вверх (`avg_dy <= -70px`) — переключение на следующий экран (`+1`).
      - Свайп сверху вниз (`avg_dy >= +70px`) — переключение на предыдущий экран (`-1`).
      - Строгая фильтрация ложных жестов: $len(points) == 2$, $dt \le 500\text{ ms}$, сонаправленность $dy_0 \cdot dy_1 > 0$, отсечение горизонтальных/диагональных движений $|avg\_dy| > 1.3 \cdot |avg\_dx|$.
      - Подавление синтетического клика мыши после завершения жеста (`_suppress_mouse_release = True`).
      - Свободный пропуск одиночных тапов (включая сайдбар) элементам UI без задержек.
  - `resources/manifest.xml`:
    - Windows PE манифест с правами `requireAdministrator` (Ring 0 драйвер LHM) и `PerMonitorV2` DPI Awareness.
  - `build_exe.py` & `build.bat`:
    - Автономный сборщик PyInstaller в режиме `--onedir` (`dist/DuckDock/`) со временем старта <300 мс.
    - Бандлинг ресурсов: `resources/bin/LibreHardwareMonitorLib.dll`, `resources/css/`, `resources/js/`, `config.json`.
    - Твик реестра Windows: автоматическая регистрация `GpuPreference=1;` в `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` для изоляции на iGPU.
    - Автоматическая генерация автономного архива `dist/DuckDock-v0.2.0.zip` (184.9 МБ).
    - Вспомогательный переносимый скрипт `register_igpu.bat`.
  - `tests/unit/test_gestures.py`:
    - 10 сценариев модульного тестирования синтетических тач-событий (свайпы вверх/вниз, таймауты, амплитуда, пинч/зум, циклический переключатель).

### Changed

- `ui/dimmer_overlay.py`:
  - Кинетическая анимация изменения прозрачности через `QVariantAnimation` (200 мс, `QEasingCurve.Type.OutCubic`).
  - Бинарный переключатель `toggle(target_level=0.50)` между 0.0 (день) и 0.50 (ночь).
  - Плавный реверс анимации на лету при повторном нажатии без скачков.
  - Оптимизация `paintEvent` (0% нагрузки на GPU при opacity=0.0).
  - Строгое сохранение инвариантов `Qt.WA_TransparentForMouseEvents`, `Qt.WA_ShowWithoutActivating` и `Qt.NoFocus`.
- `config.json` & `core/config.py`:
  - Значение `"night_mode_opacity"` обновлено с `0.85` до `0.50` (50% затемнение).
- `ui/showcase_view.py`:
  - Управление ночным режимом строго через кнопку `🌙 Включить ночной режим (Диммер)` в разделе «Диагностика».
  - Кнопка диммера удалена из сайдбара (`SidebarDock`) в соответствии со спецификацией.
- `core/config.py`, `core/web_profile.py`, `core/hardware_monitor.py`:
  - Бесшовный fallback поиска конфигурации и ассетов (`config.json`, DLL, CSS, JS) при запуске из `--onedir` скомпилированного пакета (`sys.executable / sys._MEIPASS`).
- `tests/unit/test_dimmer.py`:
  - 12 комплексных тестов кинетики анимации, смены направления на лету, устойчивости к быстрому клику и сквозной интеграции.

### Fixed

- Устранена потенциальная рассинхронизация тач-свайпов и мышиного клика.
- Обеспечен чистый импорт `sys` в модуле `core/web_profile.py`.

## [0.1.5] - 2026-11-14

### Added

- **Спринт 5: Аппаратный мониторинг датчиков Ring 0 (LibreHardwareMonitor) и NOC-дашборд 944×600**:
  - `core/telemetry_model.py`:
    - Строго типизированный датакласс `TelemetrySnapshot` для контракта аппаратной телеметрии:
      - CPU: температура (Ryzen Tctl/Tdie), нагрузка %, тактовая частота GHz, энергопотребление Package Power W.
      - GPU: температура dGPU (RTX 3080) и Hotspot, загрузка GPU %, заполнение VRAM (занято/всего ГБ), энергопотребление W, обороты вентиляторов Fan RPM.
      - RAM: занято/всего ГБ DDR5, процент нагрузки %.
      - Storage: NVMe/SSD температура, активность % чтения/записи.
      - Охлаждение: обороты помпы AIO Pump RPM, кулера CPU, корпусных вентиляторов Chassis Fans RPM, температура VRM материнской платы.
      - Network & Latency: скорость Download/Upload в КБ/с, сетевой пинг (мс) к DNS.
      - Системный статус: Uptime ОС, флаги `is_lhm_active` (Ring 0) и `is_admin` (UAC).
      - Вспомогательные методы `to_dict()`, `from_dict()`, расчет процента `vram_pct`.
  - `core/hardware_monitor.py`:
    - Модуль прямой интеграции с `LibreHardwareMonitorLib.dll` через `pythonnet` (CLR C#/.NET bridge).
    - Автоматический поиск и динамическая загрузка сборки DLL (`sys._MEIPASS`, `resources/bin/LibreHardwareMonitorLib.dll`, системный RTSS LHMDataProvider).
    - Реализация шаблона `UpdateVisitor` (`IVisitor`) для обхода и циклического опроса датчиков материнской платы, CPU, GPU, RAM, накопителей и сети.
    - Приоритезация дискретного GPU (dGPU) над интегрированным (iGPU).
    - Интеллектуальный парсинг сенсоров Ryzen (приоритет датчиков Tctl/Tdie) и Hotspot dGPU.
    - Надежный fallback-режим сбора базовых метрик через `psutil` при отсутствии сборки DLL, прав Администратора UAC или сбое CLR.
    - Проверка прав Windows UAC (`is_admin()`).
  - `core/telemetry_worker.py`:
    - Асинхронный рабочий поток сбора телеметрии `TelemetryWorker` в изолированном `QThread`.
    - Опрос датчиков `HardwareMonitor` и сетевого пинга с интервалом 1000 мс без блокировки GUI-потока (0% дропов FPS).
    - Замер сетевой задержки `measure_network_latency` через быстрый неблокирующий TCP-коннект к DNS (1.1.1.1, 8.8.8.8:53) без потребности в RAW Sockets.
    - Эмиссия сигнала `snapshot_ready(TelemetrySnapshot)` и публикация в шину `bus.sensors_updated(dict)`.
  - `core/telemetry_history.py`:
    - Кольцевой буфер `RingBuffer(maxlen=60)` с константной памятью $O(1)$ для скользящего окна метрик (60 секунд).
    - Фасад `TelemetryHistory` с раздельными буферами для ключевых метрик (CPU Temp/Load, GPU Temp/Load, RAM, Net RX/TX, Ping).
    - Автоматическая очистка и фильтрация невалидных данных (NaN/None/inf).
  - `ui/widgets/sparkline.py`:
    - Аппаратный Sparkline-виджет `SparklineWidget` на базе нативного `QPainter` и векторных кривых Безье (`QPainterPath`).
    - Полупрозрачная градиентная заливка площади под графиком (`QLinearGradient`).
    - Адаптивная цветовая палитра: <60°C Cyan (`#38bdf8`), 60–78°C Amber (`#f59e0b`), >=80°C Crimson (`#ef4444`).
    - Пульсирующий маяк (Beacon dot) на последней точке графика и пунктирная сетка уровней.
    - Полная изоляция отрисовки на iGPU (AMD Radeon Graphics), 0% нагрузки на dGPU.
    - Строгий инвариант `Qt.NoFocus`.
  - `ui/modules/sensors_view.py`:
    - Двухуровневый NOC-дашборд в рабочей области 944×600:
      - **Header Bar (36px):** Живой статус-индикатор драйвера (`● LibreHardwareMonitor Ring 0` / `● Fallback psutil`), UAC badge, системный Uptime в часах/минутах.
      - **Верхний ярус (Hero Cards 2× ~250px):**
        - _CPU Master Card:_ крупная температура Tctl/Tdie (36px с цветовой индикацией), загрузка ядер %, частота GHz, Package Power W, обороты AIO Pump / CPU Fan RPM, 60s живой Sparkline.
        - _GPU Master Card:_ крупная температура dGPU и Hotspot, загрузка %, VRAM Bar (занято/всего ГБ), энергопотребление W, кулеры Fan RPM, 60s живой Sparkline.
      - **Нижний ярус (NOC Grid 4× ~220px):**
        - _RAM DDR5 Card:_ Занято / Всего ГБ, градиентный ProgressBar, мини-спарклайн динамики загрузки.
        - _Network & Ping Card:_ Download / Upload MB/s, Ping (мс), мини-спарклайн сетевой активности.
        - _Storage NVMe Card:_ Температура накопителя, % активности чтения/записи, бейдж накопителя.
        - _Chassis & Motherboard Card:_ Обороты корпусных вентиляторов, температура VRM, статус системы.
    - Соблюдение инварианта `Stealth Focus` (`Qt.NoFocus` на всех элементах).
  - Комплексный набор модульных тестов: `tests/unit/test_hardware_monitor.py`, `test_telemetry_model.py`, `test_telemetry_worker.py`, `test_telemetry_history.py`, `test_sparkline.py`, `test_sensors_view.py` (общее покрытие тестами расширено с 42 до 79 тестов, 100% pass).

## [0.1.4] - 2026-11-14

### Added

- **Спринт 4: Полнофункциональный медиахаб YouTube на iGPU**:
  - `core/web_profile.py`:
    - Синглтон `WebProfileManager` постоянного изолированного профиля `DuckDock_WebProfile`.
    - Директории профиля в `%LOCALAPPDATA%/DuckDock/web_profile/storage` и `.../cache`.
    - Принудительная фиксация cookies авторизации Google (`ForcePersistentCookies`).
    - Ограничение дискового кэша до 256 МБ (`DiskHttpCache`).
    - Подмена User-Agent на актуальный Desktop Chrome (Windows x64) для исключения ошибки авторизации _"This browser or app may not be secure"_.
    - Автоматическая инжекция скриптов тач-темы и блокировщика рекламы через `QWebEngineScript` (`DocumentReady`, `MainWorld`).
  - `core/web_interceptor.py`:
    - Сетевой перехватчик `AdBlockInterceptor` (`QWebEngineUrlRequestInterceptor`).
    - Отсечение запросов к баннерным, рекламным и аналитическим доменам (`googlesyndication.com`, `doubleclick.net`, `googleadservices.com`, `google-analytics.com`, `adservice.google.com`, `/api/stats/ads`, `play.google.com/log`).
  - `resources/css/ytm_touch_theme.css`:
    - Скрытие верхней панели навигации `ytmusic-nav-bar` для оптимизации вертикального пространства 600px.
    - Увеличение нижней панели плеера до 84px с темным фоном `#0f1117`.
    - Крупные сенсорные кнопки (Play/Pause 64x64px, Prev/Next 48x48px).
    - Расширенная полоса прогресса (14px) с ползунком 24x24px.
    - Подавление диалогов неактивности (`ytmusic-you-there-renderer`) и промо-баннеров Premium.
  - `resources/js/ytm_touch_adblock.js`:
    - Авто-скип видеорекламы (`video.currentTime = video.duration`, `playbackRate = 16.0`, `muted = true`).
    - Автоклик по кнопкам пропуска `.ytp-ad-skip-button`.
    - Мост снятия названия трека/исполнителя `window.__duckdock_get_media_state()`.
    - Мост внешнего управления воспроизведением `window.__duckdock_media_action(action)`.
  - `ui/sidebar.py`:
    - Сквозной сенсорный `MiniMediaBar` (ширина 64px) в нижней части сайдбара.
    - Бегущая строка названия трека `MarqueeLabel` с кинетическим авто-скроллом.
    - Сенсорные кнопки управления ⏮ ⏯ ⏭ с инвариантом `Qt.NoFocus`.
    - Быстрый переход на вкладку плеера (вкладка 0) по тапу на мини-бар.
  - `ui/modules/youtube_view.py`:
    - Интеграция `WebProfileManager` и `QWebEnginePage`.
    - Кнопки быстрой навигации: YouTube Music, YouTube, Twitch и кнопка перезагрузки страницы (все `Qt.NoFocus`).
    - Таймер опроса JS-моста (1000 мс) и диспетчеризация сигналов `bus.media_state_changed` и `bus.media_action_requested`.
  - `core/event_bus.py`:
    - Сигналы `media_state_changed(dict)` и `media_action_requested(str)`.
  - Модульные тесты `tests/unit/test_web_profile.py` и `tests/unit/test_youtube_view.py` (все 42 теста успешно проходят).

## [0.1.3] - 2026-11-13

### Added

- **Спринт 3: Модуль сенсорного аудиомикшера (PyCaw Windows Core Audio Mixer)**:
  - `core/audio_manager.py`:
    - Потокобезопасный фасад Windows Core Audio API (`pycaw`, `comtypes`).
    - Модель данных сессии `AudioSessionInfo` (Pydantic v2).
    - Управление общей громкостью Master Volume (`get_master_volume`, `set_master_volume`, `toggle_master_mute`).
    - Сканирование, группировка сессий по PID, фильтрация завершенных (expired) сессий и поддержка системных звуков (PID 0).
    - Разрешение путей `.exe` процессов через кэш `psutil` для извлечения иконок приложений.
    - Управление индивидуальной громкостью и отключением звука (`set_session_volume`, `toggle_session_mute`).
  - `ui/modules/audio_view.py`:
    - Тач-слайдер `TouchSlider` (мгновенный прыжок значения по тачу в любую точку трека `QStyle.sliderValueFromPosition`, `Qt.NoFocus`).
    - Карточка общей громкости Master Volume с крупным сенсорным слайдером и кнопкой Mute (min 48×48px).
    - Интерактивный список активных аудиосессий с иконками приложений (`QFileIconProvider`), ползунками громкости и кнопками быстрого отключения звука.
    - Кинетическая прокрутка списка жестом пальца через `QScroller.grabGesture`.
    - Бесшовное обновление данных раз в 1.5 сек без перерисовки активных виджетов и с защитой от сброса при перетаскивании ползунка.
  - Интеграция в `ui/main_window.py` (вкладка 3 рабочего пространства) и шину событий `core/event_bus.py`.
  - Модульные и компонентные тесты `tests/unit/test_audio_manager.py` и `tests/unit/test_audio_view.py` (34 теста, 100% pass).

## [0.1.0] - 2026-11-13

### Added

- Первичная архитектурная инициализация проекта по стандарту `PROJECT_BOOTSTRAP.md` (Архетип `desktop_gui`).
- Конфигурации среды разработки VS Code (`settings.json`, `launch.json`, `extensions.json`).
- Архитектурные правила и законы кодовой базы в `GEMINI.md`.
- Пакетные файлы автоматизации Windows: `run.bat`, `dev.bat`, `build.bat`, `build_exe.py`.
- Фундаментальные модули ядра:
  - `core/dpi.py` — Per-Monitor DPI Awareness V2.
  - `core/config.py` — Типизированная конфигурация `config.json`.
  - `core/event_bus.py` — Централизованная шина событий и сигналов.
  - `core/window_manager.py` — WinAPI менеджер окон (поиск HWND, удаление заголовков/рамок, тайлинг в 720×600).
  - `core/focus_guardian.py` — Stealth-фокус, `WS_EX_NOACTIVATE`, хук событий переключения и возврат курсора мыши.
  - `core/mouse_barrier.py` — Ограничитель курсора мыши между мониторами.
  - `core/aida_reader.py` — Парсер Shared Memory AIDA64 через `mmap`.
- Графический интерфейс PySide6:
  - `ui/main_window.py` — Главный контейнер 800×600 (Frameless, `WS_EX_NOACTIVATE`).
  - `ui/sidebar.py` — Сайдбар 80×600 с крупными кнопками 64×64 под сенсорные касания.
  - `ui/dimmer_overlay.py` — Полноэкранный сквозной слой регулировки яркости.
  - `ui/showcase_view.py` — Диагностическая панель состояния подсистем.
  - `ui/modules/sensors_view.py` — Карточки аппаратных датчиков.
  - `ui/modules/youtube_view.py` — Тач-оптимизированный медиа-контейнер.
- Набор модульных тестов в `tests/` с покрытием конфигурации, DPI и менеджера окон.
