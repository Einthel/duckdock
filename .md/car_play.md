# DuckDock CarPlay Shell — Спецификация макета и UX-архитектуры

> **Статус:** Approved (решения зафиксированы по итогам Design Interview)  
> **Целевой экран:** `1024×600 px` (7" Secondary Touchscreen, Landscape 17:10)  
> **Базовый стандарт:** Apple CarPlay Human Interface Guidelines (Widescreen Layout)  
> **Темы оформления:** Dual-Theme (`Dark Obsidian v2` + `CarPlay / iOS Style`)  

---

## 1. Принятые архитектурные решения (Design Decisions)

1. **Режим миграции (`Classic` ↔ `CarPlay`):**
   * В `SettingsCenter` добавляется переключатель режима оболочки (`Classic Sidebar` / `CarPlay Shell`) с перспективой полного перехода на `CarPlay Shell`.
   * **Нижний док исключён:** навигационный док и статус-бар размещаются **исключительно слева (`80×600 px`)** по стандарту Apple CarPlay для widescreen `1024×600`.
2. **Жизненный цикл приложений (MRU-модель):**
   * Модули DuckDock (`media`, `telemetry`, `deck`, `audio`, `showcase`) остаются в памяти (keep-alive), чтобы не прерывать воспроизведение и сбор графиков.
   * Левый док отображает **MRU-стек** (3–4 последних/активных приложения) для мгновенного переключения в 1 тап.
3. **CarPlay Dashboard (Экран №0 — Split View):**
   * Слева от рабочего стола (свайп вправо/влево) располагается экран **Dashboard** — разделённый экран с живыми виджетами без необходимости запускать модули по отдельности.
4. **Внешние Windows-приложения (`tracked_apps`) как родные:**
   * Сторонние приложения (Spotify, Discord, Telegram, OBS и др.) выводятся на рабочий стол в виде полноценных сквиркл-иконок.
   * Тап по иконке запускает `.exe` (или поднимает уже запущенное окно) и встраивает его в рабочую область `944×600 px` через `ProcessWatcher` + `WindowManager`, добавляя иконку в MRU-док.
5. **Интерактивная шторка статус-бара:**
   * Верхняя зона дока (часы + системные индикаторы) кликабельна: тап открывает компактный оверлей/шторку с быстрыми действиями: **Диммер экрана**, **Блокировка касаний (Input Lock)** и **Настройки (`SettingsCenter`)**.
6. **Две темы оформления (`core/theme.py`):**
   * **Dark Obsidian v2:** строгий тёмный фон (`#0b0d13`), тёмные карточки с неоновыми/цветными акцентами.
   * **CarPlay / iOS Style:** яркие градиентные сквирклы, полупрозрачный матовый док, абстрактные/динамические обои рабочего стола.
7. **Настройки:**
   * Полноценный `SettingsCenterWindow` остаётся на основном 27" мониторе; отдельные списки настроек на 7" экране на данном этапе не создаются.

---

## 2. Геометрия экрана (`1024×600 px`)

```text
┌──────────┬──────────────────────────────────────────────────────────────┐
│  09:41   │  <── Свайп вправо: Экран 0 (Dashboard Split View)            │
│  🔊 🔋   │      Сетка 4×2: Экран 1..N (Home Screen) ──>                 │
│ ──────── │                                                              │
│          │     [ App 1 ]     [ App 2 ]     [ App 3 ]     [ App 4 ]      │
│  [ R1 ]  │      YouTube       Deck         Audio        Sensors        │
│  [ R2 ]  │                                                              │
│  [ R3 ]  │     [ App 5 ]     [ App 6 ]     [ App 7 ]     [ App 8 ]      │
│          │    Showcase      Spotify       Discord      Telegram         │
│ ──────── │                                                              │
│  [ ⊞ ]   │                          •  ○  ○                             │
└──────────┴──────────────────────────────────────────────────────────────┘
  80×600 px                        944×600 px
 CarPlay Dock              Workspace (Dashboard / Home / Active App)
```

### 2.1. Левый CarPlay Dock (`80×600 px`)
* **Зона 1 — Интерактивный Status Bar (верх, ~76 px):**
  * Время `HH:MM` (`15 px`, SemiBold) + компактные индикаторы (громкость/mute, критический заряд периферии, статус блокировки).
  * **Тап по зоне:** открывает компактный **Control Center Popover** рядом с доком (Диммер, Lock Input, Настройки).
* **Зона 2 — MRU / Active Apps Stack (середина):**
  * **3 слота** (до 4 при уменьшении отступов) последних использованных модулей или встроенных внешних приложений.
  * Размер иконки: **`56×56 px`** (тач-зона `64×64 px`), скругление Squircle `13 px`.
  * Активное в данный момент приложение подсвечивается рамкой/индикатором.
* **Зона 3 — Кнопка Home / Dashboard (низ, ~76 px):**
  * Кнопка **`56×56 px`** (тач-зона `64×64 px`).
  * Если открыто приложение → возвращает на **Рабочий стол** (или последний экран Home/Dashboard).
  * Если уже на Рабочем столе → переключает **Home Grid ↔ Dashboard** (иконка меняется между `⊞` сеткой и `◫` дашбордом).

---

## 3. Экран №0: CarPlay Dashboard (`944×600 px`, Split View)

```text
┌──────────────────────────────────┬──────────────────────────────┐
│                                  │  ┌────────────────────────┐  │
│         NOW PLAYING              │  │  DuckDeck Quick (2×2)  │  │
│   [ Обложка / Mini Media ]       │  │  [ M1 ]      [ M2 ]    │  │
│     Трек / Видео + Канал         │  │  [ M3 ]      [ M4 ]    │  │
│     ───────●──────────           │  └────────────────────────┘  │
│       ⏮     ⏯     ⏭              │  ┌────────────────────────┐  │
│    🔊 Вывод: Наушники ▾         │  │  System & Peripherals  │  │
│                                  │  │  CPU 58°C  • GPU 62°C  │  │
│                                  │  │  🖱 84%    🎧 92%       │  │
└──────────────────────────────────┴──────────────────────────────┘
         ~520×560 px                         ~380×560 px
```

* **Левая панель (~55% ширины, `520 px`):** карточка **Now Playing** (данные из SMTC / `YouTubeView`, обложка, прогресс, `⏮ ⏯ ⏭`, быстрый переключатель аудиовыхода). Тап по карточке/обложке открывает `YouTubeView` на весь экран.
* **Правая верхняя карточка (~45% ширины, `380 px`):** **Quick Deck** — сетка 2×2 главных макросов из активного профиля DuckDeck. Тап по заголовку открывает `DeckView`.
* **Правая нижняя карточка:** **Telemetry & Peripherals** — ключевые температуры (CPU/GPU) и заряд беспроводных устройств. Тап открывает `SensorsView`.

---

## 4. Экран №1+: Рабочий стол (Home Screen Grid — `944×600 px`)

* **Сетка:** **`4 столбца × 2 строки`** (до **8 приложений** на страницу) + горизонтальный свайп + Page Dots снизу.
* **Размеры (Safe Area):**
  * Боковые отступы: `48 px`; верхний: `52 px`; нижний (под Page Dots): `40 px`.
  * Иконка (Squircle): **`96×96 px`**, `border-radius: 22 px` (`~22.9%`).
  * Подпись: `13–14 px` SemiBold, отступ `10 px` (в теме *CarPlay/iOS* — полупрозрачная подложка-пилюля для читаемости поверх обоев).
  * **Live Badges (опционально):** компактная пилюля в углу сквиркла (например, `62°C` на Сенсорах, `%` громкости на Микшере, индикатор воспроизведения на YouTube).

---

## 5. Архитектура тем (`Dual-Theme`)

* **`Dark Obsidian v2` (по умолчанию для Classic, доступна в CarPlay):**
  * Строгие тёмные поверхности (`#0b0d13`, `#0f141f`, `#141924`), тёмные сквирклы с неоновой/цветной пиктограммой и тонкой рамкой `BORDER_SURFACE_2`.
* **`CarPlay / iOS Style`:**
  * Яркие градиентные сквирклы для каждого модуля (YouTube — красный градиент, Audio — зелёный/бирюзовый, Deck — индиго/фиолетовый, Sensors — оранжевый/янтарный, Showcase — синий).
  * Полупрозрачный док (`rgba(15, 20, 31, 0.78)`), абстрактный градиентный фон рабочего стола.

---

## 6. План реализации (Actionable Roadmap)

### Матрица ответственности (RACI / Агенты)

| Этап | Основной исполнитель | Вспомогательный / Дизайн | Аудит и приёмка |
| :--- | :--- | :--- | :--- |
| **Этап 1.** Конфиг, Тема, Реестр, Шина, i18n | `@fullstack-builder` | — | `@code-review` |
| **Этап 2.** `CarPlayDock` + `ControlPopover` + `MainWindow` | `@fullstack-builder` | `@frontend-ui-designer` | `@code-review` |
| **Этап 3.** `HomeView` (4×2) + Запуск `tracked_apps` | `@fullstack-builder` | `@ui-creator` | `@code-review` |
| **Этап 4.** `DashboardView` (Split View) + Виджеты | `@fullstack-builder` | `@frontend-ui-designer` | `@code-review` |
| **Этап 5.** Тестирование, Pre-Flight аудит и релиз | `@bug-hunter` / `@git-release-master` | — | `@code-review` |

---

### Этап 1. Фундамент: Конфигурация, Dual-Theme, Реестр и Шина (`core/`, `modules/settings/`, `locales/`)

* **1.1. Расширение схемы конфигурации и настроек (`@fullstack-builder`):**
  * Файлы: `core/config_schema.py`, `modules/settings/center/general_tab.py`.
  * Добавить в `AppConfig`: `ui_shell_mode: Literal["classic", "carplay"] = "classic"`, `ui_theme: Literal["obsidian", "carplay"] = "obsidian"`.
  * Расширить `TrackedAppConfig` опциональными полями с обратной совместимостью: `exe_path: Optional[str] = None`, `icon_path: Optional[str] = None`, `show_on_home: bool = True`.
  * В `GeneralSettingsTab` добавить выбор режима оболочки и темы с перечитыванием актуального `config.json` перед сохранением (Anti Lost-Update) и эмитом `bus.app_config_updated`, `bus.shell_mode_changed`, `bus.theme_changed`.
* **1.2. Поддержка Dual-Theme в `core/theme.py` (`@fullstack-builder`, консультация `@frontend-ui-designer`):**
  * Сохранить все существующие модульные константы (`SURFACE_0_CANVAS`, `TOUCH_MIN_SIZE` и др.) для 100% обратной совместимости.
  * Добавить токены сквирклов (`RADIUS_SQUIRCLE = 22`, `RADIUS_SQUIRCLE_SM = 13`), dataclass `ThemePalette`, палитры `THEME_OBSIDIAN` / `THEME_CARPLAY`, функцию `get_theme(theme_name)` и QSS-генераторы для дока, поповера и карточек дашборда.
* **1.3. Расширение `ModuleDescriptor` и сигналов `EventBus` (`@fullstack-builder`):**
  * Файлы: `core/module_registry.py`, `core/event_bus.py`.
  * В `ModuleDescriptor` добавить поля с дефолтами: `icon_bg_gradient: Tuple[str, str]`, `accent_color: str`, `show_on_home: bool = True` (`False` для `general` и `peripherals`).
  * В `EventBus` добавить сигналы: `shell_mode_changed = Signal(str)`, `theme_changed = Signal(str)`, `open_app_requested = Signal(str)`, `home_requested = Signal()`, `dashboard_toggle_requested = Signal()`.
* **1.4. Ключи локализации RU/EN (`@fullstack-builder`):**
  * Файлы: `locales/ru.json`, `locales/en.json`.
  * Добавить ключи в `settings.general` (режим оболочки, выбор темы, поля `exe_path`/`show_on_home` в таблице `tracked_apps`) с 100% паритетом.

#### Запуск шагов 1.1–1.4:
```text
@fullstack-builder реализуй Этап 1 (подшаги 1.1–1.4) из .md/car_play.md:
1. Расширь AppConfig и TrackedAppConfig в core/config_schema.py и обнови GeneralSettingsTab (с поддержкой Anti Lost-Update).
2. Добавь ThemePalette (obsidian/carplay) и RADIUS_SQUIRCLE в core/theme.py без поломки существующих констант.
3. Расширь ModuleDescriptor в core/module_registry.py и добавь сигналы оболочки в core/event_bus.py.
4. Добавь RU/EN ключи в locales/ru.json и locales/en.json.
Критерий: pytest tests/core/ и ruff check . проходят на 100%.
```

---

### Этап 2. CarPlay Dock, Control Popover и интеграция в `MainWindow` (`ui/`)

* **2.1. Виджет левого дока `CarPlayDock` (`80×600 px`) (`@fullstack-builder`, дизайн `@frontend-ui-designer`):**
  * Файл: `ui/carplay_dock.py` (`QFrame`, `setFixedWidth(80)`, `Qt.NoFocus`, `Qt.WA_AcceptTouchEvents`).
  * Зона 1 (верх, ~76 px): интерактивный Status Bar — часы `HH:MM` + компактные индикаторы (mute по `bus.master_volume_changed`, низкий заряд по `bus.peripherals_updated`, lock input по `bus.input_lock_toggled`); тап открывает `ControlPopover`.
  * Зона 2 (середина): MRU-стек на 3–4 слота (`56×56 px`, тач-зона `64×64 px`, `RADIUS_SQUIRCLE_SM = 13 px`, `Qt.NoFocus`) с подсветкой активного приложения `[active="true"]`.
  * Зона 3 (низ, ~76 px): кнопка Home / Dashboard (`56×56 px`, тач-зона `64×64 px`, `Qt.NoFocus`): возврат на Рабочий стол или переключение `Home Grid ↔ Dashboard` (`⊞` ↔ `◫`).
  * Реализовать `retranslate_ui()`, `apply_theme(theme_name)`, `cleanup()`.
* **2.2. Шторка быстрых действий `ControlPopover` (`@fullstack-builder`, дизайн `@frontend-ui-designer`):**
  * Файлы: `ui/control_popover.py`, `locales/ru.json`, `locales/en.json`.
  * Компактный оверлей (`QFrame`, `Qt.NoFocus`) внутри `MainWindow` рядом с верхней зоной дока (`x=88, y=12`, поверх `workspace`, под `dimmer`).
  * 3 крупные тач-кнопки (`min-height >= 48 px`, `Qt.NoFocus`): Диммер экрана (`bus.dimmer_toggle_requested`), Блокировка касаний (`bus.input_lock_toggled`), Настройки (`bus.open_settings_requested.emit("general", {})`).
  * Автозакрытие при тапе вне поповера или после выбора действия, `retranslate_ui()`, `cleanup()`.
* **2.3. Переключение режимов `Classic` ↔ `CarPlay` в `MainWindow` (`@fullstack-builder`):**
  * Файл: `ui/main_window.py`.
  * Переключатель в левой зоне (`80×600`) между `SidebarDock` и `CarPlayDock` без перезапуска приложения.
  * Подписка на `bus.shell_mode_changed`, `bus.theme_changed`, `bus.open_app_requested`, `bus.home_requested`, `bus.dashboard_toggle_requested`.
  * Вызов `cleanup()` для `carplay_dock` и `control_popover` в `MainWindow._cleanup()`.

#### Запуск шагов 2.1–2.3:
```text
@fullstack-builder реализуй Этап 2 (подшаги 2.1–2.3) из .md/car_play.md:
1. Создай ui/carplay_dock.py (80x600, Qt.NoFocus, Status Bar + MRU-стек 3-4 слота + кнопка Home/Dashboard, retranslate_ui, cleanup).
2. Создай ui/control_popover.py (внутри MainWindow, Qt.NoFocus, Диммер / Input Lock / Настройки, RU/EN ключи в locales/*.json).
3. Интегрируй CarPlayDock и ControlPopover в ui/main_window.py с горячим переключением Classic <-> CarPlay.
Критерий: pytest tests/ и ruff check . проходят; WS_EX_NOACTIVATE и Qt.NoFocus не нарушены.
```

---

### Этап 3. Рабочий стол `HomeView` (`4×2`) и нативный запуск `tracked_apps` (`ui/`)

* **3.1. Виджет сквиркл-плитки и сетка `4×2` со свайп-пейджером (`@ui-creator` + `@fullstack-builder`):**
  * Файлы: `ui/home_view.py`, `locales/ru.json`, `locales/en.json`.
  * `HomeView(TouchModuleView)` (`Qt.NoFocus`, `retranslate_ui()`, `cleanup()`).
  * Плитка `AppSquircleTile`: сквиркл `96×96 px`, `border-radius: 22 px` (`RADIUS_SQUIRCLE`), поддержка Dual-Theme (`obsidian` / `carplay`), подпись `13–14 px` SemiBold (с пилюлей-подложкой в `carplay`), опциональные Live Badges по сигналам `bus`, тактильный `:pressed` без `:hover`.
  * Сетка `4×2` (Safe Area: боковые отступы `48 px`, верх `52 px`, низ `40 px` под Page Dots) с горизонтальным свайпом страниц.
* **3.2. Интеграция `tracked_apps` (`@fullstack-builder`):**
  * Файлы: `ui/home_view.py`, `ui/main_window.py`, `core/window_manager.py`.
  * Формирование плиток из `MODULE_REGISTRY` (`show_on_home=True`) + `config.tracked_apps` (`show_on_home=True`).
  * По тапу на `app:<process_name>`: если окно найдено — `_tile_and_show_app(process_name)` и переключение `workspace`; если процесс не запущен и задан `exe_path` — неблокирующий запуск `subprocess.Popen([exe_path])` с последующим подхватом через `ProcessWatcher`.
  * Гарантированное скрытие активного внешнего окна (`_hide_app`) при возврате на `HomeView` или `DashboardView`.

#### Запуск шагов 3.1–3.2:
```text
@fullstack-builder и @ui-creator реализуйте Этап 3 (подшаги 3.1–3.2) из .md/car_play.md:
1. Создайте ui/home_view.py (TouchModuleView, сетка 4x2, сквирклы 96x96 px с border-radius 22px, Live Badges, горизонтальный свайп + Page Dots, Dual-Theme).
2. Интегрируйте запуск tracked_apps (включая exe_path через Popen при отсутствии процесса) и скрытие внешних окон при возврате на Home/Dashboard в ui/main_window.py.
3. Добавьте локализацию (RU/EN) и обновите MainWindow._cleanup().
Критерий: pytest tests/ и ruff check . проходят; внешние окна корректно тайлятся и скрываются.
```

---

### Этап 4. CarPlay Dashboard Split View (`ui/dashboard_view.py`)

* **4.1. Каркас Split View (`944×600 px`) (`@frontend-ui-designer` + `@fullstack-builder`):**
  * Файлы: `ui/dashboard_view.py`, `locales/ru.json`, `locales/en.json`.
  * `DashboardView(TouchModuleView)`: левая колонка ~55% (`~520 px`) для **Now Playing**, правая колонка ~45% (`~380 px`) разделена на **Quick Deck (2×2)** и **Telemetry & Peripherals**. Поддержка свайпа влево/вправо в `HomeView`.
* **4.2. Виджет Now Playing (`@fullstack-builder`):**
  * Подписка на `bus.media_state_changed`, `bus.playback_device_changed`, `bus.master_volume_changed`.
  * Обложка/заглушка, название/канал, прогресс, кнопки `⏮ ⏯ ⏭` (`>= 44×44 px`, `bus.media_action_requested`), переключатель аудиовыхода (`bus.audio_command_requested`). Тап по карточке → `bus.open_app_requested.emit("media")`.
* **4.3. Виджет Quick Deck (2×2) (`@fullstack-builder`):**
  * Загрузка топ-4 кнопок активного профиля через `DeckConfigLoader`, обновление по `bus.deck_config_updated` / `bus.deck_page_changed`, исполнение через `DeckActionDispatcher` без STA COM-вызовов из пула потоков. Тап по заголовку → `bus.open_app_requested.emit("deck")`.
* **4.4. Виджет Telemetry & Peripherals (`@fullstack-builder`):**
  * Подписка на `bus.sensors_updated` (CPU/GPU температуры) и `bus.peripherals_updated` (заряд беспроводной периферии). Тап по карточке → `bus.open_app_requested.emit("telemetry")`.

#### Запуск шагов 4.1–4.4:
```text
@fullstack-builder и @frontend-ui-designer реализуйте Этап 4 (подшаги 4.1–4.4) из .md/car_play.md:
1. Создайте ui/dashboard_view.py (TouchModuleView, Split View 55%/45%) с поддержкой Dual-Theme и свайпа в HomeView.
2. Подключите виджеты Now Playing, Quick Deck (2x2) и Telemetry & Peripherals через EventBus и безопасные контракты модулей.
3. Реализуйте retranslate_ui(), cleanup() и добавьте все строки в locales/ru.json и locales/en.json.
Критерий: pytest tests/ и ruff check . проходят; утечек сигналов при cleanup() нет.
```

---

### Этап 5. Тестирование, Pre-Flight аудит и подготовка релиза

* **5.1. Покрытие тестами (`@bug-hunter` / `@fullstack-builder`):**
  * Unit- и UI-тесты в `tests/core/` и `tests/ui/`: миграция `AppConfig` и сохранение в `GeneralSettingsTab` при `_config_path=None`, палитры `core/theme.py`, проверка `Qt.NoFocus` и `TOUCH_MIN_SIZE >= 44` у всех новых виджетов, `cleanup()`, `retranslate_ui()`, переключение `Classic ↔ CarPlay` в `MainWindow`.
  * Прогон `pytest tests/`, `ruff check .`, `pytest tests/core/test_i18n_linter.py`.
* **5.2. Pre-Flight аудит (`@code-review`):**
  * Аудит инвариантов фокуса, 100% паритета словарей RU/EN, соблюдения Dependency Rule и отсутствия регрессий в Classic-режиме.
* **5.3. Синхронизация документации, памяти и релиз (`@git-release-master`):**
  * Обновление `pyproject.toml`, `.md/changelog.md`, `.md/backend.md`, памяти Serena (`architecture`) и Memory Bank (`activeContext.md`, `progress.md`), коммиты по Conventional Commits.

#### Pre-Flight проверка (после каждого этапа и перед релизом):
```text
@code-review проведи аудит реализации CarPlay Shell по .md/car_play.md и GEMINI.md:
1. Проверь инварианты WS_EX_NOACTIVATE, Qt.NoFocus, TOUCH_MIN_SIZE >= 44 и отсутствие :hover-залипаний.
2. Проверь 100% паритет locales/ru.json и locales/en.json (test_i18n_linter.py) и отсутствие хардкода строк.
3. Проверь Dependency Rule (core/ не импортирует ui/ и modules/) и отсутствие регрессий в Classic-режиме.
4. Проверь вызов cleanup() для всех новых компонентов в MainWindow._cleanup().
```
