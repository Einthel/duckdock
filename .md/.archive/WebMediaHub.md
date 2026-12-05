# План реализации: Разделение WebMediaHub на отдельные модули (`YouTube`, `YouTube Music`, `Twitch`)

> **Статус:** RFC / Actionable Roadmap (проверено по кодовой базе)  
> **Цель:** Разделить единую вкладку `MediaHubView` (`modules/media/view.py`) на три самостоятельных, включаемых/отключаемых модуля (`youtube`, `youtube_music`, `twitch`) на базе единого параметризованного шаблона `WebAppView` с выносом `SmtcBridge` / `MediaCoordinator` в общий сервис `MediaService` и возможностью No-Code добавления пользовательских веб-модулей (`web:<id>`).

---

## 1. Архитектурные решения и риски

1. **Единый шаблон `WebAppView` вместо клонирования (DRY):**
   - Вместо 3 копий кода создаётся один параметризованный класс `WebAppView(TouchModuleView)` с конфигурацией `WebAppSpec` (`module_id`, `default_url`, `title_key`, `source_name`).
   - Реализуется **ленивая инициализация `QWebEngineView`** (создание и загрузка страницы только при первом показе в `showEvent` / `ensure_loaded()`) для экономии RAM и iGPU VRAM.
2. **Единый `MediaService` (`SmtcBridge` + `MediaCoordinator`):**
   - `SmtcBridge` и `MediaCoordinator` выносятся из `MediaHubView` в общий сервис `modules/media/service.py`, работающий в единственном экземпляре в `MainWindow`, чтобы исключить гонку команд `MiniMediaBar` / `MusicView` / `DashboardView`.
   - `MediaCoordinator` расширяется реестром нескольких embedded-источников и передаёт `module_id` в `bus.media_state_changed`, чтобы `HomeView` подсвечивал live-бейдж `"▶"` только на активной плитке (`youtube`, `youtube_music`, `twitch` или `web:<id>`).
3. **Коллизия `module_id="music"`:**
   - Идентификатор `music` уже занят модулем `MusicView` (`ui/music_view.py`, SMTC Now Playing). Для YouTube Music используется `module_id="youtube_music"`.
4. **Доменная фильтрация `WebProfileManager` и универсальный JS Media Bridge:**
   - Профиль `DuckDock_WebProfile` остаётся общим (бесшовная авторизация Google для YouTube и YouTube Music).
   - Инъекция `ytm_touch_theme.css` ограничивается доменом `music.youtube.com`, а YouTube-специфичные правила `ytm_touch_adblock.js` изолируются по `hostname`, сохраняя универсальный мост `window.__duckdock_get_media_state` / `window.__duckdock_media_action` (HTML5 `<video>`/`<audio>` + `navigator.mediaSession`) для Twitch и пользовательских сервисов.
5. **Глобальное включение/отключение модулей (`disabled_modules`):**
   - В отличие от `hidden_home_modules` (который скрывает только плитки на `HomeView`), `disabled_modules` в `AppConfig` управляет активностью модулей одновременно в `SidebarDock`, `HomeView`, `DuckMainDock` и `MainWindow`.
6. **Снятие хардкода `tab_index >= 5` и защита от коллизий `tracked_apps`:**
   - При расширении `SIDEBAR_MODULES` с 5 (`0..4`) до 7 (`0..6`) модулей в `MainWindow._sync_dynamic_app_tabs()` убираются все константы `5` и `default=4` — используется динамический `base_idx = len(SIDEBAR_MODULES)`.
   - Предусматривается безопасная миграция/пересчёт `tab_index` для `tracked_apps` из старых `config.json` (где индексы `5` и `6` теперь заняты `audio` и `showcase`), а также единое распределение динамических индексов `workspace` между `web:<id>` (Этап 5) и `tracked_apps`.
7. **Вертикальная компоновка `SidebarDock` (высота 600 px):**
   - При 7 встроенных кнопках (`64×60 px`, `spacing=6`, `margins=8`, кнопка настроек `64×48 px`) суммарная высота составляет `526 px`. Добавление динамических вкладок `tracked_apps` или `web:<id>` превысит `600 px`, поэтому `SidebarDock` должен поддерживать адаптивное сжатие до `TOUCH_MIN_SIZE` (`48 px`) или сенсорный вертикальный скролл (`QScrollArea` без скроллбаров, `Qt.NoFocus`).

---

## 2. Матрица ответственности (RACI)

| Этап | Суть работ | Исполнитель (R) | Аудит (A/C) |
|---|---|---|---|
| **Этап 1** | Декомпозиция `MediaCoordinator` / `SmtcBridge` (`MediaService`) и создание параметризованного `WebAppView` | `@fullstack-builder` | `@code-review` |
| **Этап 2** | Доменная изоляция скриптов в `WebProfileManager`, SVG-иконки и локализация RU/EN | `@fullstack-builder` | `@code-review` |
| **Этап 3** | Регистрация модулей в `MODULE_REGISTRY`, `disabled_modules`, миграция `config.json` и UI настроек | `@fullstack-builder` | `@code-review` |
| **Этап 4** | Интеграция в `MainWindow` / `SidebarDock` / `HomeView` / `DuckMainDock`, снятие хардкода `tab_index >= 5` | `@fullstack-builder` | `@code-review` |
| **Этап 5** | Пользовательский конструктор веб-модулей (UI добавления сервиса с иконкой и авторегистрацией `web:<id>`) | `@fullstack-builder` | `@code-review` |
| **Этап 6** | Актуализация и дописание unit/integration/i18n-тестов | `@bug-hunter` | `@code-review` |
| **Этап 7** | Документация и Release DoD | `@git-release-master` | `@code-review` |

---

## 3. Этапы реализации

### Этап 1. Вынос медиа-сервиса и шаблон `WebAppView`
**Цель:** Отвязать `SmtcBridge` и `MediaCoordinator` от конкретного UI-виджета и заменить монолитный `MediaHubView` на переиспользуемый параметризованный компонент с ленивой загрузкой Chromium.

1. **1.1. Вынос `MediaService` (`modules/media/service.py`) и арбитраж в `MediaCoordinator` (`modules/media/coordinator.py`):**
   - Создать `MediaService(QObject)` — единый владелец `SmtcBridge` и `MediaCoordinator` (инициализируется один раз в `MainWindow`, запускает `smtc_bridge.start()`, освобождает ресурсы в `cleanup()`).
   - Добавить в `MediaCoordinator` реестр нескольких встроенных источников:
     - `register_embedded_source(source_id: str, action_handler: Callable[[str], None])`
     - `unregister_embedded_source(source_id: str)`
     - `set_active_embedded_source(source_id: Optional[str])`
     - `update_embedded_state(state: dict, source_id: Optional[str] = None)`
   - Реализовать арбитраж embedded-источников: команды `bus.media_action_requested` направляются в воспроизводящий (`is_playing=True`) источник, а при паузе — в последний активный/видимый `WebAppView`.
   - Включать `module_id` (идентификатор активного `source_id`) в payload сигнала `bus.media_state_changed` для корректной индикации в `HomeView`.
2. **1.2. Модель `WebAppSpec` (`modules/media/models.py`) и шаблон `WebAppView` (`modules/media/view.py`):**
   - Добавить `WebAppSpec` (`module_id: str`, `default_url: str`, `title_key: str`, `source_name: str`, `custom_title: Optional[str] = None`).
   - Наследовать `WebAppView` от `core.ui_base.TouchModuleView` (`Qt.NoFocus` на всех контейнерах, кнопках и `QWebEngineView`).
   - Реализовать **ленивую инициализацию `QWebEngineView`** в `ensure_loaded()` (вызывается из `showEvent()` при первом открытии вкладки или при явном `navigate()`): до первого открытия создаётся лёгкий контейнер без процесса рендерера Chromium и без запуска `_state_poll_timer`.
   - Убрать верхнюю панель переключения сервисов (`_services_layout`), оставив компактный заголовок (`lbl_header`), скрытую по умолчанию кнопку авторизации `btn_login` и кнопку перезагрузки `btn_reload` (`TOUCH_MIN_SIZE`).
   - Сохранить поддержку `HAS_WEBENGINE == False` (fallback-плеер) и адаптивный User-Agent при переходах на `accounts.google.*` / `accounts.youtube.*`.
   - Реализовать `retranslate_ui()` и `cleanup()` (остановка `_state_poll_timer`, вызов `unregister_embedded_source`, отписка от `EventBus`).
   - Сохранить переходные алиасы `MediaHubView` / `YouTubeView` (по умолчанию с конфигурацией YouTube / YouTube Music) для обратной совместимости импортов и существующих тестов.

```text
#### Запуск шагов 1.1–1.2:
@fullstack-builder реализуй Этап 1 (шаги 1.1–1.2) из .md/WebMediaHub.md:
1. Создай modules/media/service.py (MediaService) и расширь MediaCoordinator в modules/media/coordinator.py реестром и арбитражем нескольких embedded-источников с передачей module_id в bus.media_state_changed.
2. Добавь WebAppSpec в modules/media/models.py и реализуй параметризованный WebAppView(TouchModuleView) в modules/media/view.py с ленивой инициализацией QWebEngineView в showEvent/ensure_loaded, Qt.NoFocus, retranslate_ui() и cleanup().
3. Сохрани совместимость алиасов MediaHubView / YouTubeView и fallback при HAS_WEBENGINE == False.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Этапа 1 из .md/WebMediaHub.md:
Проверь, что SmtcBridge и MediaCoordinator создаются в единственном экземпляре, QWebEngineView не создаётся до первого showEvent(), соблюдены Qt.NoFocus и корректная отписка от EventBus в cleanup().
```

---

### Этап 2. Доменная фильтрация `WebProfileManager`, JS-мост, иконки и локализация
**Цель:** Гарантировать бесшовную работу общего профиля авторизации Google (`DuckDock_WebProfile`), не сломать управление плеером на Twitch/сторонних сайтах и подготовить визуальные/текстовые ресурсы для всех трёх модулей.

1. **2.1. Изоляция скриптов по `hostname` без потери Media Bridge (`modules/media/web_profile.py`, `resources/js/`):**
   - В `WebProfileManager._inject_user_scripts()` ограничить инъекцию `ytm_touch_theme.css` доменом `music.youtube.com`, чтобы стили YouTube Music не искажали `youtube.com`, `twitch.tv` и пользовательские веб-сервисы.
   - Вынести универсальный HTML5/MediaSession-мост (`window.__duckdock_get_media_state` и `window.__duckdock_media_action`) из `resources/js/ytm_touch_adblock.js` в отдельный скрипт (или изолировать YouTube-специфичные DOM-селекторы адблока проверкой `hostname.includes('youtube.com')`), чтобы опрос состояния и кнопки Play/Pause/Next/Prev продолжали работать на Twitch и сторонних веб-сервисах.
   - Сохранить `DuckDock_Google_Auth_Evasion` для `accounts.google.*` и `accounts.youtube.*` без регрессий `AdBlockInterceptor`.
2. **2.2. Иконки модулей (`resources/icons/apple/`):**
   - Добавить SVG-иконки `youtube_music.svg` и `twitch.svg` в `resources/icons/apple/` (рядом с существующей `youtube.svg`).
3. **2.3. Локализация (`locales/ru.json`, `locales/en.json`):**
   - Добавить ключи для `youtube`, `youtube_music`, `twitch` (названия в сайдбаре `sidebar.tabs.youtube`, `sidebar.tabs.youtube_music`, `sidebar.tabs.twitch`, заголовки страниц `WebAppView`, описания, тексты переключателей включения/отключения модулей и конструктора сервисов) со 100% паритетом ключей RU/EN.

```text
#### Запуск шагов 2.1–2.3:
@fullstack-builder реализуй Этап 2 (шаги 2.1–2.3) из .md/WebMediaHub.md:
1. В modules/media/web_profile.py и resources/js/ изолируй CSS-тему YTM по music.youtube.com и YouTube-специфичный adblock по youtube.com, сохранив универсальный JS-мост __duckdock_get_media_state / __duckdock_media_action для Twitch и других сервисов.
2. Добавь SVG-иконки youtube_music.svg и twitch.svg в resources/icons/apple/.
3. Добавь двуязычные ключи локализации для трёх модулей и управления их активностью в locales/ru.json и locales/en.json.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Этапа 2 из .md/WebMediaHub.md:
Проверь работу Google Auth evasion на accounts.google.*, отсутствие конфликта JS-моста на twitch.tv, отсутствие регрессий AdBlockInterceptor и прохождение tests/core/test_i18n_linter.py.
```

---

### Этап 3. Регистрация модулей и механизм включения/отключения
**Цель:** Зарегистрировать 3 самостоятельных модуля в ядре, обеспечить безопасную миграцию старых конфигов и добавить управление активностью модулей в центре настроек.

1. **3.1. Обновление `core/module_registry.py`:**
   - Заменить `media` в `MODULE_REGISTRY` на три дескриптора:
     - `youtube` (`sidebar_index=0`, `settings_tab_id="media"`, `show_on_home=True`, `icon_path="resources/icons/apple/youtube.svg"`)
     - `youtube_music` (`sidebar_index=1`, `settings_tab_id="media"`, `show_on_home=True`, `icon_path="resources/icons/apple/youtube_music.svg"`)
     - `twitch` (`sidebar_index=2`, `settings_tab_id="media"`, `show_on_home=True`, `icon_path="resources/icons/apple/twitch.svg"`)
   - Сдвинуть `sidebar_index` для `telemetry` (`3`), `deck` (`4`), `audio` (`5`), `showcase` (`6`).
   - Добавить хелперы фильтрации активных модулей с учётом `disabled_modules` (для `SIDEBAR_MODULES` и `HOME_MODULES`).
2. **3.2. Схема конфигурации и миграция (`core/config_schema.py`):**
   - Добавить поле `disabled_modules: List[str] = Field(default_factory=list)` в `AppConfig` с обратной совместимостью при загрузке старых `config.json`.
   - Добавить защиту при миграции старых `config.json`: если у `tracked_apps` сохранены `tab_index` в диапазоне `5..6` (которые раньше шли после 5 встроенных вкладок, а теперь заняты `audio` и `showcase`), сдвигать их индексы за пределы `len(SIDEBAR_MODULES)` (или перераспределять динамически при загрузке).
3. **3.3. UI управления модулями (`modules/media/settings_tab.py`):**
   - Добавить блок переключателей включения/отключения веб-модулей (`YouTube`, `YouTube Music`, `Twitch`) в `MediaSettingsTab` (управляющий списком `cfg.disabled_modules`).
   - При сохранении (`apply_changes()`) перечитывать актуальный `cfg = load_config(self._config_path)` (Anti Lost-Update), обновлять только соответствующие записи в `cfg.disabled_modules`, проверять возвращаемое значение `save_config(cfg, self._config_path)` и эмитить `bus.app_config_updated.emit(cfg.model_dump())` наряду с `bus.media_config_updated`.

```text
#### Запуск шагов 3.1–3.3:
@fullstack-builder реализуй Этап 3 (шаги 3.1–3.3) из .md/WebMediaHub.md:
1. Зарегистрируй модули youtube, youtube_music и twitch в core/module_registry.py, обнови sidebar_index последующих модулей и добавь хелперы фильтрации по disabled_modules.
2. Добавь disabled_modules и миграцию конфликтующих tab_index (5..6) у tracked_apps в core/config_schema.py.
3. Реализуй UI включения/отключения модулей в modules/media/settings_tab.py с защитой от Lost-Update, проверкой save_config() и эмиссией bus.app_config_updated.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Этапа 3 из .md/WebMediaHub.md:
Проверь отсутствие коллизий module_id (music vs youtube_music), сохранность disabled_modules при сохранении других вкладок (включая _config_path=None) и консистентность SETTINGS_TAB_ORDER.
```

---

### Этап 4. Интеграция в оболочку (`MainWindow`, `SidebarDock`, `HomeView`, `DuckMainDock`)
**Цель:** Подключить 3 модуля к рабочему пространству, навигации и динамическому скрытию/отключению без поломки внешних приложений `tracked_apps` и без переполнения сайдбара по высоте.

1. **4.1. Обновление `MainWindow` (`ui/main_window.py`):**
   - Инициализировать `self.media_service = MediaService(parent=self)` и передать его в `WebAppView`.
   - Заменить одиночную `self.page_yt` на 3 экземпляра `WebAppView` (`page_youtube`, `page_youtube_music`, `page_twitch`).
   - В `_sync_dynamic_app_tabs()` полностью убрать хардкод `5` / `default=4`: использовать `base_idx = len(SIDEBAR_MODULES)` и `default = base_idx - 1`.
   - В `_on_open_app_requested(app_id)` игнорировать отключённые через `disabled_modules` модули и поддержать fallback для устаревшего `app_id == "media"` -> `"youtube"`.
   - Обрабатывать `disabled_modules` в `_on_app_config_updated()`: если текущая активная вкладка оказалась отключена, переключаться на первую доступную вкладку (или на `HomeView` в режиме `duckmain`).
   - В `_cleanup()` вызывать `cleanup()` у `page_youtube`, `page_youtube_music`, `page_twitch` и `self.media_service`.
2. **4.2. Обновление `SidebarDock` (`ui/sidebar.py`):**
   - Поддержать динамическое скрытие/показ кнопок навигации по `disabled_modules` (при инициализации и реактивно по `bus.app_config_updated`, с отпиской в `cleanup()`).
   - Обеспечить корректную компоновку по высоте `600 px` при 7 встроенных + динамических кнопках (`tracked_apps` / `web:<id>`): адаптивное уменьшение высоты кнопок до `TOUCH_MIN_SIZE` (`48 px`) или прокручиваемый контейнер `QScrollArea` (`Qt.NoFocus`, без полос прокрутки).
   - Сохранить `self.btn_yt = self._nav_buttons_by_id["youtube"]` для обратной совместимости.
3. **4.3. Обновление `HomeView` и `DuckMainDock` (`ui/home_view.py`, `ui/duckmain_dock.py`):**
   - В `HomeView._collect_items()` фильтровать `HOME_MODULES` с учётом `hidden_home_modules` и `disabled_modules`.
   - В `HomeView._on_media_state_changed(state)` заменить хардкод `self._set_live_badge("media", ...)` на динамический `module_id` из `state` (сброс бейджа на предыдущих медиа-плитках и показ `"▶"` на активной).
   - В `DuckMainDock` обновить `DEFAULT_MRU_APPS` на `("youtube", "youtube_music", "deck", "audio")` (4 слота), фильтровать `disabled_modules` при отрисовке/обновлении MRU (подписка на `bus.app_config_updated` с отпиской в `cleanup()`).

```text
#### Запуск шагов 4.1–4.3:
@fullstack-builder реализуй Этап 4 (шаги 4.1–4.3) из .md/WebMediaHub.md:
1. Интегрируй MediaService и page_youtube / page_youtube_music / page_twitch в ui/main_window.py, замени хардкод tab_index >= 5 и default=4 в _sync_dynamic_app_tabs() на len(SIDEBAR_MODULES), обнови _on_open_app_requested и _cleanup().
2. Обнови ui/sidebar.py для реактивной фильтрации disabled_modules и безопасной компоновки по высоте 600px при >7 кнопках.
3. Обнови ui/home_view.py (фильтрация disabled_modules, динамический live-бейдж по module_id) и ui/duckmain_dock.py (DEFAULT_MRU_APPS и фильтрация disabled_modules).

#### Pre-Flight проверка:
@code-review проведи аудит реализации Этапа 4 из .md/WebMediaHub.md:
Проверь инварианты Stealth Focus (Qt.NoFocus на всех новых контейнерах/кнопках), корректность работы tracked_apps в MainWindow, отсутствие переполнения 600px в SidebarDock и отсутствие утечек в _cleanup().
```

---

### Этап 5. Пользовательский конструктор веб-модулей (No-Code добавление сервисов)
**Цель:** Дать пользователю удобный способ добавлять любые новые видео/аудио-сервисы (Kick, VK Video, Rutube, Spotify Web и т.д.) прямо из интерфейса без правки кода — с выбором иконки и автоматической регистрацией как полноценного модуля.

1. **5.1. Расширение `MediaServiceConfig` (`core/config_schema.py`):**
   - Добавить поля:
     - `icon_path: Optional[str] = None` — путь к пользовательской SVG/PNG-иконке (хранится как относительный путь через `to_relative_resource_path()` или путь к скопированному ресурсу);
     - `accent_color: str = "#38bdf8"` — цвет акцента / градиента плитки в `HomeView`;
     - `register_as_module: bool = False` (для новых сервисов, создаваемых пользователем в UI, по умолчанию `True`; для встроенных дефолтов — `False`, чтобы не дублировать `youtube`, `youtube_music`, `twitch`).
2. **5.2. UI добавления и выбора иконки (`modules/media/settings_tab.py`):**
   - Добавить кнопку «Добавить сервис / модуль» и диалог (или форму): Название, URL (валидация `http://`/`https://`), автогенерация уникального `id` (с защитой от коллизий с `MODULES_BY_ID` и существующими сервисами), Выбор иконки (`QFileDialog` + предпросмотр, по аналогии с `DuckMainSettingsTab`), Цвет акцента, Чекбокс «Зарегистрировать как модуль», Вкл/Выкл.
   - При сохранении (`apply_changes()`) эмитить `bus.app_config_updated` и `bus.media_config_updated` для мгновенного появления нового модуля без перезапуска.
3. **5.3. Динамическое монтирование в оболочке (`ui/main_window.py`, `ui/sidebar.py`, `ui/home_view.py`, `ui/duckmain_dock.py`):**
   - Согласовать единую схему индексов `workspace` в `MainWindow`: `0 .. len(SIDEBAR_MODULES)-1` — встроенные модули, далее динамические пользовательские `web:<id>`, далее внешние `tracked_apps` (без пересечения индексов).
   - Для каждого `MediaServiceConfig` с `register_as_module=True` и `enabled=True` (и не входящего в `disabled_modules`) динамически создавать `WebAppView` в `MainWindow`, добавлять кнопку в `SidebarDock`, плитку в `HomeView` (с `icon_path` или буквенной заглушкой и `accent_color`) и поддержку открытия/MRU в `DuckMainDock` (`app_id="web:<id>"`).
   - При удалении или отключении пользовательского модуля вызывать `cleanup()` у его `WebAppView`, удалять виджет из `workspace` и перестраивать навигацию.
4. **5.4. Авторизация в пользовательских веб-сервисах (`modules/media/settings_tab.py`, `modules/media/web_profile.py`):**
   - Пользовательские `WebAppView` используют единый профиль `WebProfileManager` (`DuckDock_WebProfile` с `ForcePersistentCookies`, общим `cookieStore()` и обходом Google OAuth), поэтому вход работает как прямо внутри модуля (например, по QR-коду), так и через `MediaOAuthDialog` на основном мониторе (рекомендуемый способ для ввода пароля и 2FA без конфликта с `Qt.NoFocus` на 7" панели).
   - В `MediaSettingsTab` добавить кнопку «Войти» на карточке/строке пользовательского сервиса, вызывающую `self.open_oauth_dialog(svc.url, svc.id)` (с перезагрузкой cookies и эмиссией `bus.media_auth_updated` при закрытии), без ручного копирования ссылки в `edt_custom_auth_url`.
   - В `WebProfileManager` поддержать базовую проверку статуса авторизации для пользовательских сервисов по наличию cookies домена `urlparse(svc.url).hostname`.

```text
#### Запуск шагов 5.1–5.4:
@fullstack-builder реализуй Этап 5 (шаги 5.1–5.4) из .md/WebMediaHub.md:
1. Расширь MediaServiceConfig в core/config_schema.py полями icon_path, accent_color и register_as_module.
2. Добавь в modules/media/settings_tab.py форму/диалог добавления нового веб-сервиса с валидацией URL/ID, выбором иконки (QFileDialog + превью), флагом регистрации как модуля и кнопкой «Войти» через MediaOAuthDialog.
3. В WebProfileManager (modules/media/web_profile.py) добавь проверку статуса cookies по домену пользовательского сервиса.
4. Реализуй динамическое создание WebAppView (web:<id>), согласованное индексирование workspace (без конфликтов с tracked_apps) и отображение в MainWindow, SidebarDock, HomeView и DuckMainDock без перезапуска.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Этапа 5 из .md/WebMediaHub.md:
Проверь валидацию URL/ID (защита от дубликатов и пустых значений), корректность cleanup() при удалении/отключении пользовательского модуля, работу MediaOAuthDialog на общем профиле для сторонних сервисов, отсутствие коллизий индексов с tracked_apps и отсутствие хардкода строк (i18n).
```

---

### Этап 6. Тестирование и регрессионный аудит
**Цель:** Актуализировать существующие тесты под новую структуру модулей и покрыть все новые сценарии.

1. **6.1. Обновление существующих тестов:**
   - Адаптировать `tests/integration/test_phase3_architecture.py` (новый состав `SIDEBAR_MODULES` из 7 модулей и индексы `0..6`).
   - Адаптировать `tests/integration/test_phase2_prod_integrity.py` (проверка `view.btn_yt is None` / структуры `WebAppView`).
   - Адаптировать `tests/core/test_i18n_hot_reload.py` и `tests/ui/test_i18n_ui.py` (`sidebar.btn_yt.toolTip()`, динамические вкладки после 7 модулей).
   - Адаптировать `tests/ui/test_home_view.py` и `tests/ui/test_duckmain_settings_tab.py` (новое количество `HOME_MODULES` — 9 элементов, пагинация `PAGE_SIZE = 8`).
   - Адаптировать `tests/modules/media/test_media_hub_view.py`, `tests/modules/media/test_media_coordinator.py`, `tests/modules/media/test_media_settings_tab.py`.
2. **6.2. Новые тесты:**
   - Unit-тесты на `WebAppView` (отсутствие `QWebEngineView` до `showEvent()`, ленивая загрузка при показе, `retranslate_ui()`, `cleanup()`).
   - Тесты на `MediaCoordinator` / `MediaService` при одновременной регистрации 3 `WebAppView` (арбитраж команд и `module_id` в `media_state_changed`).
   - Тесты на `disabled_modules`, миграцию `tracked_apps` с `tab_index in (5, 6)`, пользовательские веб-модули `web:<id>` и сохранение настроек при `_config_path=None`.
   - Прогон `pytest tests/`, `tests/core/test_i18n_linter.py` и `ruff check .`.

```text
#### Запуск шагов 6.1–6.2:
@bug-hunter реализуй Этап 6 (шаги 6.1–6.2) из .md/WebMediaHub.md:
1. Актуализируй тесты в tests/integration/test_phase3_architecture.py, tests/integration/test_phase2_prod_integrity.py, tests/core/test_i18n_hot_reload.py, tests/ui/test_i18n_ui.py, tests/ui/test_home_view.py, tests/ui/test_duckmain_settings_tab.py и tests/modules/media/.
2. Напиши тесты на ленивую инициализацию WebAppView, арбитраж источников в MediaCoordinator, disabled_modules, миграцию tracked_apps и динамические пользовательские веб-модули web:<id> (включая _config_path=None).
3. Прогони pytest tests/, tests/core/test_i18n_linter.py и ruff check . до 100% PASS.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Этапа 6 из .md/WebMediaHub.md:
Убедись в отсутствии пропущенных/ослабленных ассертов, покрытии production-ветки _config_path=None и чистоте diff.
```

---

### Этап 7. Документация и Release DoD
**Цель:** Привести документацию, версии и память проекта в соответствие с кодовой базой.

1. Проверить финальный прогон `pytest tests/`, `tests/core/test_i18n_linter.py` и `ruff check .`.
2. Обновить `.md/backend.md` (схема модулей, `MediaService`, `WebAppView`, `MODULE_REGISTRY`).
3. Добавить запись в `.md/changelog.md` и при необходимости обновить версию в `pyproject.toml`.
4. Актуализировать слепок `architecture` в Serena и `activeContext.md` / `progress.md` в Memory Bank.

```text
#### Запуск этапа 7 (Документация и Release DoD):
@git-release-master выполни Этап 7 из .md/WebMediaHub.md:
1. Обнови .md/backend.md и .md/changelog.md (и при необходимости версию в pyproject.toml).
2. Актуализируй слепок архитектуры в Serena и файлы activeContext.md / progress.md в Memory Bank.
3. Проверь прохождение тестов/линтеров (pytest tests/, tests/core/test_i18n_linter.py, ruff check .), готовность ветки и подготовь коммит.
```

---

## 4. Правила создания модулей для веб- и видеосервисов (Developer Guide)

### 4.1. Где брать «шаблон страницы» и какие классы/методы использовать
- **Шаблон страницы:** `WebAppView` в `modules/media/view.py` (наследник `core.ui_base.TouchModuleView`). Создавать отдельный `QWebEngineView` с нуля **запрещено**.
- **Профиль и перехватчик:** `WebProfileManager.get_instance().get_profile()` (`modules/media/web_profile.py`) — обеспечивает общий кэш (256 МБ), постоянные cookies, обход Google OAuth (`FIREFOX_UA` на `accounts.google.*`) и `AdBlockInterceptor`.
- **Обязательные методы и инварианты каждого веб-модуля:**
  1. `setFocusPolicy(Qt.NoFocus)` на всех контейнерах, кнопках и `QWebEngineView` (инвариант Stealth Focus).
  2. **Ленивая загрузка:** инициализировать `QWebEngineView` внутри `showEvent()` / `ensure_loaded()`, а не в `__init__()`.
  3. `retranslate_ui()` — обновление всех текстовых элементов через `core.i18n.t()` при событии `bus.language_changed`.
  4. `cleanup()` — остановка таймеров опроса состояния, вызов `MediaService.unregister_embedded_source(module_id)` и отписка от всех сигналов `EventBus`.
  5. Поддержка `HAS_WEBENGINE == False` — рендер fallback-карточки при запуске в окружении без `QtWebEngine`.

### 4.2. Как и куда прописывать новый встроенный веб-модуль (через код)
1. **Иконка:** положить SVG-файл в `resources/icons/apple/<service_id>.svg`.
2. **Локализация:** добавить ключи названия и подсказок в `locales/ru.json` и `locales/en.json` (100% паритет ключей).
3. **Реестр (`core/module_registry.py`):** добавить `ModuleDescriptor` в `MODULE_REGISTRY` с уникальным `module_id` (не пересекающимся с `music`, `media`, `general` и т.д.), `sidebar_index`, `icon_path` и `show_on_home=True`.
4. **Инициализация (`ui/main_window.py`):** добавить создание `WebAppView(spec)` в `MainWindow._init_ui()`, привязку к `MediaService` и вызов `cleanup()` в `MainWindow._cleanup()`.

### 4.3. Как добавлять новые сервисы пользователю (через UI, без кода)
1. Открыть **Центр настроек → Медиа** (`MediaSettingsTab`).
2. Нажать **«Добавить сервис»**, указать название (например, `Kick`), URL (`https://kick.com`), выбрать иконку (SVG/PNG) и отметить **«Зарегистрировать как модуль»**.
3. После нажатия **«Применить / Сохранить»** конфигурация сохраняется в `MediaConfig.services` (`config.json`), а оболочка автоматически создаёт контейнер на базе `WebAppView` и добавляет иконку в `SidebarDock`, `HomeView` и `DuckMainDock`.

---

## 5. Verification Checklist

- [x] `youtube`, `youtube_music` и `twitch` зарегистрированы как отдельные модули в `core/module_registry.py` (без коллизии с `module_id="music"`).
- [x] `SmtcBridge` и `MediaCoordinator` работают в единственном экземпляре через `MediaService`, `MiniMediaBar` и `MusicView` управляют активным плеером без конфликтов, а `HomeView` отображает live-бейдж `"▶"` на активном веб-модуле.
- [x] `WebAppView` инициализирует `QWebEngineView` лениво (при первом открытии модуля) и корректно освобождает ресурсы в `cleanup()`.
- [x] Доменная изоляция в `WebProfileManager` не ломает Google Auth и сохраняет работу JS-моста (`__duckdock_get_media_state` / `__duckdock_media_action`) на Twitch и пользовательских сервисах.
- [x] Модули можно включать/отключать через настройки (`disabled_modules`), и это реактивно отражается в `SidebarDock`, `HomeView` и `DuckMainDock`.
- [x] В `MediaSettingsTab` реализовано добавление пользовательских веб-сервисов с выбором иконки и флагом регистрации как отдельного модуля (`web:<id>`).
- [x] В `MainWindow._sync_dynamic_app_tabs()` устранён хардкод `tab_index >= 5` / `default=4`, старые `tracked_apps` с `tab_index in (5, 6)` мигрируются безопасно, а `SidebarDock` не переполняется по высоте `600 px`.
- [x] Все виджеты и кнопки используют `Qt.NoFocus`, а переводы RU/EN вынесены в `locales/*.json` с `retranslate_ui()`.
- [x] `pytest tests/`, `tests/core/test_i18n_linter.py` и `ruff check .` проходят на 100% без ошибок.
- [x] Обновлены `.md/backend.md`, `.md/changelog.md`, память Serena и Memory Bank.
