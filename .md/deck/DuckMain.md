# План кастомизации DuckMain (Actionable Roadmap)

> **Статус:** Выполнено (v0.7.2, 672/672 PASS, `ruff check .` = 0, `test_i18n_linter.py` = 6/6 PASS)  
> **Целевая область:** `DuckMain` (`HomeView`, `DuckMainDock`, `ModuleDescriptor`, `DuckMainConfig`, `DuckMainSettingsTab`, `MainWindow`, `locales/*.json`)  
> **Инварианты:** `Stealth Focus (Qt.NoFocus)`, `Localization-First (RU/EN 100% parity)`, `Zero Lost-Update`, `Feature-First & EventBus`.

---

## Цели и требования

1. **Иконки в стиле Apple:** векторный набор SVG-иконок для интерфейса `DuckMain` и настроек (`resources/icons/apple/`).
2. **Чистые плитки без числовых бейджей:** убрать значения температуры (`°C`) и процента громкости (`%`) с кнопок рабочего стола.
3. **Плитка «Настройки» + управление списком модулей:** вывести иконку настроек на главный экран (по нажатию открываются основные настройки `general`) и добавить в `DuckMainSettingsTab` список встроенных модулей с чекбоксами показа на главном экране.
4. **Обои рабочего стола Main:** выбор изображения в настройках `DuckMain`, автоматическое копирование выбранного файла в рабочую папку `<config_dir>/wallpapers/` (чтобы не потерялись при переносе или удалении исходника) и отрисовка на фоне `HomeView` с fallback на градиент темы.
5. **Модуль «Музыка» (`music`) — перенос SMTC Now Playing:** новая плитка `music` с собственной иконкой; вместо пустой заглушки перенести существующий экран `Now Playing` (SMTC-плеер, обложка, выбор источника и список сессий) из `modules/media/view.py` в отдельный `MusicView`, оставив `YouTube` чистым веб-хабом.
6. **Переименование кнопок:**
   - Дек-панель → `DuckDeck`
   - YouTube и медиа → `YouTube`
   - Телеметрия / Датчики → `Monitoring` (без градусов на кнопке)

---

## Матрица ответственности (RACI)

| Этап | Исполнитель (`@agent`) | Аудит (`@code-review`) |
| :--- | :--- | :--- |
| Этап 1. SVG-иконки Apple и поддержка `icon_path` | `@frontend-ui-designer` | `@code-review` |
| Этап 2. Локализация, бейджи, `general` и `music` | `@fullstack-builder` | `@code-review` |
| Этап 3. Обои рабочего стола и список модулей в настройках | `@fullstack-builder` | `@code-review` |
| Этап 4. Тестирование и Pre-Flight аудит | `@bug-hunter` | `@code-review` |
| Этап 5. Документация и Release DoD | `@git-release-master` | — |

---

## Этап 1. Набор SVG-иконок в стиле Apple и поддержка `icon_path`

### Подшаги реализации
1. **Хелпер разрешения ресурсов (`core/module_registry.py`):**
   - Добавить функцию `resolve_resource_path(rel_path: Optional[str]) -> Optional[str]` (экспорт в `__all__`) с поддержкой frozen-сборки (`getattr(sys, "frozen", False)` и `sys._MEIPASS`) и dev-режима (от корня проекта `Path(__file__).resolve().parent.parent`).
2. **Векторный набор SVG-иконок (`resources/icons/apple/`):**
   - **Модули (7 шт.):** `youtube.svg`, `monitoring.svg`, `duckdeck.svg`, `audio.svg`, `showcase.svg`, `settings.svg`, `music.svg`.
   - **Системные/UI-элементы (6 шт.):** `home.svg`, `dashboard.svg`, `dimmer.svg`, `lock.svg`, `volume.svg`, `mute.svg`.
   - **Технические требования к SVG:** единый `viewBox="0 0 24 24"`, скруглённые концы (`stroke-linecap="round"`, `stroke-linejoin="round"`). **Запрещено** использовать `stroke="currentColor"` (Qt `QSvgRenderer` / `QIcon` не наследует QSS `color` и рендерит `currentColor` чёрным `#000000` на тёмном фоне `surface_2`): использовать явный светлый цвет (`#FFFFFF` / `#F8FAFC`) или цветную iOS/CarPlay-палитру, либо тонирование `QPixmap` под `pal.text_primary` текущей темы.
3. **Расширение `ModuleDescriptor` (`core/module_registry.py`):**
   - Добавить в `ModuleDescriptor` поле `icon_path: Optional[str] = None` (значение по умолчанию `None` для обратной совместимости).
   - Прописать относительные пути `resources/icons/apple/*.svg` для модулей `media`, `telemetry`, `deck`, `audio`, `showcase`, `general` (`music` будет добавлен в `MODULE_REGISTRY` на Этапе 2; для `peripherals` и `duckmain` сохраняется текстовый fallback `desc.icon` при `icon_path=None`).
4. **Интеграция в `HomeView` (`ui/home_view.py`):**
   - В `HomeView._collect_items()` вместо жёсткого `None` передавать `resolve_resource_path(desc.icon_path)` в `AppSquircleTile` (где `_apply_icon()` уже поддерживает `QIcon` размером `52×52` и fallback на `icon_glyph`).
   - Сохранить `Qt.NoFocus` и размеры плитки `96×96 px` (`>= TOUCH_MIN_SIZE`).
5. **Интеграция в `DuckMainDock` (`ui/duckmain_dock.py`):**
   - **MRU-слоты (`_resolve_app_visual` / `_refresh_mru_slots`):** для встроенных модулей устанавливать `QIcon` (`32×32` для 104px дока, `28×28` для 80px) и `btn.setText("")`. Для внешних приложений (`app:<process>`) и пустых слотов **обязательно** сбрасывать `btn.setIcon(QIcon())`, чтобы при переиспользовании слота не оставалась старая иконка.
   - **Кнопка Home / Dashboard (`_update_home_button`):** заменить `"◫"` / `"⊞"` на `dashboard.svg` / `home.svg` с текстовым fallback при отсутствии файла.
   - **Статус-бар (`_update_indicators`):** при переводе `lbl_indicators` на `volume.svg` / `mute.svg` / `lock.svg` заменить единую строку `QLabel` на контейнер мини-пиксмапов (`QPixmap`), либо явно сохранить `lbl_indicators` для текстовых индикаторов, используя `lock.svg` в `ControlPopover`.
6. **Интеграция в `ControlPopover` (`ui/control_popover.py`):**
   - Привязать `dimmer.svg` → `btn_dimmer`, `lock.svg` → `btn_input_lock`, `settings.svg` → `btn_settings` (`setIconSize(QSize(20, 20))`).
   - В `retranslate_ui()` убрать emoji-префиксы (`🌙  `, `🔒  `, `⚙  `), если SVG-иконка успешно загружена (во избежание дублирования иконок), сохранив `Qt.NoFocus` и `min-height: 48px`.
7. **Сборка и синхронизация тестов (`DuckDock.spec`, `tests/ui/test_duckmain_dock.py`):**
   - В `DuckDock.spec` добавить `('D:/Projects_X/duckdock/resources/icons', 'resources/icons')` в `datas` и `'PySide6.QtSvg'` в `hiddenimports` (чтобы `qsvg.dll` / `Qt6Svg.dll` попали в frozen-сборку).
   - Адаптировать ассерты `tests/ui/test_duckmain_dock.py` (проверка `btn_home.icon().isNull()` / `toolTip()` вместо `btn_home.text() == "◫"` / `"⊞"`), чтобы `pytest tests/` оставался зелёным (`100% PASS`) после завершения Этапа 1.

```text
#### Запуск этапа 1:
@frontend-ui-designer реализуй Этап 1 (подшаги 1.1–1.7) из .md/deck/DuckMain.md:
1. Создай векторные SVG-иконки в стиле Apple в resources/icons/apple/ (youtube, monitoring, duckdeck, audio, showcase, settings, music, home, dashboard, dimmer, lock, volume, mute) без stroke="currentColor" (с явной светлой/цветной графикой для тёмных тем).
2. В core/module_registry.py добавь resolve_resource_path() с поддержкой sys._MEIPASS и поле icon_path: Optional[str] = None в ModuleDescriptor.
3. Подключи SVG-иконки в ui/home_view.py (HomeView._collect_items -> AppSquircleTile), ui/duckmain_dock.py (_refresh_mru_slots со сбросом QIcon() для app:<proc>, _update_home_button) и ui/control_popover.py (убрав дублирующие emoji при наличии SVG), сохранив Qt.NoFocus и тач-размеры >= 44x44 px.
4. Добавь resources/icons и PySide6.QtSvg в DuckDock.spec и обнови ассерты btn_home в tests/ui/test_duckmain_dock.py, чтобы pytest tests/ оставался 100% PASS.
```

---

## Этап 2. Локализация, очистка бейджей, «Настройки» и перенос SMTC-плеера в «Музыка»

### Подшаги реализации
1. **Переименования и ключи локализации (`locales/ru.json`, `locales/en.json`):**
   - `sidebar.tabs.media` → `"YouTube"` (RU & EN).
   - `sidebar.tabs.deck` → `"DuckDeck"` (RU & EN).
   - `sidebar.tabs.sensors` → `"Monitoring"` (RU & EN).
   - Добавить `sidebar.tabs.music` (`"Музыка"` / `"Music"`), ключи для `MusicView` (переиспользуя/адаптируя `media.hub.source_*`, `media.hub.no_track`, `media.smtc.*`, плюс кнопку возврата на главный экран) и управления модулями `settings.center.duckmain.*` со 100% паритетом RU/EN.
2. **Конфигурация видимости модулей (`core/config_schema.py`):**
   - В `DuckMainConfig` добавить `hidden_home_modules: List[str] = Field(default_factory=list)`.
3. **Реестр модулей (`core/module_registry.py`):**
   - Установить `show_on_home=True` для `module_id="general"` (`icon_path="resources/icons/apple/settings.svg"`).
   - Добавить дескриптор `module_id="music"` (`show_on_home=True`, `sidebar_index=None`, `settings_tab_id=None`, `sidebar_title_key="sidebar.tabs.music"`, `icon_path="resources/icons/apple/music.svg"`).
4. **Очистка числовых бейджей и фильтрация плиток (`ui/home_view.py`):**
   - В `HomeView._collect_items()` пропускать встроенные модули из `self._config.duckmain.hidden_home_modules`.
   - В `HomeView._on_sensors_updated()` убрать установку бейджа температуры (`f"{temp_val}°C"`) и очищать кэш бейджа `"telemetry"`.
   - В `HomeView._on_master_volume_changed()` и `retranslate_ui()` убрать установку бейджа процента громкости (`f"{pct}%"`) и остаточный блок переустановки `duckmain.home.badge_mute` для `"audio"`, очищая `_badge_cache["audio"]` (сохранив live-бейджи для `media` и `showcase`).
5. **Перенос SMTC Now Playing из `YouTubeMediaView` в `MusicView` (соблюдение Sibling Isolation):**
   - **`core/event_bus.py`:** добавить сигнал `media_refresh_requested = Signal()`, чтобы `MusicView` мог запросить актуальное состояние трека и список SMTC-сессий при открытии без прямого импорта `modules.media`.
   - **`modules/media/view.py`:** убрать вкладку `Now Playing` (`btn_tab_web`, `btn_tab_now_playing`, `now_playing_page` и переключатель `content_stack`), оставив `YouTubeMediaView` чистым Web-хабом. `YouTubeMediaView` продолжает владеть `MediaCoordinator` и `SmtcBridge`, транслируя обновления в `EventBus` и отвечая на `bus.media_refresh_requested`.
   - **`ui/music_view.py`:** реализовать `MusicView(TouchModuleView)` с перенесённым интерфейсом `Now Playing` (обложка 160×160, бейдж источника, название/артист, крупные кнопки `⏮ ⏯ ⏭`, переключатели `Auto / Web / SMTC` и список активных SMTC-сессий, плюс кнопка возврата `bus.home_requested.emit()`), подписками на `bus.media_state_changed` / `bus.media_sessions_updated` / `bus.language_changed` / `bus.theme_changed`, `Qt.NoFocus`, `retranslate_ui()` и `cleanup()`.
   - **`ui/dashboard_view.py`:** перенаправить `now_playing_card.open_requested` с `"media"` на `"music"`.
   - **`ui/main_window.py`:** добавить `self.page_music = MusicView(...)` в `self.workspace_host` (**не** в `self.workspace`, чтобы не сбить индексы `SIDEBAR_MODULES`). В `_on_open_app_requested`:
     - для `app_id == "general"` вызывать `bus.open_settings_requested.emit("general", {})` и сразу `return` (без переключения `workspace_host` и без добавления в MRU-стек);
     - для `app_id == "music"` скрывать затайленные внешние окна (`_hide_all_tracked_apps()`), переключать `workspace_host` на `self.page_music`, обновлять `duckmain_dock` (`push_mru("music")`, `set_active_app("music")`, `set_workspace_mode("app")`) и эмитить `bus.media_refresh_requested.emit()`.
     - В `MainWindow._cleanup()` обязательно вызывать `self.page_music.cleanup()`.
6. **Синхронизация существующих тестов:**
   - Обновить затронутые ассерты в `tests/core/test_config.py`, `tests/ui/test_home_view.py`, `tests/ui/test_i18n_ui.py`, `tests/integration/test_i18n_hot_reload.py`, `tests/integration/test_deck_integration.py` и `tests/modules/media/test_media_hub_view.py`, чтобы `pytest tests/` оставался `100% PASS` после завершения Этапа 2.

```text
#### Запуск этапа 2:
@fullstack-builder реализуй Этап 2 (подшаги 2.1–2.6) из .md/deck/DuckMain.md:
1. В locales/ru.json и locales/en.json переименуй sidebar.tabs.deck -> "DuckDeck", sidebar.tabs.media -> "YouTube", sidebar.tabs.sensors -> "Monitoring", добавь sidebar.tabs.music и ключи MusicView / settings.center.duckmain.* со 100% паритетом.
2. В core/config_schema.py добавь hidden_home_modules: List[str] в DuckMainConfig; в core/module_registry.py включи show_on_home=True для "general" и добавь дескриптор "music".
3. В ui/home_view.py убери отображение градусов и процентов/MUTE с плиток (_on_sensors_updated, _on_master_volume_changed, retranslate_ui) и учитывай config.duckmain.hidden_home_modules в _collect_items().
4. Перенеси Now Playing (SMTC-плеер) из modules/media/view.py в ui/music_view.py (MusicView(TouchModuleView) с Qt.NoFocus, retranslate_ui(), apply_theme(), cleanup()) через EventBus (добавь bus.media_refresh_requested); в ui/dashboard_view.py перенаправь now_playing_card.open_requested на "music".
5. В ui/main_window.py добавь self.page_music в workspace_host (не в workspace), обработай "general" и "music" в _on_open_app_requested и добавь cleanup() в _cleanup().
6. Синхронизируй затронутые тесты (test_config.py, test_home_view.py, test_i18n_ui.py, test_i18n_hot_reload.py, test_deck_integration.py, test_media_hub_view.py), чтобы pytest tests/ оставался 100% PASS.
```

---

## Этап 3. Выбор и копирование обоев рабочего стола + список модулей в настройках

> **Ответственный исполнитель:** `@fullstack-builder`  
> **Pre-Flight аудит:** `@code-review`  
> **Зависимости от предыдущих этапов:** опирается на `DuckMainConfig.hidden_home_modules` и обновлённый `HOME_MODULES` (включая `general` и `music`) из Этапа 2, а также на `AppSquircleTile` / `HomeView` из Этапа 1.

### Подшаги реализации

1. **Схема конфигурации и хелперы путей (`core/config_schema.py`):**
   - Добавить в `DuckMainConfig` поле `wallpaper_path: Optional[str] = Field(default=None, description="Путь к обоям рабочего стола DuckMain")` (значение по умолчанию `None` обеспечивает полную обратную совместимость со старыми `config.json`).
   - Добавить и экспортировать в `__all__` чистые хелперы без дублирования логики `sys._MEIPASS` / `sys.executable` / `APPDATA`:
     - `resolve_config_dir(config_path: Path | str | None = None) -> Path` (возвращает `_resolve_config_path(config_path).parent`);
     - `resolve_wallpaper_path(wallpaper_path: Optional[str], config_path: Path | str | None = None) -> Optional[Path]` (поддерживает как относительный путь от `resolve_config_dir(config_path)`, так и абсолютный путь).

2. **Локализация (`locales/ru.json`, `locales/en.json`):**
   - Добавить под `settings.center.duckmain.*` ключи со 100% паритетом RU/EN и без хардкода строк в UI:
     - `home_modules_section`: `"Модули на главном экране"` / `"Home Screen Modules"`
     - `wallpaper_section`: `"Обои рабочего стола"` / `"Desktop Wallpaper"`
     - `wallpaper_label`: `"Изображение:"` / `"Image:"`
     - `wallpaper_placeholder`: `"Стандартный градиент темы"` / `"Default theme gradient"`
     - `browse_wallpaper`: `"Обзор…"` / `"Browse…"`
     - `reset_wallpaper`: `"Сбросить"` / `"Reset"`
     - `select_wallpaper_title`: `"Выбор обоев рабочего стола"` / `"Select Desktop Wallpaper"`

3. **Управление модулями главного экрана в `DuckMainSettingsTab` (`modules/settings/center/duckmain_tab.py`):**
   - Добавить группу `self.grp_home_modules` (`QGroupBox`) с сеткой чекбоксов `self._home_module_checks: Dict[str, QCheckBox]` для каждого `desc` из `core.module_registry.HOME_MODULES` (включая `general` и `music` из Этапа 2).
   - В `_load_from_config()`: выставлять `chk.setChecked(desc.module_id not in cfg.duckmain.hidden_home_modules)` (под защитой `self._is_loading`).
   - В `retranslate_ui()`: обновлять заголовок `grp_home_modules` и тексты всех чекбоксов через `t(desc.sidebar_title_key)` (поддержка Hot Reload языка).
   - В `build_config()`: формировать `hidden_home_modules = [desc.module_id for desc in HOME_MODULES if not self._home_module_checks[desc.module_id].isChecked()]`.

4. **Выбор, копирование и сброс обоев в `DuckMainSettingsTab` (`modules/settings/center/duckmain_tab.py`):**
   - Добавить группу `self.grp_wallpaper` (`QGroupBox`) со строкой `self.txt_wallpaper` (`QLineEdit`, `setReadOnly(True)`), кнопкой `self.btn_browse_wallpaper` и кнопкой `self.btn_reset_wallpaper` (с `disable_wheel_on_inputs` и без хардкода стилей).
   - При нажатии «Обзор…» открывать `QFileDialog.getOpenFileName` с фильтром `"Images (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*.*)"` и сохранять выбранный путь как отложенный (`self._pending_wallpaper_source: Optional[Path]`), помечая вкладку dirty (без преждевременного копирования мусорных файлов при нажатии «Отмена»).
   - При нажатии «Сбросить» очищать `self._pending_wallpaper_source = None`, `self._wallpaper_path = None` и `self.txt_wallpaper.clear()`, помечая вкладку dirty.
   - В `apply_changes()`:
     - Если задан `self._pending_wallpaper_source`, копировать файл через `shutil.copy2` в `resolve_config_dir(self._config_path) / "wallpapers"` с уникальным именем `<stem>_<sha256[:8]><ext>` (защита от `shutil.SameFileError`, перезаписи одноимённых файлов и протухания кэша `HomeView`) и сохранять относительный путь `"wallpapers/<filename>"` в `self._wallpaper_path`. При `OSError` логировать ошибку и возвращать `False`.
     - Перечитывать актуальный `config.json` (`latest_cfg = load_config(self._config_path)`), собирать `new_cfg = self.build_config(base_config=latest_cfg)` с использованием `base.duckmain.model_copy(update={...})` (Anti Lost-Update — гарантированно сохраняет `hidden_home_modules`, `wallpaper_path` и все остальные секции `AppConfig`).
     - Вызывать `save_config(new_cfg, self._config_path)` и публиковать `bus.app_config_updated.emit(new_cfg.model_dump())`.

5. **Отрисовка и кэширование обоев в `HomeView` (`ui/home_view.py`):**
   - Принимать опциональный `config_path: Optional[Path | str] = None` в `HomeView.__init__` (по умолчанию `None`, что в production использует `resolve_config_dir()`).
   - Кэшировать `self._wallpaper_source_pixmap: Optional[QPixmap]` (перезагружать только при изменении `self._config.duckmain.wallpaper_path`) и `self._wallpaper_scaled_pixmap: Optional[QPixmap]` (пересчитывать только при смене источника или изменении размера виджета `resizeEvent`).
   - Масштабировать обои с `Qt.KeepAspectRatioByExpanding` и `Qt.SmoothTransformation` с центрированным crop под `self.size()`.
   - В `HomeView.paintEvent()`:
     - Сначала отрисовывать стандартный фон QSS (`QStyleOption` + `self.style().drawPrimitive(QStyle.PE_Widget, opt, painter, self)`), чтобы при `wallpaper_path=None`, отсутствии файла или битом изображении автоматически работал fallback на `pal.wallpaper_gradient` из `core/theme.py`.
     - При наличии валидного `self._wallpaper_scaled_pixmap` рисовать его на всю область `self.rect()` и накладывать лёгкую затемняющую подложку (`QColor(10, 14, 23, 85)`), сохраняя читаемость подписей плиток и `Page Dots`.
   - В `_on_app_config_updated()` и `set_config()` обновлять кэш обоев и вызывать `self.update()`. Сохранять `Qt.NoFocus` на всех элементах.

6. **Проверка совместимости и базовый прогон (`pytest`, `ruff`):**
   - Проверить сохранение при `_config_path=None` и при работе с `tmp_path`, паритет `locales/ru.json` и `locales/en.json`, а также запуск `pytest tests/core/test_i18n_linter.py`, `pytest tests/ui/test_home_view.py` и `ruff check .`.

### Проверка совместимости
- **С Этапом 1:** `AppSquircleTile` и SVG-иконки не затрагиваются; `home_pager_page` прозрачен, поэтому обои `HomeView` корректно отображаются под сеткой 4×2.
- **С Этапом 2:** `DuckMainSettingsTab` работает с расширенным `HOME_MODULES` (включая `general` и `music`) и не затирает `hidden_home_modules` благодаря `model_copy(update=...)`.
- **С Frozen-сборкой (`PyInstaller`):** копирование идёт в `resolve_config_dir() / "wallpapers"` (рядом с `.exe` или в `%APPDATA%/DuckDock`), без записи в `sys._MEIPASS`.
- **С другими вкладками настроек:** `build_config` перечитывает `load_config(self._config_path)` перед записью (Zero Lost-Update).

```text
#### Запуск этапа 3:
@fullstack-builder реализуй Этап 3 (подшаги 3.1–3.6) из .md/deck/DuckMain.md:
1. В core/config_schema.py добавь wallpaper_path: Optional[str] = None в DuckMainConfig, а также хелперы resolve_config_dir() и resolve_wallpaper_path() (экспорт в __all__).
2. В locales/ru.json и locales/en.json добавь ключи settings.center.duckmain.* для секции модулей главного экрана и выбора/сброса обоев со 100% паритетом.
3. В modules/settings/center/duckmain_tab.py:
   - Добавь grp_home_modules с чекбоксами по HOME_MODULES (синхронизация с hidden_home_modules, поддержка retranslate_ui()).
   - Добавь grp_wallpaper (QLineEdit, Обзор… через QFileDialog, Сбросить), копирование выбранного файла через shutil.copy2 в resolve_config_dir()/wallpapers/<stem>_<hash8><ext> при apply_changes(), сохранение через model_copy(update=...) без lost-update и emit bus.app_config_updated.
4. В ui/home_view.py реализуй кэширование QPixmap (source + scaled с KeepAspectRatioByExpanding и crop), отрисовку в paintEvent с лёгкой затемняющей подложкой и fallback на градиент темы через PE_Widget.
5. Проверь pytest tests/core/test_i18n_linter.py, pytest tests/ui/test_home_view.py и ruff check .

#### Pre-Flight проверка этапа 3:
@code-review проведи аудит реализации Этапа 3 из .md/deck/DuckMain.md:
Проверь 100% паритет RU/EN, отсутствие хардкода строк, защиту от SameFileError и записи в sys._MEIPASS, сохранение без lost-update (включая _config_path=None), кэширование QPixmap и Qt.NoFocus в HomeView.
```

---

## Этап 4. Тестирование и Pre-Flight аудит

> **Ответственный исполнитель:** `@bug-hunter`  
> **Pre-Flight аудит:** `@code-review`  
> **Зависимости от предыдущих этапов:** проверяет полный сквозной функционал Этапов 1–3 (`resources/icons/apple/*.svg`, `icon_path`, `general`/`music`, очистка бейджей, `hidden_home_modules`, копирование и отрисовка обоев).

### Подшаги реализации

1. **Конфигурация, пути и реестр модулей (`tests/core/test_config.py`, `tests/integration/test_phase3_architecture.py`):**
   - Проверить валидацию, значения по умолчанию (`hidden_home_modules == []`, `wallpaper_path is None`), сериализацию `DuckMainConfig` и обратную совместимость со старыми `config.json` без новых полей.
   - Проверить `resolve_resource_path()`, `resolve_config_dir()` и `resolve_wallpaper_path()` (dev-режим, относительный/абсолютный путь, а также ветку `sys.frozen = True` / `sys._MEIPASS` / `APPDATA` через `monkeypatch`).
   - Проверить наличие `general` и `music` в `HOME_MODULES` (с `icon_path`) и неизменность индексов `SIDEBAR_MODULES` (`0..4`).

2. **Рабочий стол `HomeView`, бейджи, SVG-иконки и обои (`tests/ui/test_home_view.py`):**
   - Проверить отсутствие числовых бейджей `°C`, `%` и `MUTE` на плитках `telemetry` и `audio` (в том числе после `retranslate_ui()`), при сохранении live-бейджей для `media` и `showcase`.
   - Проверить фильтрацию `hidden_home_modules`, наличие плиток `general` и `music`, а также непустой `QIcon` для модулей с SVG `icon_path`.
   - Проверить кэширование `QPixmap` (source + scaled при `resizeEvent`), отрисовку `paintEvent` для валидных обоев и fallback на градиент темы при `wallpaper_path=None`, отсутствующем или повреждённом файле.
   - Проверить `Qt.NoFocus` на всех кнопках и отсутствие `:hover` в QSS.

3. **Модуль «Музыка» `MusicView` (`tests/ui/test_music_view.py` — новый файл):**
   - Проверить `Qt.NoFocus` на `MusicView` и всех интерактивных элементах (транспорт `⏮ ⏯ ⏭`, переключатели `Auto / Web / SMTC`, список SMTC-сессий, кнопка возврата на Home).
   - Проверить реактивное обновление через `EventBus`: `bus.media_state_changed` (название, артист, обложка, play/pause), `bus.media_sessions_updated`, отправку `bus.media_refresh_requested`, транспортных команд и `bus.home_requested`.
   - Проверить `retranslate_ui()` (RU/EN), `apply_theme("obsidian" | "duckmain")` и идемпотентный `cleanup()` (отписка от всех сигналов `EventBus`).
   - Проверить `Sibling Isolation`: отсутствие прямых импортов из `modules.media` в `ui/music_view.py` (AST/текстовая проверка или импорт-аудит).

4. **Чистый Web-хаб `YouTubeMediaView` и `DashboardView` (`tests/modules/media/test_media_hub_view.py`, `tests/ui/test_dashboard_view.py`):**
   - Проверить отсутствие вкладки `Now Playing` (`btn_tab_web`, `btn_tab_now_playing`, `now_playing_page`) в `YouTubeMediaView` и корректный ответ на `bus.media_refresh_requested` (публикация актуального состояния трека/сессий в `EventBus`).
   - В `tests/ui/test_dashboard_view.py` проверить, что `now_playing_card.open_requested` ведёт на `"music"` вместо `"media"`.

5. **Настройки `DuckMainSettingsTab` (`tests/ui/test_duckmain_settings_tab.py`):**
   - Проверить отображение и переключение чекбоксов `grp_home_modules` по `HOME_MODULES`, синхронизацию с `hidden_home_modules` и `retranslate_ui()` при смене языка.
   - Проверить выбор обоев через `QFileDialog` (mock), отложенное копирование в `<config_dir>/wallpapers/<stem>_<hash8><ext>` только при `apply_changes()` (отсутствие копирования при `discard_changes()`), защиту от `SameFileError` при повторном выборе файла из `wallpapers/`, а также сброс `wallpaper_path = None`.
   - Проверить production-ветку сохранения при `_config_path=None` (через `monkeypatch` пути) и Anti Lost-Update в связке с `GeneralSettingsTab`.

6. **Интеграция `MainWindow`, `DuckMainDock` и `ControlPopover` (`tests/ui/test_main_window.py`, `tests/ui/test_duckmain_dock.py`):**
   - В `test_main_window.py`: клик по `"general"` открывает `SettingsCenterWindow` на вкладке `"general"` без добавления в MRU и без переключения `workspace_host`; клик по `"music"` скрывает затайленные окна (`_hide_all_tracked_apps()`), переключает `workspace_host` на `page_music`, обновляет MRU и эмитит `bus.media_refresh_requested`; повторный клик из MRU-слота идемпотентен; `MainWindow._cleanup()` вызывает `page_music.cleanup()`; сохранён `Qt.NoFocus`.
   - В `test_duckmain_dock.py`: SVG-иконки на MRU-слотах и `btn_home`, обязательный сброс `QIcon()` при смене слота с модуля на `app:<process>` или пустой слот, отсутствие дублирования emoji в `ControlPopover` при загруженных SVG.

7. **Полная верификация и статический анализ:**
   - Запустить `pytest tests/` — 100% `PASS`, 0 `FAILED` (включая синхронизацию `test_i18n_ui.py` и `test_i18n_hot_reload.py` с названиями `YouTube`, `DuckDeck`, `Monitoring`).
   - Запустить `pytest tests/core/test_i18n_linter.py` — 100% паритет `locales/ru.json` и `locales/en.json`, 0 хардкодных строк в UI.
   - Запустить `ruff check .` — 0 ошибок.

8. **Pre-Flight аудит (`@code-review`):**
   - Провести итоговый аудит diff этапов 1–4 перед переходом к Этапу 5 (Release DoD).

### Проверка совместимости
- **Изоляция тестов:** все новые/обновлённые тесты используют `tmp_path` и `monkeypatch` (не трогают реальный `config.json`), сбрасывают `I18nManager` и `SettingsCenterManager` в фикстурах и вызывают `cleanup()` у каждого созданного виджета во избежание утечек сигналов `EventBus`.
- **Согласованность с Этапами 1–3:** ассерты учитывают новые названия (`YouTube`, `DuckDeck`, `Monitoring`), SVG-иконки без `currentColor`, удаление бейджей температуры/громкости и наличие `page_music` в `workspace_host` (вне `workspace`).

```text
#### Запуск этапа 4:
@bug-hunter выполни Этап 4 (подшаги 4.1–4.7) из .md/deck/DuckMain.md:
1. Обнови и дополни тесты в tests/core/test_config.py, tests/integration/test_phase3_architecture.py, tests/ui/test_home_view.py, tests/modules/media/test_media_hub_view.py, tests/ui/test_dashboard_view.py, tests/ui/test_duckmain_settings_tab.py, tests/ui/test_main_window.py и tests/ui/test_duckmain_dock.py.
2. Создай tests/ui/test_music_view.py (проверка EventBus, SMTC-сессий, транспорта, выбора источника, Qt.NoFocus, retranslate_ui(), apply_theme(), cleanup() и Sibling Isolation от modules.media).
3. Прогони pytest tests/, pytest tests/core/test_i18n_linter.py и ruff check . и устрани любые выявленные дефекты/регрессии до 100% PASS.

#### Pre-Flight проверка:
@code-review проведи аудит изменений этапов 1–4 из .md/deck/DuckMain.md:
Проверь 100% паритет locales/ru.json и locales/en.json, отсутствие хардкода строк в UI, изоляцию MusicView от прямых импортов modules/media (Sibling Isolation через EventBus), соблюдение Qt.NoFocus (Stealth Focus), корректность cleanup(), копирование обоев в рабочую папку (без записи в sys._MEIPASS и SameFileError) и отсутствие lost-update при сохранении конфига.
```

---

## Узкие места и защитные правки (обязательный чеклист)

- [x] **1. SVG в Qt (`currentColor` и тёмные темы):** в `resources/icons/apple/*.svg` запрещён `stroke="currentColor"` (Qt рендерит его чёрным `#000000`). Использовать явный светлый/цветной стиль или тонирование `QPixmap` под `pal.text_primary`. *(Проверено: 13 SVG с `viewBox`, без `currentColor`)*
- [x] **2. Frozen-сборка (`DuckDock.spec`):** обязательно включить `resources/icons` в `datas` и `'PySide6.QtSvg'` в `hiddenimports`, чтобы `qsvg.dll` / `Qt6Svg.dll` попали в дистрибутив. *(Выполнено)*
- [x] **3. Утечка `QIcon` в MRU-слотах (`DuckMainDock._refresh_mru_slots`):** при переключении слота с модуля на внешнее приложение `app:<process>` или пустой слот явно вызывать `btn.setIcon(QIcon())`. *(Выполнено)*
- [x] **4. Дублирование emoji в `ControlPopover`:** при успешной загрузке SVG в `retranslate_ui()` убирать префиксы `"🌙  "`, `"🔒  "`, `"⚙  "`. *(Выполнено)*
- [x] **5. Изоляция `MusicView` от `self.workspace` и `modules.media`:** `page_music` добавляется в `workspace_host` (не в `workspace`, чтобы не сбить индексы `SIDEBAR_MODULES`); обмен с `YouTubeMediaView` (`MediaCoordinator` / `SmtcBridge`) идёт только через `EventBus` (`bus.media_refresh_requested`, `bus.media_state_changed`, `bus.media_sessions_updated`). *(Выполнено)*
- [x] **6. Порядок обработки `"general"` и повторное открытие `"music"`:** в `MainWindow._on_open_app_requested` ветка `app_id == "general"` должна срабатывать до `push_mru` и переключения `workspace_host`; повторное открытие `"music"` из MRU-слота должно быть идемпотентным и скрывать затайленные окна (`_hide_all_tracked_apps()`). *(Выполнено)*
- [x] **7. Остаточный кэш бейджей в `HomeView`:** помимо `_on_sensors_updated` / `_on_master_volume_changed`, обязательно убрать повторную установку `duckmain.home.badge_mute` в `HomeView.retranslate_ui()`. *(Выполнено)*
- [x] **8. Непрерывность `100% PASS` тестов:** адаптация ломающихся ассертов (`test_duckmain_dock.py`, `test_config.py`, `test_home_view.py`, `test_i18n_ui.py`, `test_i18n_hot_reload.py`, `test_deck_integration.py`, `test_media_hub_view.py`) выполняется в том же этапе, где меняется поведение, не откладывая до Этапа 4. *(Выполнено: 672/672 PASS)*

---

## Статус выполнения этапов

- [x] **Этап 1.** Набор SVG-иконок в стиле Apple (`resources/icons/apple/*.svg`), `resolve_resource_path()`, `ModuleDescriptor.icon_path`, интеграция в `HomeView`, `DuckMainDock`, `ControlPopover`, `DuckDock.spec`.
- [x] **Этап 2.** Локализация (`YouTube`, `DuckDeck`, `Monitoring`, `Музыка`/`Music`), очистка числовых бейджей с плиток, `general` и `music` (`MusicView` через `EventBus`), синхронизация тестов.
- [x] **Этап 3.** Обои рабочего стола (`wallpaper_path`, `resolve_config_dir()`, `resolve_wallpaper_path()`, копирование в `<config_dir>/wallpapers/`, кэшированная отрисовка в `HomeView`) и список модулей с чекбоксами (`hidden_home_modules`) в `DuckMainSettingsTab`.
- [x] **Этап 4.** Тестирование и Pre-Flight аудит (`tests/ui/test_music_view.py`, обновление тестов конфигурации, UI и интеграции; `pytest tests/` — **672 passed**, `test_i18n_linter.py` — **6/6 passed**, `ruff check .` — **0 ошибок**).
- [x] **Этап 5.** Документация и Release DoD (`pyproject.toml` `0.7.2`, `.md/changelog.md`, `.md/backend.md`, `README.md`, Serena & Memory Bank).

---

## Этап 5. Документация и Release DoD

```text
#### Запуск этапа 5 (Документация и Release DoD):
@git-release-master выполни этап 5 из .md/deck/DuckMain.md:
1. Убедись, что pytest tests/, tests/core/test_i18n_linter.py и ruff check . проходят на 100%.
2. Обнови .md/backend.md и .md/changelog.md (и при необходимости версию в pyproject.toml).
3. Актуализируй слепок архитектуры в Serena (write_memory) и файлы activeContext.md / progress.md в Memory Bank проекта duckdock.
4. Подготовь Conventional Commit и проверь готовность ветки.
```
