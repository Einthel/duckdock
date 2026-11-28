# План реализации: Universal Media & SMTC Hub (`modules.media`)

> **Этап 1 — Шаг 1**
> **Статус:** Скорректирован после аудита кодовой базы (база: `v0.6.2`)
> **Затрагиваемые модули:** `modules/media/`, `core/event_bus.py`, `requirements.txt`, `pyproject.toml`, `locales/ru.json`, `locales/en.json`
> **Смежные потребители `EventBus`:** `modules/deck/widgets/interactive_panel.py` (`DeckLeftSection`), `modules/media/widgets/mini_media_bar.py` (легаси/опциональный виджет; из `SidebarDock` удалён)

---

## 1. Результаты аудита текущей кодовой базы

### Что уже реализовано (повторно делать не нужно)

1. **Конфигурируемый список веб-сервисов:**
   - В `modules/settings/config.py` уже определены `MediaServiceConfig(id, label, url, enabled)` и `MediaConfig.services` (по умолчанию: `youtube_music`, `youtube`, `twitch`).
   - В `modules/media/view.py` уже реализованы `_rebuild_service_buttons()` и горячее обновление через `bus.media_config_updated`.
   - В `modules/media/settings_tab.py` уже есть редактор списка сервисов.
   - **Корректировка плана:** `MediaServiceConfig` **не дублируется** в `modules/media/models.py` — используется существующая модель из `modules/settings/config.py`.
2. **Базовый `TouchModuleView` и локализация:**
   - `YouTubeView` уже наследуется от `TouchModuleView` (`Qt.NoFocus`) и реализует `retranslate_ui()`.

### Выявленные пробелы и проблемы совместимости

1. **Спам-эмиссия и отсутствие арбитража:** `YouTubeView._poll_media_state()` опрашивает JS Bridge каждые 1000 мс и безусловно эмитит `bus.media_state_changed`, а `bus.media_action_requested` слушается напрямую в `YouTubeView`.
2. **Утечка подписки `EventBus`:** в `YouTubeView.cleanup()` не вызывается `super().cleanup()`, из-за чего не отключается `bus.language_changed`.
3. **Нет WinRT SMTC-интеграции:** отсутствуют `winrt-*` зависимости, `SmtcBridge`, `MediaCoordinator` и экран `Now Playing`.
4. **Контракты существующих тестов (`tests/modules/media/test_youtube_view.py`, `test_media_settings_tab.py`):**
   - Тесты импортируют `YouTubeView` и `HAS_WEBENGINE` из `modules.media.view`, вызывают `view._on_media_state_received(state)` и проверяют `btn_ytm`, `lbl_header`, `btn_login`, `btn_reload`, `lbl_fallback_title`, `btn_play_fallback`, а также точные RU/EN строки.
   - При рефакторинге все эти контракты и алиас `YouTubeView = MediaHubView` должны сохраняться.

---

## 2. Архитектура, зависимости и инварианты

### 2.1. Зависимости и совместимость (Python 3.12 + PyInstaller)

- В `requirements.txt` и `pyproject.toml` (`dependencies`) добавляются модульные WinRT-пакеты:
  - `winrt-Windows.Media.Control`
  - `winrt-Windows.Storage.Streams`
  - `winrt-Windows.Foundation`
- Обязательный флаг `HAS_WINRT` и **graceful fallback** при `ImportError`: при отсутствии WinRT-пакетов приложение и все тесты продолжают работать через встроенный веб-плеер.
- Для релизной сборки предусмотреть `hiddenimports` для `winrt.*` в PyInstaller-спецификации.

### 2.2. Модели данных (`modules/media/models.py`)

Pydantic v2 DTO (без дублирования `MediaServiceConfig` из `modules.settings.config`):

- `MediaTrackState`:
  - `title: str = ""`
  - `artist: str = ""`
  - `album: str = ""`
  - `source_app: str = ""` (например, `"Spotify.exe"`, `"chrome.exe"`, `"DuckDock"`)
  - `source_kind: Literal["embedded", "smtc"] = "smtc"`
  - `is_playing: bool = False`
  - `thumbnail_b64: Optional[str] = None` (сжатый PNG/JPEG `<= 128×128 px`)
- `SmtcSessionInfo`:
  - `session_id: str`
  - `app_id: str`
  - `display_name: str`
  - `is_playing: bool = False`
  - `is_current: bool = False`

### 2.3. SMTC-мост (`modules/media/smtc_bridge.py`)

- Наследует `QObject` и объявляет Qt-сигналы `state_updated = Signal(object)` (`MediaTrackState`) и `sessions_updated = Signal(list)` (`list[SmtcSessionInfo]`), что обеспечивает потокобезопасную доставку данных в GUI-поток через `QueuedConnection`.
- Фоновый поток `threading.Thread(daemon=True)` с собственным `asyncio` event loop для `GlobalSystemMediaTransportControlsSessionManager` (без блокировки GUI-потока Qt). В `cleanup()` цикл останавливается через `loop.call_soon_threadsafe(loop.stop)` с `thread.join(timeout=2.0)`.
- **Anti-Echo Guard:** фильтрация собственных сессий DuckDock / `QtWebEngineProcess.exe` (проверка `os.getpid()`, дерева дочерних процессов через `psutil.Process(os.getpid()).children(recursive=True)` и `SourceAppUserModelId` вроде `DuckDock` / `python.exe`), чтобы встроенный плеер не дублировался через SMTC.
- **Кэш обложек:** декодирование `IRandomAccessStreamReference` с ресайзом до `<= 128×128 px` через `QImage` (без Pillow) и LRU-кэш (`OrderedDict`, лимит 32 записи) по ключу `(source_app, title, artist)`.
- **Публичные методы:** `start()`, `get_sessions() -> list[SmtcSessionInfo]`, `select_session(session_id: str)`, `send_action(action: Literal["toggle_play", "next", "prev"])`, `cleanup()`. При `HAS_WINRT = False` все методы работают как безопасный no-op (`get_sessions()` возвращает `[]`).

### 2.4. Координатор источников (`modules/media/coordinator.py`)

Единая точка арбитража между `embedded` (JS Bridge) и `smtc` (`SmtcBridge`):

- **Протокол идентификаторов источника (`source_id`):** `"auto"` (сброс на автовыбор), `"embedded"` (встроенный веб-плеер), `"smtc:<session_id>"` (конкретная WinRT-сессия). Этот же формат используется в сигнале `bus.media_source_selected`.
- **Приоритет источника:**
  1. Явно выбранный пользователем источник/сессия (`pinned_source != "auto"`);
  2. Иначе — источник с `is_playing == True` (при одновременной игре приоритет у локального `embedded`, если пользователь не переключился на `smtc`);
  3. При паузе обоих — сохраняется последний активный источник.
- **Дифф-эмиссия:** отправляет `bus.media_state_changed.emit(state_dict)` **только при реальном изменении** значимых полей `(title, artist, is_playing, source_kind, source_app, thumbnail_b64)`. Первый пришедший снимок состояния всегда эмитится (важно для `test_youtube_view.py`).
- **Обратная совместимость:** словарь `bus.media_state_changed` сохраняет базовые ключи `{"title": str, "artist": str, "is_playing": bool}` для `DeckLeftSection` и `MiniMediaBar`, дополняя их опциональными полями `source_app`, `source_kind`, `thumbnail_b64`, `album`.
- **Эксклюзивная маршрутизация:** только `MediaCoordinator` подписывается на `bus.media_action_requested` и `bus.media_source_selected`, направляя команду либо в `embedded`-коллбэк, либо в `SmtcBridge.send_action()`.

### 2.5. UI и инварианты (`modules/media/view.py`)

- Эволюция `YouTubeView` → `MediaHubView(TouchModuleView)` с сохранением алиаса `YouTubeView = MediaHubView` и экспорта в `modules/media/__init__.py`.
- В `cleanup()` обязательно вызывать `super().cleanup()` для отписки от `bus.language_changed`.
- Верхняя панель (`quick_bar`): сохраняет `lbl_header`, динамические `_services_layout` (из `MediaConfig.services`), `btn_login`, `btn_reload` + добавляется переключатель режимов `Web` | `Now Playing` (`Qt.NoFocus`, высота `>= 44px`).
- Экран `Now Playing` (`QStackedWidget` внутри `MediaHubView`):
  - Крупная обложка трека (`160×160 px` с placeholder-иконкой при отсутствии обложки);
  - Название трека, исполнитель, бейдж приложения-источника (`Spotify`, `Chrome`, `DuckDock` и др.);
  - Крупные тач-кнопки `⏮ ⏯ ⏭` (`>= 56×56 px`, `Qt.NoFocus`);
  - Список активных SMTC-сессий для переключения источника в 1 тап + кнопка сброса на авто-выбор.
- Все строки вынесены в `locales/ru.json` и `locales/en.json`, обновляются в `retranslate_ui()`, AST-линтер `tests/core/test_i18n_linter.py` проходит без ошибок.

---

## 3. Детализированный план по шагам и агентам (Actionable Roadmap)

### Шаг 1.1: Зависимости, DTO (`models.py`) и `SmtcBridge`

- **Ответственный агент:** `@fullstack-builder`
- **Аудит:** `@code-review`
- **Детализация работ:**
  1. Добавить `winrt-Windows.Media.Control`, `winrt-Windows.Storage.Streams`, `winrt-Windows.Foundation` в `requirements.txt` и `pyproject.toml`.
  2. Создать `modules/media/models.py` с Pydantic v2 моделями `MediaTrackState` и `SmtcSessionInfo` (не дублировать `MediaServiceConfig`).
  3. Реализовать `modules/media/smtc_bridge.py`:
     - Безопасный импорт WinRT с флагом `HAS_WINRT` и заглушкой при `ImportError`.
     - Фоновый `threading.Thread` + `asyncio` loop, подписка на `SessionsChanged`, `MediaPropertiesChanged`, `PlaybackInfoChanged`.
     - Anti-Echo Guard: фильтрация сессий текущего PID и дочерних `QtWebEngineProcess` процессов.
     - Сжатие обложек через `QImage` до `<= 128×128 px` в base64 + LRU-кэш.
     - Методы `start()`, `get_sessions()`, `select_session()`, `send_action()`, `cleanup()`.
  4. Написать unit-тесты с моками WinRT-сессий, проверкой Anti-Echo фильтра, LRU-кэша и `HAS_WINRT=False` fallback в `tests/modules/media/test_smtc_bridge.py`.

#### Запуск шага 1.1:

```text
@fullstack-builder реализуй шаг 1.1 из .md/deck/plans/01_universal_media_smtc.md:
1. Добавь winrt-пакеты в requirements.txt и pyproject.toml.
2. Создай modules/media/models.py (MediaTrackState, SmtcSessionInfo) без дублирования MediaServiceConfig.
3. Реализуй modules/media/smtc_bridge.py (HAS_WINRT fallback, фоновый asyncio-поток, Anti-Echo Guard, сжатие обложек через QImage <= 128x128 и LRU-кэш, cleanup()).
4. Напиши тесты в tests/modules/media/test_smtc_bridge.py и прогони pytest tests/modules/media/.
```

#### Pre-Flight проверка:

```text
@code-review проведи аудит шага 1.1:
Проверь потокобезопасность WinRT-вызовов, отсутствие блокировки GUI-потока, корректность Anti-Echo фильтра, корректность cleanup() и соблюдение Modularity Laws.
```

---

### Шаг 1.2: `MediaCoordinator` и сквозная маршрутизация `EventBus`

- **Ответственный агент:** `@fullstack-builder`
- **Аудит:** `@code-review`
- **Детализация работ:**
  1. Обновить `core/event_bus.py`: добавить сигналы `media_sessions_updated = Signal(list)` и `media_source_selected = Signal(str)`.
  2. Создать `modules/media/coordinator.py` (`MediaCoordinator`):
     - Хранит последнее состояние `embedded` и `smtc`, а также `pinned_source` / `active_source`.
     - Реализует методы `update_embedded_state(state: dict)`, `update_smtc_state(state: MediaTrackState)`, `update_sessions(sessions: list[SmtcSessionInfo])`, `select_source(source_id: str)`.
     - Выполняет дифф-сравнение перед эмиссией `bus.media_state_changed`.
     - Подписывается на `bus.media_action_requested` и `bus.media_source_selected`, маршрутизируя команды строго одному активному исполнителю (`embedded` ИЛИ `smtc`).
     - Отписывается от `EventBus` в `cleanup()`.
  3. Интегрировать `MediaCoordinator` и `SmtcBridge` в `modules/media/view.py`:
     - `_on_media_state_received` передаёт данные в `coordinator.update_embedded_state(...)` (сохраняя совместимость с `test_youtube_view.py`).
     - Прямая подписка `YouTubeView` на `bus.media_action_requested` переносится в `MediaCoordinator`.
  4. Написать unit-тесты арбитража, дифф-эмиссии и маршрутизации в `tests/modules/media/test_media_coordinator.py`.

#### Запуск шага 1.2:

```text
@fullstack-builder реализуй шаг 1.2 из .md/deck/plans/01_universal_media_smtc.md:
1. Добавь media_sessions_updated и media_source_selected в core/event_bus.py.
2. Создай modules/media/coordinator.py (арбитраж embedded vs smtc, дифф-эмиссия media_state_changed, эксклюзивная маршрутизация media_action_requested, cleanup()).
3. Подключи MediaCoordinator и SmtcBridge в modules/media/view.py, сохранив совместимость тестов test_youtube_view.py и контракта для DeckLeftSection / MiniMediaBar.
4. Напиши тесты в tests/modules/media/test_media_coordinator.py и прогони pytest tests/.
```

#### Pre-Flight проверка:

```text
@code-review проведи аудит шага 1.2:
Проверь отсутствие гонок между embedded и smtc, отсутствие дублирования команд, обратную совместимость словаря media_state_changed и полную отписку от EventBus в cleanup().
```

---

### Шаг 1.3: UI `MediaHubView` (`Web | Now Playing`), `DeckLeftSection` / `MiniMediaBar` и локализация

- **Ответственный агент:** `@frontend-ui-designer` (UI/QSS и экран `Now Playing`) + `@fullstack-builder` (связка с координатором, локализация и тесты)
- **Аудит:** `@code-review`
- **Детализация работ:**
  1. Обновить `modules/media/view.py`:
     - Переименовать `YouTubeView` → `MediaHubView(TouchModuleView)` с алиасом `YouTubeView = MediaHubView` и экспортом в `modules/media/__init__.py`. Поддержать опциональные параметры конструктора `smtc_bridge` / `coordinator` для изоляции в тестах и автоматический `cleanup()` на `destroyed`.
     - В `cleanup()` добавить вызов `super().cleanup()` и остановку `SmtcBridge` / `MediaCoordinator`.
     - Добавить `QStackedWidget` с переключением `Web` | `Now Playing` в `quick_bar` (кнопки `Qt.NoFocus`, высота `>= 44px`). При `HAS_WEBENGINE = False` вкладка `Web` сохраняет существующий fallback-плеер, а вкладка `Now Playing` остаётся полностью рабочей для SMTC.
     - Реализовать страницу `Now Playing`: обложка трека (`thumbnail_b64` / placeholder), заголовок, артист, бейдж `source_app`, крупные кнопки `⏮ ⏯ ⏭` (`>= 56×56 px`, `Qt.NoFocus`), панель выбора активной SMTC-сессии (`auto`, `embedded`, `smtc:<id>`).
  2. Обновить `modules/deck/widgets/interactive_panel.py` (`DeckLeftSection`) и `modules/media/widgets/mini_media_bar.py`:
     - Опциональное отображение `source_app` (в тултипе/подзаголовке при наличии), сохранение корректного `retranslate_ui()` и обратной совместимости с текущими тестами `test_deck_panel.py` и `test_i18n_ui.py`.
  3. Добавить ключи в `locales/ru.json` и `locales/en.json` со 100% паритетом, **не меняя существующие ключи** (`media.header.title`, `media.nav.*`, `media.player.*`, `media.fallback.*`):
     - `media.hub.tab_web`, `media.hub.tab_now_playing`, `media.hub.no_track`, `media.hub.auto_source`, `media.hub.source_embedded`
     - `media.smtc.sessions_title`, `media.smtc.no_sessions`, `media.smtc.playing`, `media.smtc.paused`
  4. Написать UI-тесты в `tests/modules/media/test_media_hub_view.py` и прогнать весь набор `pytest tests/` (включая `tests/core/test_i18n_linter.py`).

#### Запуск шага 1.3:

```text
@frontend-ui-designer @fullstack-builder реализуй шаг 1.3 из .md/deck/plans/01_universal_media_smtc.md:
1. В modules/media/view.py переименуй YouTubeView -> MediaHubView (с алиасом YouTubeView = MediaHubView), добавь переключатель Web | Now Playing, экран Now Playing (обложка, источник, кнопки >= 56px, список SMTC-сессий) и super().cleanup().
2. Обнови отображение source_app в DeckLeftSection (modules/deck/widgets/interactive_panel.py) и MiniMediaBar (modules/media/widgets/mini_media_bar.py) без поломки существующих тестов.
3. Добавь переводы media.hub.* и media.smtc.* в locales/ru.json и locales/en.json.
4. Напиши UI-тесты в tests/modules/media/test_media_hub_view.py и проверь pytest tests/ (включая tests/core/test_i18n_linter.py).
```

#### Pre-Flight проверка:

```text
@code-review проведи аудит шага 1.3:
Проверь Stealth Focus (Qt.NoFocus на всех новых виджетах), iGPU isolation (QTWEBENGINE_CHROMIUM_FLAGS не затронуты), 100% паритет RU/EN ключей, прохождение tests/core/test_i18n_linter.py и отсутствие прямых межмодульных импортов.
```

---

### Шаг 1.4: Финализация и релизный протокол (Definition of Done)

- **Ответственный агент:** `@git-release-master`
- **Детализация работ:**
  1. Полный прогон `pytest tests/` (100% PASS) и `ruff check .`.
  2. Обновление `.md/changelog.md` и `.md/backend.md` (новые сигналы `EventBus` и подсистема `SmtcBridge` / `MediaCoordinator`).
  3. Синхронизация памяти проекта (`serena:write_memory` и `memory-bank`).
  4. Оформление коммита по стандарту Conventional Commits.

#### Запуск шага 1.4:

```text
@git-release-master выполни чеклист Definition of Done для этапа Universal Media & SMTC Hub:
1. Убедись в 100% прохождении pytest tests/ и ruff check .
2. Обнови .md/changelog.md, .md/backend.md, память Serena и Memory Bank.
3. Подготовь релизный коммит по Conventional Commits.
```

---

## 4. Итоговый вариант реализации (As-Built, v0.6.3)

> **Статус:** Завершено и верифицировано (`601 passed`)

1. **Гибридная архитектура `MediaHubView` (`modules/media/view.py`):**
   - `YouTubeView` эволюционировал в `MediaHubView(TouchModuleView)` (с алиасом `YouTubeView = MediaHubView` и экспортом в `modules/media/__init__.py`).
   - Верхняя панель `quick_bar` содержит `lbl_header`, динамические кнопки сервисов (`MediaConfig.services`), кнопку обновления `btn_reload` и переключатель режимов `Веб` | `Сейчас играет` (`Qt.NoFocus`, высота `>= 44px`).
   - Устаревшая кнопка `btn_login` скрыта с видимой панели `quick_bar` (сохранена для обратной совместимости тестов); добавлен сигнал `bus.media_auth_updated`, по которому `MediaHubView` автоматически перезагружает страницу после авторизации или сброса cookies в `MediaSettingsTab`.
   - Экран `Now Playing` отображает обложку (`160×160 px` с placeholder `"🎵"`), название, артиста/альбом, бейдж `source_app`, крупные кнопки `⏮ ⏯ ⏭` (`>= 56×56 px`, `Qt.NoFocus`), кнопки выбора `Автовыбор` / `Встроенный плеер` и список системных SMTC-сессий.

2. **Системный WinRT SMTC-мост (`modules/media/smtc_bridge.py`):**
   - Фоновый `asyncio`-поток с `HAS_WINRT` fallback, Anti-Echo Guard (фильтрация собственного PID, `QtWebEngineProcess.exe` и `DuckDock`), сжатием обложек через `QImage` (`<= 128×128 px`) и LRU-кэшем (32 записи).
   - Для команды `toggle_play` реализован fallback: если `try_toggle_play_pause_async()` возвращает `False`, мост вызывает `try_pause_async()` / `try_play_async()`.
   - Проверено на десктопном клиенте Яндекс.Музыки (`ru.yandex.desktop.music`): отображение трека, обложки и управление работают через SMTC.

3. **Арбитраж и маршрутизация (`modules/media/coordinator.py` + `core/event_bus.py`):**
   - `EventBus` дополнен сигналами `media_sessions_updated`, `media_source_selected` и `media_auth_updated`.
   - `MediaCoordinator` выполняет арбитраж `embedded` vs `smtc`, дифф-эмиссию `bus.media_state_changed` и эксклюзивную маршрутизацию `bus.media_action_requested`.

4. **Уточнение по Яндекс.Музыке и `QtWebEngine`:**
   - Поскольку стоковый `QtWebEngine` (PySide6 6.7.2) собран без проприетарного кодека AAC (`mse_aac: false`), веб-интеграция и OAuth-пресет Яндекс.Музыки удалены из `MediaSettingsTab`, `WebProfileManager` и `config.json`; воспроизведение и управление Яндекс.Музыкой полностью переведены на десктопный клиент через WinRT SMTC.

5. **Исправление мультимедиа-клавиш DuckDeck и упаковки `.exe`:**
   - В `MediaExecutor.VK_MAP` (`modules/deck/executors.py`) исправлен код `play_pause` с `0xCD` на `0xB3` (`VK_MEDIA_PLAY_PAUSE`).
   - В `DuckDock.spec` и `build_exe.py` добавлены `collect_all('winrt')`, `hiddenimports` для `winrt.*` и упаковка каталога `locales`.
