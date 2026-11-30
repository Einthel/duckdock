# Global Fix Roadmap: Устранение техдолга, багов и приведение DuckDock к модульной архитектуре

> **Статус:** ✅ Выполнено полностью (`v0.6.5`–`v0.6.6`, все 5 фаз завершены; `pytest tests/` = **635 passed**, `ruff check .` = **0 ошибок**)  
> **Основание:** [audit_report.md](file:///C:/Users/nexus/.gemini/antigravity/brain/8d43dbb2-fe45-4bc5-a83e-ec61d3d2ba41/audit_report.md)  
> **Закон проекта:** [GEMINI.md](file:///d:/Projects_X/duckdock/GEMINI.md) (включая Раздел 7 — Правила модулей, UI и сквозного функционала)  
> **Базовый статус на старте:** `pytest tests/` = **629 passed**, `tests/core/test_i18n_linter.py` = **6 passed**, `ruff check .` = **61 ошибка**.

---

## Матрица ответственности (RACI)

| Фаза | Исполнитель (Responsible) | Аудит (Pre-Flight) | Цель фазы | Статус |
| :--- | :--- | :--- | :--- | :--- |
| **Фаза 1** | `@bug-hunter` | `@code-review` | Runtime-баги, фокус `Qt.NoFocus`, HiDPI `FocusGuardian`, `ruff = 0` | ✅ Выполнено |
| **Фаза 2** | `@fullstack-builder` | `@code-review` | Надёжность `config.json`, сквозные контракты `Peripherals`, prod-тесты | ✅ Выполнено |
| **Фаза 3** | `@fullstack-builder` | `@code-review` | Dependency Rule, Sibling Isolation, единый реестр модулей, чистка шимов | ✅ Выполнено (`v0.6.5`) |
| **Фаза 4** | `@frontend-ui-designer` | `@code-review` | Единый `core/theme.py` (Dark Obsidian v2), тач-эргономика `>=44px`, диалоги | ✅ Выполнено (`v0.6.6`) |
| **Фаза 5** | `@fullstack-builder` / `@git-release-master` | `@code-review` | Декомпозиция God-файлов, i18n-чистота, синхронизация документации и DoD | ✅ Выполнено (`v0.6.6`) |

---

## Фаза 1. Критические runtime-баги, инварианты фокуса и статический анализ (Hotfix & Stability)

**Цель:** Устранить все блокеры, способные вызвать `NameError`, `RuntimeError`, порчу COM-потоков или перехват фокуса, и довести `ruff check .` до 0 ошибок.

### Шаг 1.1. Исправление `NameError` и очистка `ruff check .` (61 → 0)
- `modules/deck/widgets/deck_grid.py:84, 145`: импортировать `DeckButtonConfig` (устранить `F821 NameError` при `load_page()`/`refresh_page()`).
- `modules/deck/editor/widget.py:1098`: импортировать `Union` (`F821`).
- `modules/deck/editor/window.py:76`: удалить неиспользуемую переменную `btn_cancel` (`F841`).
- `modules/media/web_profile.py:17`: исправить порядок импортов (`E402`).
- Устранить все оставшиеся `F401`, `F811`, `E714`, `W293` в `modules/deck/*`, `ui/showcase_view.py` и `tests/*`.
- **Критерий:** `ruff check .` возвращает 0 ошибок; `pytest tests/` — 100% PASS.

### Шаг 1.2. Починка `AudioExecutor`, COM-потокобезопасности и утечки `CoInitialize()`
- `modules/deck/executors.py:233-240, 274-299`:
  - Убрать несуществующие импорты `modules.audio.platform.endpoint_volume` (`EndpointVolume`) и `modules.audio.platform.session_volume` (`get_foreground_session_volume`), а также вызов несуществующего `step_master_volume`.
  - Убрать фейковый возврат `(True, t("deck.notify.volume_updated", percent=50))` при ошибке в `target == "focus_app"` — возвращать честный `(False, ...)` с логированием.
  - Перевести выполнение аудио-команд из `QThreadPool` (`ActionRunnable`) на потокобезопасную отправку сигналов в GUI-поток (`EventBus` / `QMetaObject.invokeMethod`), чтобы не дёргать кешированные STA COM-указатели `AudioManager` (`_cached_speakers`, `_cached_endpoint_volume`, `_cached_mic_volume`) из чужих потоков.
- `modules/audio/platform/device_switcher.py:102-125`: сбалансировать `_ensure_com_init()` парным `CoUninitialize()` в `finally` (по аналогии с `set_default_playback_device`).
- **Критерий:** Все аудио-действия `DuckDeck` работают без `ImportError`/`RPC_E_WRONG_THREAD` и возвращают реальный статус; `pytest tests/modules/deck/ tests/modules/audio/` — 100% PASS.

### Шаг 1.3. Инвариант фокуса (`Qt.NoFocus`) и HiDPI в `FocusGuardian`
- `modules/media/view.py:318`: добавить `self.web_view.setFocusPolicy(Qt.NoFocus)` (а также для `web_page_container` и `content_stack`).
- `modules/audio/view.py:399`: добавить `self.scroll_area.setFocusPolicy(Qt.NoFocus)`.
- `ui/main_window.py:151, 165, 216`: задать `Qt.NoFocus` для `central_widget`, `workspace` (`QStackedWidget`) и динамических контейнеров приложений.
- `ui/main_window.py:425` и `core/focus_guardian.py:192-222`: передавать в `focus_guardian.subscreen_rect` **физические** координаты монитора (как в `MouseBarrier`), а не логические DIP `QScreen.geometry()`.
- `core/focus_guardian.py:90-109`: перевести остановку `_FocusHookThread` на корректное завершение в его потоке (`WM_QUIT` / `PostThreadMessage`) без вызова `UnhookWinEvent` из GUI-потока и без `self.terminate()`.
- **Критерий:** Клик/тап по встроенному `QWebEngineView` и скролл-областям не уводит фокус с основного 27" монитора; при масштабировании 125%/150% `FocusGuardian` корректно определяет границы 7" экрана.

### Шаг 1.4. Жизненный цикл (`cleanup`), dangling `QPushButton` и потоки `Media`/`Peripherals`
- `ui/main_window.py:112-117, 468-477`:
  - Вынести `qapp.aboutToQuit.connect(self._cleanup)` из-под условия `if self.config.stealth.anti_cursor_warp:` — регистрация должна быть безусловной.
  - В `_cleanup()` добавить вызовы `self.page_showcase.cleanup()` и `self.sidebar.cleanup()`.
- `modules/media/view.py:711-720, 751-775`:
  - В `_rebuild_service_buttons()` после `deleteLater()` сбрасывать `self.btn_ytm = None`, `self.btn_yt = None`, `self.btn_twitch = None` (или обновлять текст напрямую через словарь `_service_buttons`), чтобы `retranslate_ui()` не обращался к удалённым C++-объектам.
  - В `_on_url_changed()` учитывать настройку `MediaConfig.user_agent_mode` (`"firefox"` vs `"chrome"`) и не перезаписывать её принудительно на `DESKTOP_CHROME_UA`.
- `modules/media/smtc_bridge.py:133-139, 234-254`: защитить `_clear_winrt_subscriptions()` мьютексом `threading.Lock`, чтобы `cleanup()` и `finally` фонового потока не гонялись при таймауте `join()`; кэшировать/ограничить частоту `psutil.Process(own_pid).children(recursive=True)`.
- `modules/peripherals/service.py:121-126, 139-146`: не обнулять `self._thread = None`, если `wait(2000)` вернул `False`; не выполнять `poll_once()` синхронно на GUI-потоке при `refresh_now()`.
- **Критерий:** Отсутствуют `RuntimeError` при переключении сервисов в `MediaHubView` и смене языка; при выходе из приложения все модули корректно освобождают ресурсы.

```text
#### Запуск шагов [1.1 - 1.4]:
@bug-hunter реализуй Фазу 1 (шаги 1.1–1.4) из .md/deck/global_fix.md:
1. Исправь F821 NameError в deck_grid.py и widget.py и доведи `ruff check .` до 0 ошибок.
2. Почини AudioExecutor (убери несуществующие импорты, фейковый успех и кросс-поточный COM), добавь CoUninitialize() в device_switcher.py.
3. Закрой дыры Qt.NoFocus (QWebEngineView, QScrollArea, MainWindow), переведи FocusGuardian на физические координаты DPI и почини остановку _FocusHookThread.
4. Почини MainWindow._cleanup(), dangling кнопки и User-Agent в MediaHubView, а также гонки teardown в SmtcBridge и PeripheralsService.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Фазы 1 (.md/deck/global_fix.md):
Проверь `ruff check .` == 0, `pytest tests/` == 100% PASS, соблюдение инвариантов Qt.NoFocus, отсутствие кросс-поточного COM и утечек в _cleanup().
```

---

## Фаза 2. Надёжность конфигурации и сквозных контрактов (Config & Cross-Panel Integrity)

**Цель:** Исключить потерю настроек в `SettingsCenterWindow` и замкнуть сквозные сценарии модуля `peripherals`, зафиксировав их тестами production-ветки.

### Шаг 2.1. Устранение Lost-Update гонки в `config.json` и защита Frozen-сборки
- `modules/settings/center/general_tab.py:421-458`: добавить сохранение `peripherals=self._config.peripherals` (и аудит всех остальных полей `AppConfig`) в `GeneralSettingsTab.build_config()`, чтобы применение общих настроек не сбрасывало секцию периферии.
- `modules/media/settings_tab.py:506, 520`, `modules/telemetry/settings_tab.py:259, 271`, `modules/audio/settings_tab.py:305-307`:
  - Убрать условие `if self._config_path is None` — вкладочные `apply_changes()` обязаны **всегда** перечитывать актуальный конфиг с диска (`load_config(self._config_path)`), обновлять только свою секцию и возвращать реальный `bool` от `save_config(...)`.
- `ui/showcase_view.py:196`: перед сохранением яркости/настроек перечитывать актуальный `config.json` с диска вместо записи устаревшего `self.config`.
- `modules/settings/config.py:169-180, 222-236`:
  - В `_resolve_config_path()` при `sys.frozen` исключить fallback в `sys._MEIPASS` (писать только рядом с `sys.executable` или в `%APPDATA%/DuckDock/config.json`).
  - Добавить `PeripheralsConfig` в `__all__`.
- **Критерий:** `SettingsCenterWindow.apply_all()` сохраняет изменения всех 6 вкладок без затирания соседних секций; frozen-режим не пишет в `_MEIPASS`.

### Шаг 2.2. Замыкание сквозного функционала `Peripherals`
- `core/event_bus.py:62` и `modules/peripherals/service.py:230-231`: подключить обработчик `bus.peripherals_alert_sound_requested` (например, в аудио/саундборд-сервисе через `EventBus`), чтобы оповещение о низком заряде реально воспроизводилось.
- `modules/peripherals/service.py` и `modules/peripherals/settings_tab.py:56-59`: добавить метод/сигнал получения текущего кэша `_known_devices` при открытии `PeripheralsSettingsTab`, чтобы таблица устройств заполнялась мгновенно, не дожидаясь 45-секундного цикла опроса.
- **Критерий:** Открытие вкладки `Peripherals` сразу показывает известные устройства; при срабатывании порога заряда проигрывается звук оповещения.

### Шаг 2.3. Покрытие тестами production-ветки
- Добавить тесты на `apply_all()` и `apply_changes()` с `_config_path=None` (через `monkeypatch` пути конфига) для всех вкладок настроек, проверяющие отсутствие затирания `peripherals` и соседних секций.
- Добавить тесты для `AudioExecutor` (включая негативные сценарии без фейкового успеха), `MediaHubView._rebuild_service_buttons()` + `retranslate_ui()`, `FocusGuardian` с DPI 150%, и сквозной цепочки `peripherals_alert_sound_requested`.
- **Критерий:** `pytest tests/` — 100% PASS, все новые сценарии покрыты без маскирующих моков production-пути.

```text
#### Запуск шагов [2.1 - 2.3]:
@fullstack-builder реализуй Фазу 2 (шаги 2.1–2.3) из .md/deck/global_fix.md:
1. Устрани гонку lost-update в config.json across GeneralSettingsTab, MediaSettingsTab, TelemetrySettingsTab, AudioSettingsTab и ShowcaseView; защити _resolve_config_path() от sys._MEIPASS.
2. Подключи подписчика для bus.peripherals_alert_sound_requested и реализуй мгновенное заполнение таблицы PeripheralsSettingsTab из кэша.
3. Напиши интеграционные тесты для production-ветки (_config_path=None) и починенных сценариев.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Фазы 2 (.md/deck/global_fix.md):
Проверь отсутствие затирания секций AppConfig при apply_all(), возврат bool из save_config(), отсутствие мёртвых сигналов EventBus.
```

---

## Фаза 3. Архитектурный рефакторинг: Dependency Rule & Sibling Isolation

**Цель:** Привести код в соответствие с Разделами 6 и 7 `GEMINI.md` — убрать обратные импорты `core` ↔ `modules` ↔ `ui` и развязать модули между собой.

### Шаг 3.1. Вынос общих контрактов и UI-примитивов в `core/`
- Перенести `AppConfig`, `load_config`, `save_config` (из `modules/settings/config.py`) и базовый контракт вкладок `BaseSettingsTab` (из `modules/settings/center/base.py`) в `core/config_schema.py` / `core/settings_base.py` (оставив re-export шимы в `modules/settings/` на время миграции).
- Перенести переиспользуемые тач-виджеты `ui/widgets/{touch_slider,marquee_label,sparkline}.py` в `core/widgets/` (оставив re-export шимы в `ui/widgets/`), перевести `modules/audio/view.py`, `modules/deck/widgets/interactive_panel.py`, `modules/media/widgets/mini_media_bar.py`, `modules/telemetry/view.py` на импорты из `core/widgets/`.
- Убрать `import win32api` из `ui/main_window.py:351` в `core/mouse_barrier.py` (метод `get_cursor_pos()`).
- **Критерий:** Ни один модуль в `modules/*` не импортирует `ui.*`; в `ui/*` нет сырых вызовов `win32api`.

### Шаг 3.2. Развязка `modules/deck` от `modules/audio` и `modules/settings`
- Убрать прямые импорты `modules.audio.*` из `modules/deck/executors.py`, `modules/deck/view.py:169` и `modules/deck/models.py:11,740`:
  - Управление громкостью, mute и переключением аудиоустройств из `Deck` перевести на запросы/события `EventBus` (`bus.audio_command_requested` / DTO) с обработчиком в `AudioManager`.
- Убрать прямой импорт `SettingsCenterManager` и доступ к приватному `win._tabs[2].editor_widget.set_page(page_id)` из `modules/deck/widgets/interactive_panel.py:735-743`:
  - Заменить на событие `bus.open_settings_requested.emit("deck", {"page_id": page_id})`.
- **Критерий:** `rg "from modules\." modules/` показывает **0** прямых межмодульных импортов (кроме временных шимов, если остались).

### Шаг 3.3. Единый реестр модулей (`module_id`) в `MainWindow`, `SidebarDock` и `SettingsCenterWindow`
- Ввести строковый `module_id` (`"media"`, `"telemetry"`, `"deck"`, `"audio"`, `"showcase"`, `"peripherals"`, `"general"`) и декларативный реестр вкладок вместо магических чисел `0..5`.
- Синхронизировать `SidebarDock._open_settings_center()` с `SettingsCenterWindow` по `module_id` (например, `"showcase"` открывает `"general"`, а `"peripherals"` корректно открывается по своему ID).
- Убрать из `ui/main_window.py:178, 182` ручное создание и инъекцию `PeripheralsSensorsWidget` и `BatteryBadgeStrip` в `SensorsView` и `DeckView` — заменить на `EventBus`-подписку / слоты расширения по контракту.
- **Критерий:** Добавление нового модуля не требует правки магических индексов в 3 местах; `MainWindow` не инстанциирует внутренние виджеты одного модуля для другого.

### Шаг 3.4. Очистка мёртвого кода, шимов и глухих `except: pass`
- Удалить неиспользуемый `modules/settings/view.py` (548 строк, предварительно проверив отсутствие ссылок в тестах/скриптах) и 4 неиспользуемых шима в `ui/modules/{audio_view,deck_view,sensors_view,youtube_view}.py`.
- Пометить 16 шимов в `core/` (`core/aida_reader.py`, `core/audio_manager.py`, `core/deck/*` и др.) как deprecated или перевести оставшиеся тесты на прямые пути `modules.*` с последующим удалением шимов.
- В критичных модулях (`core/focus_guardian.py`, `modules/telemetry/hardware_monitor.py`, `modules/deck/sound_engine.py`, `modules/peripherals/providers/airpods_provider.py`, `modules/media/smtc_bridge.py`) заменить операционные `except Exception: pass` на `logger.debug(...)` (оставив `pass` только в teardown-отписках).
- **Критерий:** `pytest tests/` и `ruff check .` — 100% чисты; операционные сбои видны в логах.

```text
#### Запуск шагов [3.1 - 3.4]:
@fullstack-builder реализуй Фазу 3 (шаги 3.1–3.4) из .md/deck/global_fix.md:
1. Вынеси AppConfig, BaseSettingsTab и общие touch-виджеты в core/, убери win32api из ui/main_window.py.
2. Развяжи modules/deck от modules/audio и modules/settings через EventBus и DTO.
3. Введи единый реестр module_id для SidebarDock, MainWindow и SettingsCenterWindow; убери инъекцию виджетов Peripherals из MainWindow.
4. Удали мёртвые модули/шимы и замени глухие except: pass в критичных сервисах на logger.debug.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Фазы 3 (.md/deck/global_fix.md):
Проверь 100% соблюдение Dependency Rule и Sibling Isolation (0 импортов modules.<A> -> modules.<B> и modules -> ui), сохранность всех 629+ тестов.
```

---

## Фаза 4. Единая дизайн-система (`core/theme.py`) и тач-эргономика 7"

**Цель:** Ликвидировать визуальный дрейф, дублирование Dark Obsidian v2 и мелкие не-тачевые элементы управления на 7" экране.

### Шаг 4.1. Создание единого модуля темы `core/theme.py`
- Вынести токены **Dark Obsidian v2** (`SURFACE_0_CANVAS`, `SURFACE_1_PANEL`, `SURFACE_2_CARD`, `SURFACE_3_HOVER`, `BORDER_SURFACE_1`, `BORDER_SURFACE_2`, `BORDER_FOCUS_NEON`, `BORDER_FOCUS_BASE`, `TEXT_PRIMARY_HIGH`, `TEXT_SECONDARY_MED`, `TEXT_MUTED_SUBTLE`, статусные/акцентные цвета, `FONT_FAMILY_UI`, `FONT_FAMILY_MONO`, радиусы `6/8/12/14 px`) в `core/theme.py`.
- Добавить туда же единые хелперы:
  - `apply_touch_scroll(scroll_area: QScrollArea)` (`QScroller.grabGesture` + единый 6px тёмный `QScrollBar` + `Qt.NoFocus`).
  - Общие QSS-шаблоны для заголовков 7" панелей, карточек, пустых состояний и статусных бейджей.
- Перевести `modules/deck/editor/styles.py` и `modules/settings/center/styles.py` на импорт токенов из `core/theme.py` (устранив расхождение `#0078d4` vs `#2563eb`).
- **Критерий:** Все дизайн-токены живут в одном месте (`core/theme.py`).

### Шаг 4.2. Миграция 7" представлений и виджетов на `core/theme.py`
- Убрать захардкоженные hex-палитры и избыточные inline `setStyleSheet` из `modules/telemetry/view.py`, `modules/audio/view.py`, `modules/media/view.py`, `modules/deck/view.py`, `modules/deck/widgets/interactive_panel.py`, `modules/peripherals/widgets/{battery_panel,battery_card,battery_badge_strip}.py`, `ui/showcase_view.py`, `ui/sidebar.py`, `ui/main_window.py`.
- Унифицировать фоны канваса (`SURFACE_0_CANVAS`), карточек (`SURFACE_2_CARD`, `12px`), статусные бейджи и заголовки 7" панелей.
- **Критерий:** Все 7" экраны выглядят консистентно в единой палитре Dark Obsidian v2.

### Шаг 4.3. Тач-эргономика `>= 44×44 px`, отказ от `:hover` и стилизация диалогов
- Довести до минимума `44×44 px` все мелкие кнопки:
  - `modules/peripherals/widgets/battery_panel.py:62-66` (`btn_refresh`)
  - `modules/audio/view.py:111-118, 351` (`btn_refresh`, `btn_switch_device`)
  - `modules/media/view.py:55-78` (`.reload-btn`, `.quick-btn`)
  - `modules/deck/widgets/header_bar.py:64, 92-98` (`btn_reload`, `.deck-pill-btn`)
  - `modules/deck/widgets/interactive_panel.py:90, 280` (`DotPagingWidget` тап-зона)
- Заменить `:hover` без `:pressed` на `:pressed` и `[active="true"]` / `[state="..."]` в `modules/media/view.py` и `ui/showcase_view.py`.
- Стилизовать `MediaOAuthDialog` (`modules/media/settings_tab.py:66-118`) в тёмную тему `SettingsCenter` и перевести поповеры `FontCustomizationPopover` и `HotkeyPopover` на токены `core/theme.py`.
- **Критерий:** На 7" экране нет ни одного интерактивного элемента `< 44px` и нет залипающего `:hover`; все модальные окна и поповеры в тёмной теме.

```text
#### Запуск шагов [4.1 - 4.3]:
@frontend-ui-designer реализуй Фазу 4 (шаги 4.1–4.3) из .md/deck/global_fix.md:
1. Создай core/theme.py с едиными токенами Dark Obsidian v2 и helper-ом apply_touch_scroll(); переведи DeckEditor и SettingsCenter на него.
2. Мигрируй все 7" представления (Audio, Telemetry, Media, Deck, Peripherals, Showcase, Sidebar, MainWindow) на core/theme.py, унифицируй заголовки, карточки и бейджи.
3. Подними все тач-кнопки до >=44x44 px, замени :hover на :pressed/[active="true"] и стилизуй MediaOAuthDialog + поповеры.

#### Pre-Flight проверка:
@code-review проведи аудит реализации Фазы 4 (.md/deck/global_fix.md):
Проверь отсутствие локальных hex-палитр в новых/обновлённых виджетах, соблюдение стандарта >=44px, отсутствие залипающего :hover и прохождение pytest + ruff.
```

---

## Фаза 5. Декомпозиция God-файлов, i18n-чистота и синхронизация документации (DoD)

**Цель:** Убрать монолитные файлы >800 LOC, дочистить i18n-заглушки и синхронизировать всю проектную документацию и память.

### Шаг 5.1. Декомпозиция монолитных файлов и i18n-чистота
- Разбить `modules/deck/editor/widgets/button_property_form.py` (1876 строк) на компактный координатор формы + отдельные модули подформ по категориям действий.
- Разбить `modules/telemetry/view.py` (1331 строка) на `SensorsView` (компоновка) + отдельные виджеты карточек доменов (CPU, GPU, RAM/Storage, Network) в `modules/telemetry/widgets/`.
- Разнести `modules/deck/widgets/interactive_panel.py` (919 строк, 6 классов) по отдельным файлам в `modules/deck/widgets/`.
- Убрать остаточные хардкодные строки до `retranslate_ui()` (`modules/audio/view.py:331`, `modules/telemetry/view.py:442,818`, `modules/deck/widgets/interactive_panel.py:659,664`, `modules/deck/editor/widgets/touchbar_section.py:95-151`) в `locales/ru.json` и `locales/en.json`.
- **Критерий:** В кодовой базе нет UI-монолитов >600–700 строк; `test_i18n_linter.py` проходит на 100%.

### Шаг 5.2. Финальный протокол Definition of Done и синхронизация документации
- Синхронизировать версию проекта в `pyproject.toml`, `main.py:83` и `.md/backend.md`.
- Задокументировать в `.md/backend.md` и `.md/changelog.md`:
  - модуль `modules/peripherals` (провайдеры, `PeripheralsService`, `EventBus`-сигналы, виджеты);
  - `SettingsCenterWindow` с актуальными 6 вкладками (убрать упоминания «5 tabs» и удалённого `SettingsView`);
  - `core/theme.py` и единый реестр модулей `module_id`.
- Выполнить полный DoD: `pytest tests/` (100% PASS), `ruff check .` (0 ошибок), `tests/core/test_i18n_linter.py` (PASS), обновить память Serena (`architecture`, `focus_invariants`, `audio_subsystem`) и Memory Bank (`activeContext.md`, `progress.md`).
- **Критерий:** Все проверки зелёные, документация и память на 100% соответствуют коду.

```text
#### Запуск шагов [5.1 - 5.2]:
@fullstack-builder реализуй шаг 5.1 из .md/deck/global_fix.md:
Декомпозируй button_property_form.py, telemetry/view.py и interactive_panel.py и вынеси остаточные хардкодные строки в locales/ru.json и locales/en.json.

@git-release-master выполни шаг 5.2 из .md/deck/global_fix.md:
Синхронизируй версии (pyproject.toml, main.py, .md/backend.md), задокументируй modules/peripherals и 6 вкладок SettingsCenterWindow, прогони полный DoD (pytest, ruff, i18n_linter) и обнови Serena/Memory Bank.

#### Pre-Flight проверка:
@code-review проведи финальный аудит Фазы 5 (.md/deck/global_fix.md):
Проверь pytest tests/ == 100% PASS, ruff check . == 0, test_i18n_linter.py == PASS, отсутствие расхождений между кодом, GEMINI.md и .md/backend.md.
```
