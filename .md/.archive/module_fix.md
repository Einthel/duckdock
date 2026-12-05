# Архитектурный аудит и план эволюции DuckDock: «Оболочка-ОС + Модули-приложения»

> **Статус:** Actionable Roadmap (утверждённая стратегия поэтапных релизов)
> **Базовый аудит:** `v0.7.5` (`main.py`, `core/`, `ui/`, `modules/`)
> **Цель:** довести архитектуру до чистой модели «оболочка-фундамент (`core/` + `ui/`) + независимые подключаемые модули-приложения (`modules/`)» с изолированным запуском (`--module <id>`) и безопасным Dev Hot-Reload, не ломая Win32-инварианты (`WS_EX_NOACTIVATE`, `FocusGuardian`, `MouseBarrier`, `TouchCursorFilter`, `DimmerOverlay`).

---

## 1. Архитектурный аудит (As-Is vs To-Be)

### 1.1. Почему In-Process `ModuleHost` + `--module <id>`, а не отдельные ОС-процессы

Идея «отделить модули от фундамента, чтобы разрабатывать и перезапускать их независимо от оболочки» для DuckDock имеет два пути:

1. **Out-of-process (отдельные процессы + IPC + встраивание `HWND`):**
   - _Плюсы:_ полная изоляция падений (`Ring 0`, `PyCaw` COM, `WebEngine`) и чистый интерпретатор на каждый модуль.
   - _Критические риски для DuckDock:_ встраивание чужих `HWND` через `SetParent` / `QWidget.createWindowContainer` на Windows ломает `WS_EX_NOACTIVATE`, маршрутизацию `WM_TOUCH` (`TouchCursorFilter`), работу прозрачного `DimmerOverlay` поверх дочерних окон и `Per-Monitor DPI Awareness V2`. Кроме того, `EventBus` придётся переписывать на IPC-сериализацию, а `HomeView` / `DashboardView` потеряют возможность легко компоновать виджеты.
2. **In-Process `ModuleHost` + `--module <id>` + управляемый Dev Hot-Reload (выбранный путь):**
   - _Плюсы:_ 0 накладных расходов IPC, полная сохранность Stealth Focus, тача, диммера и DPI; позволяет запускать один модуль изолированно за долю секунды (`python main.py --module <id>`) без старта `MainWindow`, `WebEngine` и лишних сервисов, а для pure-Python UI/логики — перезагружать модуль в рантайме.
   - _Точечная изоляция:_ в отдельные процессы выносятся только внешние приложения через уже существующий `WindowManager` + `ProcessWatcher` (и при необходимости тяжёлые системные демоны вроде сборщика `Ring 0`).

### 1.2. Текущий баланс кодовой базы (наблюдения по коду `v0.7.5`)

| Слой / Узел                                     | Что уже отлично                                                                                                                                              | Где есть перекос / техдолг                                                                                                                                                                                                                  |
| :---------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **`modules/*`**                                 | **0 перекрёстных импортов** между модулями и **0 импортов вверх в `ui/`** (Sibling Isolation соблюдена на 100%).                                             | Модули не имеют единого декларативного контракта жизненного цикла (`mount` / `unmount` / `create_view` / `create_settings_tab`) и провайдера сервисов.                                                                                      |
| **`core/`**                                     | Win32-примитивы (`dpi.py`, `focus_guardian.py`, `mouse_barrier.py`, `window_manager.py`), `theme.py` и `module_registry.py` (368 строк) отлично изолированы. | В `core/` остаётся 16 legacy-шимов (`core/audio_manager.py`, `core/hardware_monitor.py`, `core/deck/*` и др.), которые импортируют `modules.*` ради обратной совместимости.                                                                 |
| **`core/event_bus.py`**                         | Слабая связанность между модулями без прямых импортов.                                                                                                       | Один плоский `EventBus` (~40 сигналов) без группировки/реестра контрактов.                                                                                                                                                                  |
| **`ui/main_window.py`**                         | Надёжная оркестрация Win32-хуков, мониторов и `_cleanup()`.                                                                                                  | **1052 строки**: вручную импортирует все `modules.*`, жёстко создаёт страницы `0..6` в `_init_ui()`, вручную регистрирует вкладки настроек (включая проброс `page_audio.audio_manager` в `DeckSettingsTab`) и вручную вызывает `cleanup()`. |
| **`ui/dashboard_view.py` и `ui/music_view.py`** | Богатая функциональность DuckMain (Now Playing, Quick Deck, Telemetry/Peripherals).                                                                          | `ui/dashboard_view.py` вырос до **1769 строк** и напрямую импортирует `modules.deck.*`; `ui/music_view.py` (**511 строк**) по сути является view-модулем `modules/media`, но лежит в оболочке `ui/`.                                        |

---

## 2. Матрица ответственности (RACI)

| Релиз / Этап                                                                            | Ответственный (R)                              | Тесты и Качество (C) | Аудит (A)      | Документация и Релиз                    |
| :-------------------------------------------------------------------------------------- | :--------------------------------------------- | :------------------- | :------------- | :-------------------------------------- |
| **Релиз 1 (Этапы 1–2):** `ModuleHost` + `modules/bootstrap.py` + разгрузка `MainWindow` | `@fullstack-builder`                           | `@qa-engineer`       | `@code-review` | `@write-master` → `@git-release-master` |
| **Релиз 2 (Этап 3):** CLI `--module <id>` и управляемый Dev Hot-Reload                  | `@fullstack-builder`                           | `@qa-engineer`       | `@code-review` | `@write-master` → `@git-release-master` |
| **Релиз 3 (Этап 4):** Перенос `MusicView` и декомпозиция `DashboardView`                | `@fullstack-builder` + `@frontend-ui-designer` | `@qa-engineer`       | `@code-review` | `@write-master` → `@git-release-master` |
| **Релиз 4 (Этап 5):** Очистка legacy-шимов `core/` и систематизация `EventBus`          | `@fullstack-builder`                           | `@qa-engineer`       | `@code-review` | `@write-master` → `@git-release-master` |

---

## 3. План релизов и шагов (Actionable Roadmap)

---

### РЕЛИЗ 1 — Фундамент: `ModulePlugin`, `ModuleHost` и разгрузка `MainWindow`

> **Статус:** ✅ Выполнен (`v0.7.6`, 2026-12-06 — `732 passed`, `6` новых тестов `tests/core/test_module_host.py`, `ruff check .` = 0).

**Цель релиза:** превратить `ModuleHost` в единый контейнер жизненного цикла модулей, убрать прямую сборку модулей из `ui/main_window.py` и отделить сервисы (например, `audio_manager`) от UI-представлений через `ModuleContext`.

#### Этап 1. Контракт модуля (`ModulePlugin`) и `ModuleHost` в `core/`

1. Создать `core/module_host.py`:
   - Определить `ModuleContext` (доступ к `AppConfig`, `bus`, реестру сервисов/провайдеров уровня оболочки без импорта `ui/` и `modules/`) и контракт `ModulePlugin` / `ModuleFactorySpec` (`view_factory`, `settings_tab_factory`, `service_factory`, флаг `supports_hot_reload`, флаг `lazy_mount`).
   - Реализовать класс `ModuleHost`: регистрация плагинов по `module_id`, создание/получение сервисов и view (`mount_view`), регистрация вкладок настроек, централизованный `unmount(module_id)` и `cleanup_all()`.
   - Гарантировать, что любой монтируемый view проходит проверку `Qt.NoFocus` (инвариант Stealth Focus).
2. Связать `ModuleHost` с `core/module_registry.py` без нарушения Dependency Rule и с сохранением обратной совместимости `ModuleDescriptor`.
3. Написать unit-тесты в `tests/core/test_module_host.py` (`mount -> unmount -> cleanup_all`, защита от дублей, проверка `Qt.NoFocus`, передача сервисов через `ModuleContext`).

#### Этап 2. `modules/bootstrap.py` и перевод `ui/main_window.py` на `ModuleHost`

1. Создать `modules/bootstrap.py` (строго в слое `modules/`, **не** в `core/`, чтобы соблюсти `ui -> modules -> core`):
   - Вынести сюда регистрацию всех встроенных модулей (`youtube`, `youtube_music`, `twitch`, `telemetry`, `deck`, `audio`, `peripherals`, `duckmain`) и их сервисов/вкладок настроек.
   - Отделить получение `audio_manager` / `audio_devices_provider` от `AudioMixerView`, чтобы `DeckSettingsTab` получал провайдер через `ModuleContext`, а не через `self.page_audio`.
2. Перевести `MainWindow._init_ui()` и `_cleanup()` на `ModuleHost` (`mount_view` + `cleanup_all()`), убрав прямые импорты конкретных `modules.*` view и `settings_tab` из `ui/main_window.py`.
3. Сохранить **eager mount по умолчанию** (все активные страницы `SIDEBAR_MODULES` монтируются при старте для мгновенного отклика на тачскрине и 100% совместимости тестов), добавив опциональную поддержку `lazy_mount=True` в `ModuleHost` для будущих тяжёлых модулей.

```text
#### Запуск Релиза 1 (Этапы 1–2):
@fullstack-builder реализуй Релиз 1 (Этапы 1–2) из .md/module_fix.md:
1. Создай core/module_host.py (ModuleContext, ModulePlugin/ModuleFactorySpec, ModuleHost с mount_view, unmount, cleanup_all, проверкой Qt.NoFocus и поддержкой lazy_mount).
2. Создай modules/bootstrap.py для регистрации всех встроенных модулей и их сервисов/вкладок настроек (без импорта ui/).
3. Переведи ui/main_window.py (_init_ui, _cleanup, регистрация SettingsCenterManager) на ModuleHost, убрав прямые импорты конкретных view и settings_tab из MainWindow. Сохрани eager mount по умолчанию.

#### Тестирование и Pre-Flight проверка Релиза 1:
@qa-engineer напиши и прогони unit/integration-тесты в tests/core/test_module_host.py (жизненный цикл, Qt.NoFocus, изоляция сервисов, совместимость MainWindow), а также полный pytest tests/ и ruff check ..
@code-review проведи аудит Релиза 1:
Проверь соблюдение Dependency Rule (core/ не импортирует ui/ и modules/; bootstrap лежит в modules/), отсутствие поломки связи DeckSettingsTab <-> audio_manager и чистоту cleanup_all().

#### Документация и Release DoD (Релиз 1):
@write-master обнови .md/backend.md (контракты ModuleHost, ModuleContext, modules/bootstrap.py), .md/changelog.md, актуализируй статус Релиза 1 в .md/module_fix.md и обнови память Serena / Memory Bank.
@git-release-master проверь pytest tests/, tests/core/test_i18n_linter.py, ruff check ., обнови версию в pyproject.toml и подготовь коммит Релиза 1.
```

---

### РЕЛИЗ 2 — Dev Experience: Изолированный раннер `--module <id>` и управляемый Dev Hot-Reload

> **Статус:** ✅ Выполнен (`v0.7.7`, 2026-12-06 — `739 passed`, `7` новых тестов `tests/core/test_module_hot_reload.py`, `ruff check .` = 0).

**Цель релиза:** ускорить разработку и отладку модулей в 5–10 раз за счёт изолированного запуска одного модуля и безопасного горячего перезапуска pure-Python модулей.

#### Этап 3. `--module <id>` и `ModuleHost.reload_module()`

1. **Изолированный запуск `python main.py --module <module_id>` (основной dev-инструмент):**
   - По аналогии с `--editor` запускать облегчённое dev-окно (`944×600` или `1024×600` с `Qt.NoFocus` и темой приложения), которое монтирует только выбранный `module_id` через `ModuleHost` + `modules/bootstrap.py` и имеет кнопку быстрого релоада.
2. **Управляемый `ModuleHost.reload_module(module_id: str) -> bool`:**
   - Синхронный вызов `cleanup()` и остановка таймеров/воркеров у текущего view/сервиса модуля, закрытие/инвалидация открытой вкладки настроек этого модуля.
   - Удаление старого виджета из `QStackedWidget` (`removeWidget` + `deleteLater()`).
   - Очистка кэша `sys.modules` только для подмодулей `modules.<pkg>.*` с защитой ядра (`core/`), `EventBus` и неперезагружаемых нативных/синглтонных подсистем (`QtWebEngine` профиль в `media`, `Ring 0` драйвер в `telemetry` — для них `supports_hot_reload=False` с понятным сообщением в UI/логах).
   - Повторный импорт, монтирование на прежнее место в `workspace`, вызов `retranslate_ui()` и применение текущей темы.
3. **Dev-триггер в UI:**
   - Добавить в `ui/showcase_view.py` (секция dev-диагностики) кнопку перезагрузки выбранного модуля с обязательной двуязычной локализацией (`locales/ru.json`, `locales/en.json` через `t()`) и `Qt.NoFocus`.
4. **Тесты:** `tests/core/test_module_hot_reload.py` (отсутствие дублей подписок `EventBus`, корректное удаление старого виджета, блокировка релоада для `supports_hot_reload=False`).

```text
#### Запуск Релиза 2 (Этап 3):
@fullstack-builder реализуй Релиз 2 (Этап 3) из .md/module_fix.md:
1. Добавь в main.py CLI-флаг --module <module_id> для изолированного запуска одного модуля.
2. Реализуй ModuleHost.reload_module(module_id) с синхронным cleanup(), защитой core/ и неперезагружаемых подсистем (supports_hot_reload=False), очисткой sys.modules для modules.<pkg>.* и повторным монтированием.
3. Добавь dev-контрол перезагрузки модуля в ui/showcase_view.py с локализацией в locales/ru.json и locales/en.json и Qt.NoFocus.

#### Тестирование и Pre-Flight проверка Релиза 2:
@qa-engineer напиши tests/core/test_module_hot_reload.py и проверь pytest tests/, tests/core/test_i18n_linter.py и ruff check ..
@code-review проведи аудит Релиза 2:
Проверь отсутствие утечек сигналов EventBus/таймеров при повторных reload_module(), соблюдение Localization-First и сохранность Stealth Focus в dev-окне.

#### Документация и Release DoD (Релиз 2):
@write-master обнови README.md (раздел dev-запуска --module <id>), .md/backend.md, .md/changelog.md и память Serena / Memory Bank.
@git-release-master проверь все тесты/линтеры, обнови версию в pyproject.toml и подготовь коммит Релиза 2.
```

---

### РЕЛИЗ 3 — Декомпозиция «толстого» слоя `ui/` (`MusicView` и `DashboardView`)

> **Статус:** ✅ Выполнен (`v0.7.8`, 2026-12-06 — `742 passed`, `ruff check .` = 0).

**Цель релиза:** разгрузить оболочку `ui/`, убрав из неё бизнес-логику медиа и прямой импорт `modules.deck.*` внутри `DashboardView`.

#### Этап 4. Перенос `MusicView` и разделение `DashboardView`

1. **Перенос `MusicView`:**
   - Перенести логику и представление `ui/music_view.py` (511 строк) в `modules/media/music_view.py`.
   - В `ui/music_view.py` оставить тонкий re-export shim для совместимости существующих импортов и тестов до финальной очистки.
2. **Декомпозиция `ui/dashboard_view.py` (1769 строк):**
   - Вынести карточки `NowPlayingCard`, `QuickDeckCard`, `TelemetryPeripheralsCard` и вспомогательные стили/форматирование в пакет `ui/dashboard/`.
   - Убрать прямые импорты `from modules.deck.action_dispatcher import ...` и `from modules.deck.models import ...` из `ui/dashboard_view.py`, заменив вызов макросов на события `EventBus` (например, `deck_action_requested`) или провайдер из `ModuleContext`.
   - Оставить в `DashboardView` только компоновку (Split View 55% / 45%), свайп-навигацию, тему и `cleanup()`.

```text
#### Запуск Релиза 3 (Этап 4):
@fullstack-builder реализуй Релиз 3 (Этап 4) из .md/module_fix.md:
1. Перенеси MusicView в modules/media/music_view.py, оставив совместимый re-export shim в ui/music_view.py.
2. Разбей ui/dashboard_view.py на модули в ui/dashboard/ (карточки и утилиты), убери прямые импорты modules.deck.* из ui/dashboard_view.py, переведя взаимодействие на EventBus/ModuleContext.

#### Тестирование и Pre-Flight проверка Релиза 3:
@qa-engineer проверь тесты DashboardView, MusicView, i18n_linter и полный pytest tests/.
@code-review проведи аудит Релиза 3:
Проверь отсутствие регрессий в Dual-Theme (Obsidian / DuckMain), работе свайпов, retranslate_ui() и cleanup().

#### Документация и Release DoD (Релиз 3):
@write-master обнови скриншоты при необходимости, .md/backend.md, .md/changelog.md и память Serena / Memory Bank.
@git-release-master проверь все тесты/линтеры, обнови версию в pyproject.toml и подготовь коммит Релиза 3.
```

---

### РЕЛИЗ 4 — Чистое ядро: удаление legacy-шимов в `core/` и систематизация `EventBus`

> **Статус:** ✅ Выполнен (`v0.7.9`, 2026-12-06 — `744 passed`, `test_i18n_linter.py` = 6/6, `ruff check .` = 0).

**Цель релиза:** устранить последние обратные ссылки из `core/` в `modules/` и сделать шину событий прозрачной для дальнейшего масштабирования.

#### Этап 5. Очистка `core/` и структурирование `EventBus`

1. Найти все оставшиеся использования legacy-шимов (`core/audio_manager.py`, `core/hardware_monitor.py`, `core/aida_reader.py`, `core/telemetry_*.py`, `core/web_*.py`, `core/deck/*`) в кодовой базе и `tests/`.
2. Перевести найденные импорты на прямые пути `modules.*`, после чего удалить устаревшие шимы из `core/`.
3. Структурировать `core/event_bus.py`: сгруппировать сигналы по доменам, добавить комментарии контрактов (источник → подписчики) и легковесный dev-трекер подписок для диагностики утечек при `unmount` / `reload_module`.

```text
#### Запуск Релиза 4 (Этап 5):
@fullstack-builder реализуй Релиз 4 (Этап 5) из .md/module_fix.md:
1. Переведи все импорты с legacy-шимов в core/ на актуальные пути в modules/ и удали шимы из core/.
2. Убедись, что ни один файл в core/ не содержит импортов из ui/ или modules/.
3. Структурируй сигналы в core/event_bus.py по доменам и добавь диагностический трекер подписок.

#### Тестирование и Pre-Flight проверка Релиза 4:
@qa-engineer прогони pytest tests/, tests/core/test_i18n_linter.py и ruff check ..
@code-review проведи аудит Релиза 4:
Подтверди 100% соблюдение The Dependency Rule (ui -> modules -> core) без исключений.

#### Документация и Release DoD (Релиз 4):
@write-master обнови .md/backend.md (финальная диаграмма зависимостей и карта EventBus), .md/changelog.md, перенеси завершённый module_fix.md в .md/.archive/ и обнови Serena / Memory Bank.
@git-release-master выполни финальный прогон всех проверок, обнови версию в pyproject.toml и подготовь релизный коммит.
```

---

## 4. Итоговый чеклист приёмки (Verification Checklist)

- [x] `core/module_host.py` реализует единый контракт `ModulePlugin` / `ModuleHost` (`mount_view`, `unmount`, `reload_module`, `cleanup_all`). _(Релиз 1–2: ✅ выполнено)_
- [x] `modules/bootstrap.py` регистрирует встроенные модули без нарушения Dependency Rule (`core/` не импортирует `modules/` и `ui/`).
- [x] `ui/main_window.py` больше не содержит прямых импортов view/settings-табов конкретных модулей и делегирует жизненный цикл `ModuleHost`.
- [x] Работает изолированный запуск модуля через `python main.py --module <id>`.
- [x] Работает управляемый Dev Hot-Reload (`reload_module`) без утечек сигналов `EventBus`, таймеров и потоков, и без потери `WS_EX_NOACTIVATE` / `Qt.NoFocus`.
- [x] `MusicView` перенесён в `modules/media/`, а `ui/dashboard_view.py` декомпозирован в `ui/dashboard/` и не импортирует напрямую `modules.deck.*`.
- [x] В `core/` удалены legacy-шимы, импортировавшие `modules.*`; правило зависимостей `ui -> modules -> core` соблюдается на 100%.
- [x] `pytest tests/` — 100% `PASS` (`744 passed`).
- [x] `pytest tests/core/test_i18n_linter.py` — 100% `PASS` (паритет `locales/ru.json` и `locales/en.json`, отсутствие хардкода строк в UI).
- [x] `ruff check .` — 0 ошибок.
- [x] Обновлены `README.md`, `.md/backend.md`, `.md/changelog.md`, память Serena (`architecture`) и Memory Bank (`activeContext.md`, `progress.md`).
