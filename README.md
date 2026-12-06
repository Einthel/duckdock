# DuckDock / TouchWM

[![Version](https://img.shields.io/badge/version-0.7.9-38bdf8.svg)](.md/changelog.md)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![PySide6](https://img.shields.io/badge/GUI-PySide6%20Qt6-green.svg)](https://wiki.qt.io/Qt_for_Python)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-lightgrey.svg)](https://microsoft.com/windows)
[![Tests](https://img.shields.io/badge/tests-744%20passed-brightgreen.svg)]()
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Легковесный сенсорный оконный менеджер и панель управления (**Touch Dashboard & Macro Deck**) для вспомогательного 7-дюймового IPS-дисплея (1024×600 JRP7813S) под управлением Windows 10/11 x64.

Специально спроектирован для двухмониторных рабочих станций: **27" 2560×1440 Primary (dGPU)** + **7" 1024×600 Secondary Touchscreen (iGPU AMD Radeon Graphics, Ryzen 7 7700)**.

---

## 📸 Галерея интерфейса

<table>
  <tr>
    <td width="50%" align="center">
      <b>🏠 1. Главный экран (DuckMain Home)</b><br/>
      <sub>Сетка 4×2 с векторными SVG-иконками, кастомными обоями и доком 104 px</sub><br/><br/>
      <img src="docs/screenshots/07_duckmain_home_v073.jpg" alt="Главный экран DuckMain" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>🎵 2. Плеер (MusicView — SMTC Now Playing)</b><br/>
      <sub>Обложка трека, транспорт ⏮ ⏯ ⏭, выбор источника и активные SMTC-сессии</sub><br/><br/>
      <img src="docs/screenshots/08_music_player.png" alt="Плеер MusicView" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>🎛 3. DuckDeck — Панель кнопок</b><br/>
      <sub>Адаптивная сетка 2×5, медиа-пульт, часы, телеметрия и заряд периферии</sub><br/><br/>
      <img src="docs/screenshots/09_duckdeck_panel.png" alt="DuckDeck панель кнопок" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>📊 4. Телеметрия и мониторинг (Ring 0)</b><br/>
      <sub>LibreHardwareMonitor, Sparkline-графики, пинг и батареи беспроводной периферии</sub><br/><br/>
      <img src="docs/screenshots/10_telemetry_monitoring.png" alt="Телеметрия и мониторинг" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>🎬 5. Интеграция Web-сервисов (YouTube / YouTube Music / Twitch)</b><br/>
      <sub>Изолированный Web-хаб (`WebAppView`) на iGPU с AdBlock, Media Bridge и пользовательскими сервисами `web:<id>`</sub><br/><br/>
      <img src="docs/screenshots/11_youtube_integration.png" alt="Интеграция YouTube" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>◫ 6. Двойной Сайдбар (Split-дашборд)</b><br/>
      <sub>Адаптивный плеер с градиентом из обложки, перемоткой, лайком Яндекс.Музыки, макросами 2×2 и телеметрией</sub><br/><br/>
      <img src="docs/screenshots/12_dashboard_split_v073.jpg" alt="Двойной Сайдбар (Split-дашборд)" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <b>🧩 7. Встроенное приложение (Borderless Auto-Tiling)</b><br/>
      <sub>Бесшовное встраивание внешнего приложения (Hiddify) на 7" экран со Stealth Focus</sub><br/><br/>
      <img src="docs/screenshots/13_embedded_app.jpg" alt="Встроенное приложение" width="100%"/>
    </td>
    <td width="50%" align="center">
      <b>⚙ 8. Страница настроек (SettingsCenterWindow)</b><br/>
      <sub>7 вкладок: выбор оболочки, обои, видимость модулей и таблица Auto-Tiling</sub><br/><br/>
      <img src="docs/screenshots/14_settings_center.jpg" alt="Страница настроек DuckDock" width="100%"/>
    </td>
  </tr>
</table>

<details>
<summary>Дополнительные экраны (Аудиомикшер, Диагностика подсистем, WYSIWYG-редактор DuckDeck)</summary>

<table>
  <tr>
    <td width="33%" align="center">
      <b>🔊 Windows Core Audio Mixer</b><br/>
      <sub>Посессионные слайдеры и переключение вывода</sub><br/><br/>
      <img src="docs/screenshots/04_audio_mixer.png" alt="Аудиомикшер Windows Core Audio" width="100%"/>
    </td>
    <td width="33%" align="center">
      <b>🛡 Диагностика и Локализация (RU/EN)</b><br/>
      <sub>Контроль инвариантов, диммер и Hot Reload языка</sub><br/><br/>
      <img src="docs/screenshots/05_settings_diagnostics.png" alt="Настройки и диагностика DuckDock" width="100%"/>
    </td>
    <td width="33%" align="center">
      <b>🎨 WYSIWYG-редактор DuckDeck</b><br/>
      <sub>8 подформ инспектора, кастомные вкладки и Pure DND</sub><br/><br/>
      <img src="docs/screenshots/06_deck_editor.jpg" alt="WYSIWYG-редактор DuckDeck" width="100%"/>
    </td>
  </tr>
</table>

</details>

---

## 🎯 Ключевые возможности

### 1. 🛡 Stealth Touch & Anti-Cursor Warp (Win32 Foundation)
* **Stealth-фокус без перехвата**: Корневое окно использует стиль `WS_EX_NOACTIVATE` и `Qt.WA_ShowWithoutActivating`. Все виджеты имеют `Qt.NoFocus`. Касание второго экрана не сворачивает полноэкранные игры и не отбирает фокус у IDE на основном мониторе.
* **Anti-Cursor Warp**: Системный курсор мыши мгновенно возвращается на основной монитор после касания сенсорного экрана (`core.focus_guardian`).
* **Mouse Barrier**: Предотвращает случайный вылет физической мыши за границы основного 27" монитора (`core.mouse_barrier` `ClipCursor`).
* **Touch Gesture Engine**: Двухпальцевый вертикальный свайп для быстрого циклического переключения экранов (`core.touch_filter`).
* **Per-Monitor DPI Awareness V2**: Честная попиксельная координатная сетка 1024×600 без искажений масштабирования Windows.

### 2. 📱 DuckMain Shell & Dual-Theme (v0.7.0–0.7.5)
* **Два режима оболочки (`Classic` ↔ `DuckMain`) и Dual-Theme**: Горячее переключение между классическим сайдбаром (`80 px` с адаптивной высотой кнопок и прокруткой) и сенсорной оболочкой `DuckMain` (`Dark Obsidian v2` / `DuckMain Style`).
* **Умный левый док (`DuckMainDock`, `104×600 px`)**: Интерактивный Status Bar (часы `HH:MM`, индикаторы mute / низкий заряд / input lock), шторка быстрых действий `ControlPopover` (Диммер, Input Lock, Настройки), 4 стабильных MRU-слота с закреплением и кнопка Home / Dashboard.
* **Рабочий стол 4×2 (`HomeView`)**: Сквирклы `AppSquircleTile` (`96×96 px`) с векторными SVG-иконками в стиле Apple (`resources/icons/apple/*.svg`), настраиваемой видимостью и отключением модулей (`hidden_home_modules`, `disabled_modules`), запуском внешних приложений (`tracked_apps` с авто-тайлингом), пользовательских веб-модулей `web:<id>` и поддержкой пользовательских обоев (`<config_dir>/wallpapers/`).
* **Split-дашборд (`DashboardView`, 55% / 45%)**: Адаптивная карточка плеера `NowPlayingCard` (переход в «Музыку», переключение аудиовыхода и громкость активной сессии), `QuickDeckCard` (сетка 2×2 макросов) и `TelemetryPeripheralsCard` (CPU/GPU + заряд периферии).

### 3. 🎵 Музыка (`MusicView`), Яндекс.Музыка & 🎬 Раздельный Web-хаб (`WebAppView`)
* **Адаптивная карточка плеера `NowPlayingCard` (`core.color_utils`)**: Автоматический расчёт доминантного тёмного градиента и акцентной кнопки из обложки трека (`QPixmap` → HSV) с плавной анимацией (`280 ms`), интерактивным прогресс-баром (`seek` через SMTC), кнопками `dislike / prev / play-pause / next / like` и встроенным слайдером громкости активной аудиосессии (Per-App WASAPI с fallback на Master).
* **Интеграция с Яндекс.Музыкой (`modules.media.yandex_service`) и DPAPI (`core.secret_store`)**: Фоновая синхронизация лайков и дизлайков через `yandex-music` API (`QThreadPool`, LRU-кэш, debounce `300 ms`, авто-скип при дизлайке) и безопасное хранение OAuth-токена в Windows DPAPI (`%APPDATA%\DuckDock\secrets.dpapi`).
* **Выделенный экран `MusicView` и единый `MediaService`**: Изолированное представление системного плеера (`160×160`), обложки до `512 px`, чтение таймлайна (`position_ms`, `duration_ms`), `shuffle`/`repeat`, выбор активных сессий WinRT SMTC и арбитраж нескольких встроенных веб-источников через `MediaCoordinator`.
* **Раздельные веб-модули (`YouTube`, `YouTube Music`, `Twitch`) и конструктор `web:<id>`**: Параметризованный `WebAppView` с ленивой инициализацией `QWebEngineView` на iGPU (`QTWEBENGINE_CHROMIUM_FLAGS`), доменной изоляцией стилей, `AdBlockInterceptor`, постоянным профилем в `%LOCALAPPDATA%/DuckDock/web_profile` (включая проверку OAuth-cookies для Google / VK Видео) и динамическим созданием пользовательских веб-модулей через `MediaServiceDialog`.
* **Mini Media Bar**: Компактный плеер в классическом сайдбаре с бегущей строкой `MarqueeLabel` и быстрым управлением.

### 4. 🎛 DuckDeck — Сенсорная макро-панель и WYSIWYG-редактор
* **Адаптивная сетка 2×5 (`920×600 px` в DuckMain / `944×600 px` в Classic)**: 10 сенсорных тайлов с тактильным откликом (+2 px вдавливание), полиморфным рендерингом PNG/SVG иконок, защитой от дребезга и Live Dynamic Tiles.
* **8 ортогональных примитивов действий**: `hotkey`, `launch`, `audio` (громкость/mute окна, мастера, микрофона и переключение вывода), `media`, `text`, `system` (диммер, скриншот, блокировка, сон дисплея, закрытие окна), `deck_nav` и `macro`.
* **WYSIWYG-конфигуратор (`DeckEditorWindow`, 1080×740)**: 8 чистых подформ инспектора `KeyPropertyInspector`, пользовательская библиотека вкладок и кнопок (`⭐`), библиотека иконок с двуязычным поиском, `Pure DND Invariant`, `Undo/Redo` (`QUndoStack`) и атомарное сохранение.
* **Интерактивная панель (`DeckInteractivePanel`) и кинематика**: Медиа-пульт, часы, `DotPagingWidget`, мини-датчики, `NotificationTicker`, `DeckSoundEngine` (Zero-Latency `QSoundEffect`) и 1-пальцевый свайп страниц.

### 5. 🔊 Touch Audio Mixer — Сенсорный аудиомикшер
* **Посессионное управление**: Контроль громкости и Mute отдельных приложений через Windows Core Audio (PyCaw / WASAPI).
* **Быстрое переключение вывода**: Циклическое переключение целевых устройств воспроизведения через COM `IPolicyConfigClient`.

### 6. 📊 Monitoring — Hardware Telemetry NOC (Ring 0)
* **Драйвер Ring 0**: Прямой опрос `LibreHardwareMonitorLib.dll` (`pythonnet`) с автоматическим fallback на `psutil` и Shared Memory AIDA64 (`mmap`).
* **Графики Sparkline и пинг**: Bezier-кривые в `QPainter`, температуры/частоты CPU/GPU/RAM/Storage и неблокирующий TCP/ICMP пинг.

### 7. 🔋 Монитор беспроводной периферии (`modules.peripherals`)
* **Мультипровайдерный опрос**: Windows PnP (`DEVPKEY_Device_BatteryLevel`), XInput (геймпады), WinRT BLE GATT (`0x180F` / `0x2A19`) и вендорный HID (2.4 ГГц мыши).
* **Интеграция**: Дедупликация устройств, пользовательские алиасы, оповещения о низком заряде и отображение в `ShowcaseView`, `SensorsView`, `DuckDeck` и `DuckMainDock`.

### 8. ⚙ Единый центр настроек, Диммер и Локализация (RU / EN)
* **Единый центр настроек (`SettingsCenterWindow`, 1160×760)**: 7 вкладок (`YouTube`, `Monitoring`, `DuckDeck`, `Аудио`, `Основные`, `Периферия`, `DuckMain`) на основном 27" экране с атомарным сохранением без гонок lost-update.
* **Модернизированная вкладка «Основные» (`GeneralSettingsTab`)**: Двухколоночная приборная панель с интерактивной топологией мониторов (`_DisplayTopologyPreview`), быстрыми пресетами Stealth Focus (`mouse_barrier_enabled`), процентными слайдерами диммера с кнопкой теста (`2с`) и блоком диагностики (`DPI V2`, `iGPU / CASO`, версия, сброс настроек).
* **Software Dimmer Overlay**: Сквозной слой плавного затемнения (0.0 .. 0.95, `QVariantAnimation`).
* **Localization-First (`core.i18n`)**: Словари `locales/ru.json` и `locales/en.json` со 100% паритетом ключей, плюрализацией `tp()`, мгновенным Hot Reload (`bus.language_changed`) и AST-линтером чистоты UI.

---

## 🏛 Архитектура проекта (Feature-First)

Проект строго следует 5 законам модульности (**Modularity Laws**):
1. **The Dependency Rule**: Зависимости направлены сверху вниз: `ui (Shell) -> modules (Features) -> core (Foundation)`. Слой `core/` изолирован и не импортирует `modules` или `ui`.
2. **Sibling Isolation**: Модули независимы друг от друга; взаимодействие осуществляется исключительно через шину `core.event_bus.bus` и DTO.
3. **Decoupled Audio & Deck**: COM-драйверы и модели конечных точек изолированы в подсистеме аудио.
4. **Stealth Focus Invariant**: Все экранные модули наследуются от `core.ui_base.TouchModuleView` с `Qt.NoFocus`.
5. **Clean Core & ModuleHost**: Все legacy-шимы из `core/` удалены; жизненный цикл модулей, ленивое монтирование и Dev Hot-Reload управляются через `core.module_host.ModuleHost`.

```text
duckdock/
├── main.py                     # Точка входа: DPI Awareness V2, Chromium Flags, запуск
├── config.json                 # Пользовательские настройки (дисплей, тайминги, DuckMain)
├── pyproject.toml              # Метаданные проекта (v0.7.9), зависимости, pytest и ruff
├── DuckDock.spec               # Конфигурация PyInstaller (--onedir, QtSvg, WinRT, locales)
├── requirements.txt            # Зафиксированные версии библиотек
│
├── core/                       # Архитектурный фундамент (Foundation Layer)
│   ├── color_utils.py          # Извлечение адаптивной палитры из обложек (HSV)
│   ├── dpi.py                  # Per-Monitor DPI Awareness V2
│   ├── config_schema.py        # Pydantic V2 схемы (AppConfig, DuckMainConfig, миграции, пути)
│   ├── module_registry.py      # Единый реестр модулей, HOME_MODULES, resolve_resource_path()
│   ├── secret_store.py         # Защищённое хранилище токенов (Windows DPAPI)
│   ├── theme.py                # Dual-Theme (Dark Obsidian v2 / DuckMain), токены и QSS
│   ├── event_bus.py            # Централизованная шина сигналов (10 доменов + трекер подписок)
│   ├── module_host.py          # Контейнер жизненного цикла модулей и Dev Hot-Reload
│   ├── window_manager.py       # Поиск HWND, удаление рамок, тайлинг окон
│   ├── focus_guardian.py       # WS_EX_NOACTIVATE и хуки возврата фокуса/курсора
│   ├── mouse_barrier.py        # Блокировка вылета курсора мыши (ClipCursor)
│   ├── touch_filter.py         # Детекция касаний и 2-пальцевого свайпа
│   ├── settings_base.py        # Базовый контракт вкладок BaseSettingsTab
│   ├── ui_base.py              # TouchModuleView (Qt.NoFocus, retranslate_ui, cleanup)
│   ├── i18n/                   # Движок локализации (I18nManager, plural, t, tp)
│   └── widgets/                # SparklineWidget, TouchSlider, MarqueeLabel
│
├── modules/                    # Автономные функциональные подсистемы (Feature-First)
│   ├── bootstrap.py            # Регистрация встроенных модулей в ModuleHost
│   ├── audio/                  # Сенсорный микшер, PyCaw, COM IPolicyConfigClient
│   ├── telemetry/              # Аппаратный мониторинг Ring 0 и NOC-дашборд
│   ├── media/                  # Раздельные Web-модули (WebAppView), MediaService, SMTC, YandexMusicService
│   ├── deck/                   # Макро-панель DuckDeck и WYSIWYG-редактор (editor/)
│   ├── peripherals/            # Монитор заряда беспроводной периферии (PnP/XInput/GATT/HID)
│   └── settings/               # Единый центр настроек (SettingsCenterWindow, 7 вкладок)
│
├── ui/                         # Каркас оболочки (Presentation Shell)
│   ├── main_window.py          # Главное окно 1024×600 (Frameless, WS_EX_NOACTIVATE)
│   ├── sidebar.py              # Классический сайдбар 80×600
│   ├── duckmain_dock.py        # Сенсорный док DuckMainDock 104×600 (Status + MRU + Home)
│   ├── control_popover.py      # Шторка быстрых действий (Диммер, Input Lock, Настройки)
│   ├── home_view.py            # Рабочий стол 4×2 (SVG-сквирклы, обои, Page Dots)
│   ├── dashboard_view.py       # Split View дашборд 55% / 45% (карточки в ui/dashboard/)
│   ├── music_view.py           # Re-export shim (реализация в modules/media/music_view.py)
│   ├── dimmer_overlay.py       # Сквозной слой плавного затемнения
│   ├── dev_module_runner.py    # Изолированный dev-раннер (--module <id>)
│   └── showcase_view.py        # Витрина подсистем, язык и Dev Hot-Reload
│
├── locales/                    # Словари локализации (ru.json, en.json — 100% паритет)
├── resources/icons/apple/      # Векторный набор SVG-иконок для DuckMain
│
└── tests/                      # Набор тестов (744 теста: core, modules, ui, unit, integration)
    ├── core/                   # Тесты фундамента и AST-линтер локализации
    ├── modules/                # Тесты функциональных модулей
    ├── ui/                     # Тесты оболочки, виджетов и DuckMain
    ├── unit/                   # Модульные тесты компонентов и редактора
    └── integration/            # Сквозные E2E интеграционные тесты
```

---

## 🚀 Быстрый старт

### Требования
* **ОС**: Windows 10/11 x64 (сборка 19041 или новее).
* **Python**: 3.11 или 3.12 (64-bit).
* **Права Администратора**: Рекомендуются для доступа Ring 0 к датчикам материнской платы через `LibreHardwareMonitorLib.dll`. При запуске без прав администратора монитор автоматически переключается на безопасный fallback (`psutil`).

### Установка зависимостей
```powershell
# Клонирование репозитория
git clone https://github.com/Einthel/duckdock.git
cd duckdock

# Создание и активация виртуального окружения
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Установка зависимостей
pip install -r requirements.txt
```

### Запуск приложения

```bat
# Режим разработки
dev.bat

# Стандартный запуск
run.bat
```

```powershell
# Изолированный dev-запуск одного модуля (быстрая отладка и Hot-Reload)
python main.py --module <module_id>

# Запуск визуального редактора DuckDeck
python main.py --editor
```

### Сборка автономного исполняемого файла (PyInstaller)

Сборка компилирует оптимизированную автономную директорию `--onedir` (`dist/DuckDock/`) со временем холодного старта менее 300 мс:

```bat
build.bat
```

---

## 🧪 Тестирование и линтинг

Полный набор автоматических тестов включает **744** модульных, компонентных и интеграционных теста:

```powershell
pytest tests/
```

Запуск проверок по категориям:
```powershell
# Линтер полноты локализации (RU/EN паритет + AST-сканер UI)
pytest tests/core/test_i18n_linter.py

# Статический анализ кода
ruff check .

# Только тесты оболочки UI и DuckMain
pytest tests/ui/

# Только интеграционные тесты
pytest tests/integration/
```

---

## 📄 Лицензия

Проект распространяется под лицензией [MIT](LICENSE).
