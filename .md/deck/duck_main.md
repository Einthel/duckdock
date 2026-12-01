# План рефакторинга: Переименование CarPlay / DockPlay → DuckMain

> **Статус:** Готов к исполнению  
> **Цель:** Полная очистка кодовой базы от остатков `CarPlay` / `carplay` и `DockPlay` / `dockplay`, унификация оболочки под именем **`DuckMain`** (`duckmain`) и освобождение имени `DuckPlay` для будущего модуля.

---

## 1. Карта затронутых компонентов

| Слой | Текущие сущности и файлы | Целевое состояние (`DuckMain`) |
| :--- | :--- | :--- |
| **Конфиг и схема** | `core/config_schema.py` (`DockPlayConfig`, `dockplay`, `ui_shell_mode="carplay"`, `ui_theme="carplay"`), `config.json` | `DuckMainConfig`, `duckmain`, `"duckmain"` + **автомиграция** старых `config.json` |
| **Реестр и шина** | `core/module_registry.py` (`module_id="dockplay"`), `core/event_bus.py` | `module_id="duckmain"`, `settings_tab_id="duckmain"` |
| **Тема и QSS** | `core/theme.py` (`THEME_CARPLAY`, `name="carplay"`, `#carplay_dock`, `#carplay_home_view`) | `THEME_DUCKMAIN`, `name="duckmain"`, `#duckmain_dock`, `#duckmain_home_view` |
| **UI оболочка** | `ui/carplay_dock.py`, `ui/home_view.py`, `ui/dashboard_view.py`, `ui/control_popover.py`, `ui/main_window.py` | `ui/duckmain_dock.py` (`DuckMainDock`), очистка `main_window.py` (59 вхождений) и вьюх |
| **Настройки** | `modules/settings/center/dockplay_tab.py`, `modules/settings/center/general_tab.py`, `modules/settings/center/manager.py` | `duckmain_tab.py` (`DuckMainSettingsTab`), сохранение секции `duckmain` в `GeneralSettingsTab` |
| **Локализация** | `locales/ru.json`, `locales/en.json` (`carplay.*`, `*.dockplay.*`) | Пространства `duckmain.*` и `settings.center.duckmain.*` (100% паритет) |
| **Тесты** | `test_carplay_dock.py`, `test_dockplay_settings_tab.py`, `test_config.py`, `test_theme.py`, `test_home_view.py`, `test_dashboard_view.py`, `test_general_settings_tab.py`, `test_main_window.py` | Переименование файлов и обновление фикстур + тесты миграции старого конфига |

---

## 2. Матрица ответственности (RACI)

* **Этапы 1–4 (Реализация и тесты):** `@fullstack-builder` (Responsible), `@code-review` (Pre-Flight Audit).
* **Этап 5 (Поиск регрессий / хвостов при сбоях):** `@bug-hunter`.
* **Этап 6 (Финализация, DoD, коммит/релиз):** `@git-release-master`.

---

## 3. Риски и меры защиты

1. **Потеря пользовательского `config.json` (Критический риск).**
   * *Причина:* в `load_config()` (`core/config_schema.py`) при `ValidationError` срабатывает `except Exception`, и конфиг молча сбрасывается в дефолтный `AppConfig()`.
   * *Митигация:* добавить в `AppConfig` `@model_validator(mode="before")`, который до валидации переносит `dockplay` → `duckmain`, а значения `"carplay"` в `ui_shell_mode` и `ui_theme` прозрачно заменяет на `"duckmain"`.
2. **Рассинхрон QSS-селекторов и `objectName` (Визуальный риск).**
   * *Причина:* стили дока и рабочего стола в `core/theme.py` привязаны к `#carplay_dock` и `#carplay_home_view`.
   * *Митигация:* обновлять `setObjectName(...)` и QSS-шаблоны в одном атомарном шаге и проверять в UI-тестах.
3. **Затирание секции `duckmain` при сохранении общих настроек (Lost Update).**
   * *Причина:* в `modules/settings/center/general_tab.py` явно пробрасывается `dockplay=base.dockplay`.
   * *Митигация:* обновить на `duckmain=base.duckmain` и проверить в `test_general_settings_tab.py`.
4. **Падение `test_i18n_linter.py` (Контрактный риск).**
   * *Причина:* строгий паритет ключей `ru.json` / `en.json` и запрет хардкода строк в UI.
   * *Митигация:* переносить ключи симметрично в обоих словарях и прогонять линтер локализации.

---

## 4. Пошаговый план реализации (Actionable Roadmap)

### Этап 1. Ядро: схема конфигурации, реестр, шина и тема
- [ ] **1.1.** В `core/config_schema.py`:
  - Переименовать `DockPlayConfig` → `DuckMainConfig`, поле `AppConfig.dockplay` → `AppConfig.duckmain`, обновить `__all__`.
  - В `AppConfig.ui_shell_mode` и `AppConfig.ui_theme` заменить `"carplay"` → `"duckmain"`.
  - Добавить `@model_validator(mode="before")` для обратной совместимости старых `config.json` (`dockplay` → `duckmain`, `"carplay"` → `"duckmain"`).
  - Обновить `config.json`.
- [ ] **1.2.** В `core/module_registry.py` и `core/event_bus.py`:
  - Заменить `module_id="dockplay"`, `settings_tab_id="dockplay"` и ключи на `"duckmain"`; обновить `SETTINGS_TAB_ORDER` и комментарии сигналов.
- [ ] **1.3.** В `core/theme.py`:
  - Переименовать `THEME_CARPLAY` → `THEME_DUCKMAIN` (`name="duckmain"`), ключ в `THEMES`, `#carplay_dock` → `#duckmain_dock`, `#carplay_home_view` → `#duckmain_home_view`, обновить `get_theme()` и docstrings.

```text
#### Запуск шагов 1.1–1.3:
@fullstack-builder реализуй этап 1 из .md/deck/duck_main.md:
1. В core/config_schema.py переименуй DockPlayConfig -> DuckMainConfig, dockplay -> duckmain, ui_shell_mode/ui_theme 'carplay' -> 'duckmain' и добавь @model_validator(mode="before") для миграции старых ключей (dockplay -> duckmain, carplay -> duckmain). Обнови config.json.
2. В core/module_registry.py и core/event_bus.py переведи dockplay/carplay на duckmain.
3. В core/theme.py замени THEME_CARPLAY -> THEME_DUCKMAIN, name="duckmain", QSS-селекторы #carplay_dock -> #duckmain_dock и #carplay_home_view -> #duckmain_home_view.

#### Pre-Flight проверка:
@code-review проведи аудит реализации этапа 1:
Проверь обратную совместимость старого config.json через model_validator, отсутствие циклических импортов и сохранность всех контрактов core/.
```

---

### Этап 2. Локализация (`locales/ru.json`, `locales/en.json`)
- [ ] **2.1.** Перенести ключи `carplay.*` → `duckmain.*` (`duckmain.dock.*`, `duckmain.home.*`, `duckmain.dashboard.*`, `duckmain.popover.*`).
- [ ] **2.2.** Перенести ключи настроек: `settings.center.tabs.dockplay` → `settings.center.tabs.duckmain` (`"DuckMain (Оболочка и окна)"` / `"DuckMain (Shell & Apps)"`), `settings.center.dockplay.*` → `settings.center.duckmain.*`, `shell_mode_carplay` → `shell_mode_duckmain`, `ui_theme_carplay` → `ui_theme_duckmain`.
- [ ] **2.3.** Очистить упоминания `CarPlay` / `DockPlay` в текстах подсказок и заголовков обоих словарей с сохранением 100% паритета ключей и аргументов `{...}`.

```text
#### Запуск шагов 2.1–2.3:
@fullstack-builder реализуй этап 2 из .md/deck/duck_main.md:
1. В locales/ru.json и locales/en.json переименуй пространства ключей carplay.* -> duckmain.* и settings.center.dockplay.* -> settings.center.duckmain.*, а также ключи вкладки и селекторов (tabs.duckmain, shell_mode_duckmain, ui_theme_duckmain).
2. Замени видимые пользователю упоминания CarPlay/DockPlay на DuckMain.
3. Убедись, что tests/core/test_i18n_linter.py проходит без ошибок.

#### Pre-Flight проверка:
@code-review проведи аудит реализации этапа 2:
Проверь 100% паритет ключей RU/EN и консистентность переменных интерполяции.
```

---

### Этап 3. UI-оболочка и Центр настроек
- [ ] **3.1.** Перенести `ui/carplay_dock.py` → `ui/duckmain_dock.py`, переименовать `CarPlayDock` → `DuckMainDock`, задать `setObjectName("duckmain_dock")`, обновить ключи `t("duckmain.dock.*")`. Удалить `ui/carplay_dock.py`.
- [ ] **3.2.** В `ui/home_view.py`, `ui/dashboard_view.py`, `ui/control_popover.py`:
  - Заменить `objectName` (`duckmain_home_view`), проверку `theme_name == "duckmain"` и все ключи `t("duckmain.*")`.
- [ ] **3.3.** В `ui/main_window.py`:
  - Заменить `self.carplay_dock` → `self.duckmain_dock`, `_on_carplay_status_clicked` → `_on_duckmain_status_clicked`, `_apply_dockplay_config` → `_apply_duckmain_config`, `self.config.dockplay` → `self.config.duckmain`, проверки `"duckmain"`, регистрацию вкладки `"duckmain"`.
- [ ] **3.4.** В `modules/settings/center/`:
  - Перенести `modules/settings/center/dockplay_tab.py` → `modules/settings/center/duckmain_tab.py` (`DuckMainSettingsTab`). Удалить `dockplay_tab.py`.
  - Обновить `modules/settings/center/general_tab.py` (`duckmain=base.duckmain`) и `modules/settings/center/manager.py` (`"duckmain"`, `DuckMainSettingsTab`).

```text
#### Запуск шагов 3.1–3.4:
@fullstack-builder реализуй этап 3 из .md/deck/duck_main.md:
1. Перенеси ui/carplay_dock.py -> ui/duckmain_dock.py (класс DuckMainDock, objectName="duckmain_dock") и обнови ui/home_view.py, ui/dashboard_view.py, ui/control_popover.py, ui/main_window.py на DuckMain и ключи duckmain.*.
2. Перенеси modules/settings/center/dockplay_tab.py -> duckmain_tab.py (DuckMainSettingsTab) и обнови modules/settings/center/general_tab.py и manager.py.
3. Удали устаревшие файлы ui/carplay_dock.py и modules/settings/center/dockplay_tab.py после обновления всех импортов.

#### Pre-Flight проверка:
@code-review проведи аудит реализации этапа 3:
Проверь инварианты Qt.NoFocus, отсутствие хардкода строк в UI, сохранность секции duckmain при сохранении из GeneralSettingsTab и отсутствие утечек сигналов.
```

---

### Этап 4. Актуализация тестов и проверка хвостов
- [ ] **4.1.** Переименовать тестовые файлы:
  - `tests/ui/test_carplay_dock.py` → `tests/ui/test_duckmain_dock.py`
  - `tests/ui/test_dockplay_settings_tab.py` → `tests/ui/test_duckmain_settings_tab.py`
- [ ] **4.2.** Обновить оставшиеся тесты (`test_config.py`, `test_theme.py`, `test_dashboard_view.py`, `test_general_settings_tab.py`, `test_home_view.py`, `test_main_window.py`).
- [ ] **4.3.** Добавить в `tests/core/test_config.py` тест обратной совместимости для старого `config.json` (`"ui_shell_mode": "carplay"`, `"ui_theme": "carplay"`, `"dockplay": {...}`).
- [ ] **4.4.** Выполнить глобальный поиск по `carplay|dockplay` во всём репозитории — убедиться, что не осталось ни одного неучтённого хвоста.
- [ ] **4.5.** Запустить полный прогон `pytest tests/` и `ruff check .` (включая `tests/core/test_i18n_linter.py`).

```text
#### Запуск шагов 4.1–4.5:
@fullstack-builder реализуй этап 4 из .md/deck/duck_main.md:
1. Переименуй test_carplay_dock.py и test_dockplay_settings_tab.py, обнови все 8 затронутых тестовых файлов под DuckMain.
2. Добавь в tests/core/test_config.py тест обратной совместимости для старого config.json с ключами carplay/dockplay.
3. Проверь поиском по коду отсутствие остатков carplay/dockplay и прогони pytest tests/ и ruff check . (включая tests/core/test_i18n_linter.py).

#### Pre-Flight проверка:
@code-review проведи финальный аудит диффа:
Проверь 100% PASS всех тестов, 0 ошибок ruff и 0 хвостов carplay/dockplay.
```

---

### Этап 5. Документация и Release DoD
- [ ] **5.1.** Обновить `.md/backend.md` и `.md/changelog.md` (согласно `GEMINI.md`, раздел 4).
- [ ] **5.2.** Синхронизировать память проекта (MCP Serena `architecture` и Memory Bank `activeContext.md`, `progress.md`).
- [ ] **5.3.** Оформить коммит по стандарту Conventional Commits (`refactor(shell): rename CarPlay/DockPlay module to DuckMain`).

```text
#### Запуск шагов 5.1–5.3:
@git-release-master выполни этап 5 из .md/deck/duck_main.md:
1. Обнови .md/backend.md и .md/changelog.md.
2. Актуализируй слепок архитектуры в Serena и файлы activeContext.md / progress.md в Memory Bank.
3. Проверь готовность ветки и подготовь коммит.
```
