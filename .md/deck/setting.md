# План архитектуры и реализации: Единый центр настроек DuckDock (`SettingsCenterWindow`)

> **Статус:** Утвержденный план (Actionable Roadmap)  
> **Целевая среда:** Windows 10/11 x64, 27" Primary (2560×1440 dGPU) + 7" Secondary Touchscreen (1024×600 iGPU)  
> **Дизайн-система:** Dark Obsidian v2  

---

## 1. Архитектурное заключение

### Проблема текущего состояния
Сейчас настройки приложения фрагментированы:
- `modules/settings/view.py` (`SettingsView`) существует как read-only экран и не подключен во вкладки `MainWindow` (на 4-й вкладке размещён `ShowcaseView`).
- Редактор кнопок `modules/deck/editor/window.py` (`DeckEditorWindow`) работает как отдельное окно.
- Модули `media`, `telemetry` (`SensorsView`) и `audio` не имеют интерфейса конфигурации.

### Принятая модель: Гибридная архитектура (27" Центр + 7" Quick Settings)
1. **Основной Единый центр настроек (`SettingsCenterWindow`)** открывается как **независимое top-level окно на основном 27" мониторе** (по аналогии с `DeckEditorManager`: `parent=None`, центрирование на `primaryScreen`).
   - **Почему на 27", а не внутри 7" 944×600:** OAuth-авторизация (логины, пароли, 2FA), визуальный конструктор датчиков HardwareMonitor и редактор макро-кнопок (`1080×740`) требуют обычной клавиатуры, мыши и достаточного пространства, не нарушая инвариант `WS_EX_NOACTIVATE` на 7" тачскрине.
2. **На 7" экране** остаётся лёгкий **Quick Settings & Diagnostics** (объединённый `SettingsView` + `ShowcaseView`): быстрые тач-переключатели (язык RU/EN, диммер, быстрый выбор аудиовыхода, режим ввода) и кнопка **«Открыть полный центр настроек»**, вызывающая `SettingsCenterManager.open_settings(tab=...)`.
3. **Мгновенная синхронизация:** все изменения из `SettingsCenterWindow` применяются к 7" оболочке на лету через `core.event_bus.bus` без перезапуска приложения.

### Обязательные инварианты (`GEMINI.md`)
- **The Dependency Rule & Sibling Isolation:** `modules/settings/center/` не импортирует напрямую внутренности `modules.audio`, `modules.telemetry`, `modules.media`, `modules.deck`. Связь — через модели `modules/settings/config.py`, сигналы `EventBus` и инъекцию сервисов/адаптеров.
- **Stealth Focus:** открытие `SettingsCenterWindow` на 27" экране не должно снимать `WS_EX_NOACTIVATE` и `Qt.NoFocus` с `MainWindow` на 7" экране.
- **Localization-First:** 100% строк через `t()` / `tp()`, обязательный `retranslate_ui()`, паритет `locales/ru.json` и `locales/en.json`, прохождение `tests/core/test_i18n_linter.py`.

---

## 2. Структура 5 вкладок Единого центра настроек

| № | Вкладка | Назначение и ключевой функционал |
| :-: | :--- | :--- |
| **1** | **Медиа и учётные записи** | Менеджер сервисов (YouTube, YT Music, Twitch, Яндекс.Музыка, кастомные URL), встроенная авторизация на общем `WebProfileManager` (`DuckDock_WebProfile`), очистка кэша/cookies по домену, переключатель `AdBlockInterceptor`, выбор User-Agent и масштаба (Zoom) для 7" экрана. *(Примечание: Spotify Web Player требует Widevine CDM; управление Spotify рекомендуется через Windows SMTC).* |
| **2** | **Конструктор HardwareMonitor** | Визуальный редактор карточек `SensorsView`: вкл/выкл карточек (CPU, GPU, RAM, Network, NVMe, Chassis), изменение порядка слотов, пресет сетки (*NOC 2+4* / *Компактный* / *Только Hero*), выбор конкретных сенсоров/дисков/интерфейсов, пороги температур (warning/critical), интервал опроса и единицы (°C / °F). |
| **3** | **Редактор кнопок (DuckDeck)** | Встроенный `DeckEditorWidget` (выделенный из `DeckEditorWindow`): сетка 2×5, тачбар, пагинация, Undo/Redo, инспектор свойств и библиотека действий без дублирования кода. |
| **4** | **Звуковые устройства и микрофон** | Управление выводом (`eRender`: выбор Default / Default Communication, пара для быстрого переключения, скрытие лишних HDMI/виртуальных устройств в `AudioMixerView`) и вводом (`eCapture`: список микрофонов, выбор дефолтного, громкость/усиление, Mute). |
| **5** | **Общие настройки** | Полноценное редактирование `AppConfig`: язык интерфейса (`ru`/`en`), целевой монитор (`screen_index`), `fallback_geometry`, `target_fps`, параметры `StealthConfig` и `DimmerConfig`, список `tracked_apps` для авто-тайлинга. |

---

## 3. Матрица ответственности (RACI)

| Этап | Ответственный (R) | Ревью / Аудит (A/C) |
| :--- | :--- | :--- |
| Этап 1: Конфигурация и EventBus | `@fullstack-builder` | `@code-review` |
| Этап 2: Каркас `SettingsCenterWindow` | `@fullstack-builder` | `@code-review` |
| Этап 3: Вкладка 3 (Редактор) + Вкладка 5 (Общие) | `@fullstack-builder` | `@code-review` |
| Этап 4: Вкладка 4 (Аудио и микрофон) | `@fullstack-builder` | `@code-review` |
| Этап 5: Вкладка 1 (Медиа) + Вкладка 2 (HardwareMonitor) | `@fullstack-builder` | `@code-review` |
| Этап 6: Код-ревью, тесты и подготовка к тестированию | `@code-review` / `@bug-hunter` | `@git-release-master` |

---

## 4. Детальный план реализации (Actionable Roadmap)

### Этап 1. Расширение конфигурации и EventBus
- **1.1. Расширение Pydantic-схем (`modules/settings/config.py`):**
  - Добавить `MediaServiceConfig(BaseModel)` (`id`, `label`, `url`, `enabled: bool = True`) и `MediaConfig(BaseModel)` (`default_url`, `adblock_enabled: bool = True`, `zoom_factor: float` `[0.5..2.0]`, `user_agent_mode: Literal["chrome", "firefox"]`, `services: List[MediaServiceConfig]` с дефолтами `youtube_music`, `youtube`, `twitch`).
  - Добавить `TelemetryCardConfig(BaseModel)` (`id`, `visible: bool = True`, `order: int = 0`, `warn_temp: Optional[int]`, `crit_temp: Optional[int]`, `accent_color: Optional[str]`) и `TelemetryConfig(BaseModel)` (`preset: Literal["noc_2_4", "compact_6", "hero_only"]`, `poll_interval_ms` `[250..10000]`, `temp_unit: Literal["C", "F"]`, `source_priority: Literal["lhm", "aida64"]`, `cards: List[TelemetryCardConfig]` с 6 дефолтными карточками: `cpu`, `gpu`, `ram`, `network`, `nvme`, `chassis`).
  - Добавить `AudioConfig(BaseModel)` (`hidden_device_ids`, `quick_toggle_device_ids`, `preferred_mic_id`, `hidden_process_names`).
  - Подключить `media`, `telemetry`, `audio` в `AppConfig` через `Field(default_factory=...)` и экспортировать все новые классы в `__all__` (для совместимости с re-export shim `core/config.py`).
- **1.2. Расширение шины событий (`core/event_bus.py`):**
  - Добавить 4 сигнала `Signal(dict)`: `app_config_updated`, `media_config_updated`, `telemetry_config_updated`, `audio_config_updated` (передача `model_dump()` сохраняет **Dependency Rule** — `core/` не импортирует `modules/`).
- **1.3. Словари локализации (`locales/ru.json`, `locales/en.json`):**
  - Внутри существующего пространства имён `settings` добавить ветку `settings.center` (`title`, `tabs.{media,telemetry,deck,audio,general}`, `actions.{apply,reset,unsaved_warning,open_full_settings}`) со 100% паритетом ключей.
- **1.4. Модульные тесты (`tests/core/test_config.py`):**
  - Проверить дефолтные значения новых секций, обратную совместимость со старым `config.json`, частичные секции, валидацию границ (`zoom_factor`, `poll_interval_ms`) и наличие новых сигналов на `core.event_bus.bus`.

> **Нюансы Этапа 1:**
> - `core/config.py` — re-export shim (`sys.modules[__name__] = _config`), поэтому обновление `__all__` в `modules/settings/config.py` обязательно.
> - Линтер локализации расположен в `tests/core/test_i18n_linter.py` и проверяет ровно 8 корневых пространств имён (новые ключи размещаются строго внутри `settings`).

#### Запуск шагов 1.1–1.4:
```text
@fullstack-builder реализуй Этап 1 из .md/deck/setting.md:
1. В modules/settings/config.py добавь MediaServiceConfig, MediaConfig, TelemetryCardConfig, TelemetryConfig, AudioConfig, подключи их к AppConfig через Field(default_factory=...) и экспортируй в __all__.
2. В core/event_bus.py добавь сигналы app_config_updated, media_config_updated, telemetry_config_updated, audio_config_updated с типом Signal(dict).
3. В locales/ru.json и locales/en.json добавь ветку settings.center (title, tabs.*, actions.*) со 100% паритетом ключей.
4. Добавь тесты совместимости и валидации в tests/core/test_config.py и прогони pytest tests/core/test_config.py tests/core/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит реализации Этапа 1 из .md/deck/setting.md:
Проверь обратную совместимость load_config(), отсутствие импортов modules/ в core/, обновление __all__ и 100% паритет ключей i18n.
```

---

### Этап 2. Каркас Единого центра настроек (`SettingsCenterWindow`)
- **2.1. Базовые контракты вкладок и общая тема (`modules/settings/center/`):**
  - Создать `modules/settings/center/__init__.py` и `modules/settings/center/base.py` с `BaseSettingsTab(QWidget)` (`retranslate_ui()`, `is_dirty()`, `apply_changes()`, `discard_changes()`, сигнал `dirty_changed = Signal(bool)`) и `PlaceholderSettingsTab` для поэтапного подключения вкладок.
  - Создать `modules/settings/center/styles.py` (Dark Obsidian v2, окно `1160×760`, min `980×660`, левая навигация `220px`).
  - Вынести `apply_immersive_dark_titlebar()` из `modules/deck/editor/styles.py` в `core/window_theme.py` (с re-export shim в `deck/editor/styles.py`), чтобы `SettingsCenterWindow` не импортировал `modules.deck`.
- **2.2. Главное окно (`modules/settings/center/window.py`):**
  - `SettingsCenterWindow(QMainWindow)`: левая навигация на 5 вкладок (`Media`, `HardwareMonitor`, `DuckDeck`, `Audio`, `General`) + `QStackedWidget` справа + нижняя панель статуса (`dirty`-индикатор, «Применить», «Закрыть»).
  - Реактивная подписка на `bus.language_changed` + `cleanup()`, метод `set_active_tab(index)`, проверка `any(tab.is_dirty())` в `closeEvent()`.
- **2.3. Синглтон-менеджер (`modules/settings/center/manager.py`):**
  - `SettingsCenterManager` (потокобезопасный `RLock`, `shiboken6.isValid`, `parent=None`, центрирование на `QGuiApplication.primaryScreen()`, `open_settings(tab_index=None)`, `close_settings()`, `reset_instance()`).
- **2.4. Точки входа на 7" экране (`ui/sidebar.py`, `modules/settings/view.py`):**
  - В `ui/sidebar.py` добавить кнопку `btn_settings` (`⚙`, `48px`, `Qt.NoFocus`) над `btn_lock` (бюджет высоты: `454px` из `600px` занято — запас `~92px`), а у `btn_showcase` заменить иконку на `📊`. При клике вызывать `SettingsCenterManager.open_settings(tab_index=self._active_tab)` (индексы 0–4 совпадают 1-в-1).
  - В `modules/settings/view.py` добавить кнопку «Открыть полный центр настроек» (`Qt.NoFocus`).
- **2.5. Тесты (`tests/ui/test_settings_center.py`):**
  - Проверка singleton-поведения, `parent() is None`, `is_dirty()` в `closeEvent()`, `retranslate_ui()` и `Qt.NoFocus` в `SidebarDock`.

> **Нюансы Этапа 2:**
> - Таймеры `FocusGuardian` (`25/80 мс`) при таче на 7" экране не должны перебивать `activateWindow()` нового окна на 27" экране.
> - Иконка `btn_showcase` меняется с `⚙` на `📊`, чтобы избежать дублирования иконок в сайдбаре.

#### Запуск шагов 2.1–2.5:
```text
@fullstack-builder реализуй Этап 2 из .md/deck/setting.md:
1. Вынеси apply_immersive_dark_titlebar в core/window_theme.py (с re-export в modules/deck/editor/styles.py).
2. Создай modules/settings/center/ (base.py, styles.py, window.py с SettingsCenterWindow на 5 вкладок и проверкой is_dirty при закрытии, manager.py с SettingsCenterManager по образцу DeckEditorManager).
3. Добавь кнопку настроек (⚙, Qt.NoFocus) в ui/sidebar.py (заменив иконку btn_showcase на 📊) и кнопку перехода в modules/settings/view.py.
4. Добавь локализацию в locales/ru.json и locales/en.json, напиши тесты в tests/ui/test_settings_center.py и прогони pytest tests/.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит реализации Этапа 2 из .md/deck/setting.md:
Проверь инварианты Stealth Focus на MainWindow, Qt.NoFocus в SidebarDock, Sibling Isolation и чистоту diff.
```

---

### Этап 3. Интеграция Редактора кнопок (Вкладка 3) и Общих настроек (Вкладка 5)
- **3.1. Выделение `DeckEditorWidget` (`modules/deck/editor/widget.py` + `window.py`):**
  - Перенести рабочую логику из `DeckEditorWindow` (`main_splitter` 70/30, слоты, `QUndoStack`, `autosave_timer`, `save_configuration()`, `load_configuration()`, `retranslate_ui()`, `bus` подписки) в `DeckEditorWidget(QWidget)` с сигналом `dirty_changed = Signal(bool)` и `cleanup()`.
  - Перевести `QShortcut` (`Ctrl+S`, `Undo`, `Redo`, `Ctrl+Shift+Z`) на контекст `Qt.WidgetWithChildrenShortcut`, чтобы не конфликтовать с другими вкладками `SettingsCenterWindow`.
  - Оставить `DeckEditorWindow(QMainWindow)` тонкой обёрткой, проксирующей атрибуты/методы к `self.editor_widget` для 100% совместимости со всеми 19 тестами `test_deck_editor_*.py`.
- **3.2. Встраивание Вкладки 3 (`DeckSettingsTab`):**
  - Обёртка `DeckSettingsTab(BaseSettingsTab)`, передаваемая через фабрику/регистрацию без прямого импорта `modules.deck` из `modules.settings.center`.
  - В `modules/deck/widgets/interactive_panel.py` перенаправить открытие редактора на `SettingsCenterManager.open_settings(tab_index=2)`.
- **3.3. Реализация Вкладки 5 (`GeneralSettingsTab`):**
  - Редактирование `AppConfig`: язык (`RU`/`EN`), дисплей (`QGuiApplication.screens()`, `width`, `height`, `target_fps`, `fallback_geometry`), `StealthConfig` (чекбоксы и задержки мс), `DimmerConfig` (`default_opacity`, `night_mode_opacity`, `step`), `tracked_apps` (`name`, `process_name`, `tab_index`, `auto_tile`).
  - Атомарное сохранение через `save_config()` и публикация `bus.app_config_updated.emit(cfg.model_dump())`.
- **3.4. Реакция `MainWindow` и тесты:**
  - Подписать `ui/main_window.py` на `bus.app_config_updated` (обновление `FocusGuardian`, `DimmerOverlay`, `ProcessWatcher`, `reposition_to_subscreen()`).
  - Написать `tests/ui/test_general_settings_tab.py` и прогнать все 19 тестов `test_deck_editor_*.py`.

> **Нюансы Этапа 3:**
> - 19 существующих тестов обращаются к `window.main_splitter`, `window.header_bar`, `window._undo_stack` — обёртка `DeckEditorWindow` обязана их проксировать.
> - `Qt.WidgetWithChildrenShortcut` обязателен для хоткеев встроенного редактора.

#### Запуск шагов 3.1–3.4:
```text
@fullstack-builder реализуй Этап 3 из .md/deck/setting.md:
1. Выдели DeckEditorWidget из modules/deck/editor/window.py в modules/deck/editor/widget.py (с Qt.WidgetWithChildrenShortcut, сигналом dirty_changed и cleanup()), оставив DeckEditorWindow полной обёрткой для обратной совместимости тестов.
2. Встрой Вкладку 3 (DeckSettingsTab) и реализуй Вкладку 5 (GeneralSettingsTab для Display, Dimmer, Stealth, Language, TrackedApps) в SettingsCenterWindow.
3. Подпиши MainWindow на bus.app_config_updated для горячего применения настроек без перезапуска.
4. Добавь локализацию в locales/ru.json и locales/en.json, напиши тесты для GeneralSettingsTab и прогони pytest tests/.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит реализации Этапа 3 из .md/deck/setting.md:
Проверь работу Undo/Redo, Qt.WidgetWithChildrenShortcut, dirty-state при закрытии окна и прохождение всех 19 тестов test_deck_editor_*.py.
```

---

### Этап 4. Аудиоустройства и Микрофон (Вкладка 4)
- **4.1. Поддержка `eCapture` и громкости микрофона (`modules/audio/platform/device_switcher.py`, `modules/audio/service.py`):**
  - В `device_switcher.py` добавить `CAPTURE_DEVICE_PREFIX = "{0.0.1.00000000}."`, выделить общий `_enumerate_devices(prefix, default_id)` для `eRender` и `eCapture`, добавить `get_capture_devices()` и `get_default_capture_device_id()`.
  - В `AudioManager` добавить `get_capture_devices()`, `get_default_capture_device_id()`, `set_default_capture_device(device_id)` (с `self.invalidate_cache()`), `get_mic_volume()`, `set_mic_volume(level)`.
- **4.2. Вкладка 4 (`AudioSettingsTab`):**
  - Секция вывода (`eRender`): выбор Default, отметка устройств для быстрого переключения (`quick_toggle_device_ids`), скрытие ненужных (`hidden_device_ids`).
  - Секция микрофона (`eCapture`): выбор дефолтного микрофона, слайдер громкости, кнопка Mute.
  - Секция фильтра процессов микшера (`hidden_process_names`).
- **4.3. Реакция `AudioMixerView` (`modules/audio/view.py`):**
  - Подписка на `bus.audio_config_updated`: фильтрация скрытых процессов `hidden_process_names` и использование `quick_toggle_device_ids`.
- **4.4. Тесты (`tests/modules/audio/`):**
  - Расширить `test_audio_device_switcher.py`, `test_audio_manager.py`, `test_audio_view.py` моками `AudioUtilities.GetAllDevices()` для префиксов `{0.0.0.00000000}.` и `{0.0.1.00000000}.`.

> **Нюансы Этапа 4:**
> - В `switch_default_device()` проверять результат `CoInitialize()` перед вызовом `CoUninitialize()` в `finally` (защита от `RPC_E_CHANGED_MODE`).
> - При смене дефолтного микрофона обязателен `self.invalidate_cache()`, иначе `_cached_mic_volume` останется от старого устройства.

#### Запуск шагов 4.1–4.4:
```text
@fullstack-builder реализуй Этап 4 из .md/deck/setting.md:
1. В modules/audio/platform/device_switcher.py вынеси _enumerate_devices() для eRender и eCapture ({0.0.1.00000000}.), добавь get_capture_devices() и get_default_capture_device_id().
2. В modules/audio/service.py (AudioManager) добавь get_capture_devices(), set_default_capture_device(), get_mic_volume(), set_mic_volume() с инвалидацией кэша.
3. Реализуй Вкладку 4 (AudioSettingsTab) и подключи фильтрацию по AudioConfig в AudioMixerView через bus.audio_config_updated.
4. Добавь локализацию в locales/ru.json и locales/en.json, напиши unit-тесты с моками pycaw/COM и прогони pytest tests/.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит реализации Этапа 4 из .md/deck/setting.md:
Проверь изоляцию COM-вызовов в modules/audio/platform/, отсутствие дублирования _enumerate_devices и чистоту i18n.
```

---

### Этап 5. Медиа-аккаунты (Вкладка 1) и Конструктор HardwareMonitor (Вкладка 2)
- **5.1. Расширение `WebProfileManager` и `YouTubeView` (`modules/media/`):**
  - В `AdBlockInterceptor` (`interceptor.py`) добавить флаг `enabled: bool`; в `WebProfileManager` (`web_profile.py`) добавить `set_adblock_enabled()`, `set_user_agent_mode()`, `clear_http_cache()`, `clear_cookies()`.
  - В `YouTubeView` (`view.py`) подписаться на `bus.media_config_updated` для динамической перестройки `quick_bar` из `MediaConfig.services` и применения `zoom_factor`.
- **5.2. Вкладка 1 — Медиа и учётные записи (`modules/media/settings_tab.py`):**
  - Кнопки входа (YouTube / Google, Twitch, Яндекс.Музыка, кастомный URL), открывающие ленивый `QDialog` с `QWebEngineView` на общем `WebProfileManager` (уничтожается через `deleteLater()` при закрытии).
  - Управление сервисами `MediaConfig.services`, `default_url`, переключатель AdBlock, User-Agent, слайдер `zoom_factor`, очистка кэша/cookies.
- **5.3. Подготовка `SensorsView` и `TelemetryWorker` (`modules/telemetry/`):**
  - В `TelemetryWorker` (`worker.py`) добавить `set_interval(interval_ms)`.
  - В `SensorsView` (`view.py`) зарегистрировать словарь `self._cards_by_id` (`cpu`, `gpu`, `ram`, `network`, `nvme`, `chassis`), подписаться на `bus.telemetry_config_updated` и реализовать `apply_telemetry_config()`: перестроение макета по `preset` (`noc_2_4`, `compact_6`, `hero_only`) и `visible`/`order` **без пересоздания виджетов карточек** (через `takeAt` + `setVisible`), пороги `warn_temp`/`crit_temp` в `_temp_color_hex()`, пересчёт `°C`/`°F`.
- **5.4. Вкладка 2 — Конструктор HardwareMonitor (`modules/telemetry/settings_tab.py`):**
  - Выбор пресета, включение/выключение и порядок карточек (`↑`/`↓`), инспектор порогов температур и цвета акцента, настройки `poll_interval_ms`, `temp_unit`, `source_priority`.
- **5.5. Тестирование (`tests/modules/media/`, `tests/modules/telemetry/`):**
  - Тесты под `HAS_WEBENGINE=False` (headless), тесты перестройки `SensorsView` и финальный прогон `pytest tests/` включая `tests/core/test_i18n_linter.py`.

> **Нюансы Этапа 5:**
> - Стандартный PySide6 QtWebEngine не включает Widevine CDM — Spotify Web Player с DRM требует внешнего Widevine либо управления через Windows SMTC (`01_universal_media_smtc.md`).
> - Карточки `SensorsView` нельзя пересоздавать при смене пресета, чтобы не терять ссылки в `update_snapshot()` и историю `SparklineWidget`.

#### Запуск шагов 5.1–5.5:
```text
@fullstack-builder реализуй Этап 5 из .md/deck/setting.md:
1. В modules/media/web_profile.py и interceptor.py добавь set_adblock_enabled(), set_user_agent_mode(), clear_http_cache(), clear_cookies(); в YouTubeView реализуй реакцию на bus.media_config_updated.
2. Создай Вкладку 1 (modules/media/settings_tab.py: менеджер сервисов и ленивый диалог OAuth-авторизации на общем WebProfileManager).
3. В modules/telemetry/worker.py добавь set_interval(), а в SensorsView реализуй apply_telemetry_config() (перестроение пресетов noc_2_4/compact_6/hero_only без пересоздания карточек, пороги температур, °C/°F).
4. Создай Вкладку 2 (modules/telemetry/settings_tab.py: конструктор видимости/порядка карточек и порогов).
5. Добавь локализацию в locales/ru.json и locales/en.json, напиши тесты для обеих вкладок и прогони pytest tests/ включая tests/core/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи финальный аудит всех 5 вкладок по .md/deck/setting.md:
Проверь соблюдение Dependency Rule, Sibling Isolation, Stealth Focus, ленивое создание WebEngine в диалоге авторизации и 100% паритет RU/EN локализации.
```

---

### Этап 6. Код-ревью, итоговая проверка тестов и подготовка к тестированию
- **6.1. Многоосевое код-ревью (`@code-review`, STRICT READ-ONLY):**
  - **Архитектура и инварианты:** проверка Dependency Rule (`ui -> modules -> core`), Sibling Isolation (отсутствие прямых импортов между `modules.*`), `WS_EX_NOACTIVATE` и `Qt.NoFocus` на 7" окне, изоляция COM-вызовов в `modules/audio/platform/`, сохранность `apply_immersive_dark_titlebar` в `core/`.
  - **Чистота Diff и жизненный цикл:** отсутствие утечек сигналов `EventBus` (везде реализован `cleanup()`), корректная работа `is_dirty()` во всех 5 вкладках, `Qt.WidgetWithChildrenShortcut` во встроенном `DeckEditorWidget`.
  - **Безопасность и i18n:** отсутствие хардкода строк/кириллицы в UI, 100% паритет `locales/ru.json` и `locales/en.json`.
- **6.2. Автоматическая проверка качества и исправление регрессий (`@bug-hunter`):**
  - Полный прогон всех тестов: `pytest tests/` — 100% `PASS` без пропущенных или ослабленных ассертов.
  - Прогон линтера локализации: `pytest tests/core/test_i18n_linter.py` (паритет ключей, плейсхолдеры `{var}`, AST-сканер).
  - Прогон статического анализатора: `ruff check .` (правила `E`, `F`, `W` из `pyproject.toml`).
  - При обнаружении любых `FAILED` — локализация первопричины и фикс до полного `PASS`.
- **6.3. Подготовка стенда и чеклист ручного приёмочного тестирования (27" + 7"):**
  - Проверка запуска `python main.py` с текущим `config.json` (миграция без ошибок) и проверка сброса/создания `config.json` с нуля.
  - **Чеклист ручного прогона:**
    1. Открытие `SettingsCenterWindow` по кнопке `⚙` в `SidebarDock` — окно центрируется на 27" мониторе, фокус не застревает на 7" экране.
    2. **Вкладка 1 (Медиа):** вход в аккаунт в диалоге на 27" → сессия подхватывается в `YouTubeView` на 7"; изменение `zoom_factor` и списка сервисов обновляет 7" панель без перезапуска.
    3. **Вкладка 2 (HardwareMonitor):** смена пресета (`noc_2_4` / `compact_6` / `hero_only`), скрытие/перестановка карточек и смена `°C`/`°F` мгновенно перестраивают `SensorsView`.
    4. **Вкладка 3 (DuckDeck):** редактирование кнопки, `Ctrl+Z` / `Ctrl+S`, проверка звёздочки `dirty` при закрытии окна.
    5. **Вкладка 4 (Аудио):** смена дефолтного выхода/микрофона, громкость микрофона, скрытие процесса из `AudioMixerView`.
    6. **Вкладка 5 (Общие):** переключение языка `RU` ↔ `EN` (горячее обновление обоих окон), изменение настроек диммера и `StealthConfig`.
- **6.4. Синхронизация документации и памяти (`@git-release-master`):**
  - Обновление версии в `pyproject.toml`, секции в `.md/changelog.md`, `.md/backend.md`, а также памяти Serena и Memory Bank согласно Definition of Done в `GEMINI.md`.

#### Запуск шагов 6.1–6.4:
```text
@code-review проведи итоговый Pre-Flight аудит всей реализации Единого центра настроек по .md/deck/setting.md:
Проверь Dependency Rule, Sibling Isolation, Stealth Focus, отписки EventBus, dirty-state и чистоту diff перед тестированием.
```

```text
@bug-hunter выполни итоговую верификацию и подготовку к тестированию (шаги 6.2–6.3 из .md/deck/setting.md):
1. Прогони pytest tests/, pytest tests/core/test_i18n_linter.py и ruff check . — устрани все найденные ошибки и регрессии.
2. Проверь запуск с существующим config.json и чистым профилем, зафиксируй отчёт о прохождении тестов.
```

```text
@git-release-master заверши релизный чеклист DoD (шаг 6.4 из .md/deck/setting.md):
Обнови pyproject.toml, .md/changelog.md, .md/backend.md и слепки памяти после успешного прохождения всех тестов.
```

