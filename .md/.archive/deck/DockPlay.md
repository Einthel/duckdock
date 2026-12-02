# DockPlay (CarPlay Shell) — План доработок UI и настроек

> **Статус:** Утверждённый Actionable Roadmap (расширен по результатам архитектурного аудита)  
> **Дата:** 2026-11-30  
> **Целевое разрешение:** `1024×600` (7" Secondary Touchscreen iGPU) + `SettingsCenterWindow` на Primary 27"  
> **Архитектурные инварианты:** `WS_EX_NOACTIVATE`, `Qt.NoFocus`, `TOUCH_MIN_SIZE >= 44 px`, `Localization-First (RU/EN)`, `Anti Lost-Update`.

---

## 1. Диагностика текущих проблем и аудит связей

### Выявленные дефекты
1. **Не нажимаются кнопки в меню «Быстрые настройки» (`ui/control_popover.py`):**
   - В `ControlPopover.eventFilter` (строки 197–203) установлен глобальный фильтр `qapp.installEventFilter(self)` на `QEvent.MouseButtonPress` и `QEvent.TouchBegin`.
   - При клике или тапе по кнопке внутри шторки Qt сначала доставляет событие нативному `QWindow` (`QWidgetWindow`), у которого `isinstance(obj, QWidget) == False`.
   - Ветка `if isinstance(obj, QWidget):` не срабатывает, и фильтр мгновенно вызывает `self.hide_popover()` **до** того, как событие дойдёт до `QPushButton`.

2. **«Прыгающие» иконки в левом доке (`ui/carplay_dock.py`):**
   - Метод `CarPlayDock.push_mru()` (строки 238–251) при переключении на уже присутствующее в `_mru_apps` приложение делает `remove(app_id)` + `insert(0, app_id)`.
   - Требуемое поведение: иконки остаются на своих местах в порядке запуска (или закрепления), а при переключении меняется только подсветка активного слота (`[active="true"]`).

3. **Мелкие тач-зоны левого дока, часы и индикаторы (`80 px` → `104 px`):**
   - Текущая ширина дока `80 px`: кнопки `56×56 px`, статус-бар `64×68 px`, часы `15px`, индикаторы `11px` (`core/theme.py` → `build_dock_qss`).
   - Целевая геометрия при ширине дока **`104 px`** и рабочей области **`920 px`**:
     - Потеря ширины рабочей зоны: всего `24 px` (`944 → 920 px`).
     - Кнопки MRU и Home: **`76×72 px`** (площадь касания увеличивается почти в **1.9×**).
     - Статус-бар сверху: **`88×86 px`**, часы `21px` (`font-weight: 700`), индикаторы громкости/батареи/замка `16px`.
     - По вертикали (`600 px`): `10 + 86 (status) + 4×72 + 3×8 (MRU) + 72 (home) + 10 = 490 px` — ~110 px запаса под спейсеры.

4. **Отсутствие выделенной вкладки настроек `DockPlay`:**
   - Параметры оболочки (`ui_shell_mode`, `ui_theme`) и таблица приложений `TrackedAppConfig` (`tbl_tracked`) сейчас находятся в `GeneralSettingsTab` (`modules/settings/center/general_tab.py`).
   - Требуется вынести управление оболочкой, окнами и приложениями в отдельную 7-ю вкладку **`DockPlay`** в `SettingsCenterWindow` через `core/module_registry.py`.

### Критические связи кодовой базы (результаты аудита)
1. **Математика тайлов в `DeckGrid` (`944 px` → `920 px`):**
   - В `modules/deck/widgets/deck_button.py` (строка 54) зашита ширина тайла `tile_width = 174`. При `5 × 174 + 4 × 12 + 24 = 942 px` тайлы **переполняют `920 px` на `22 px`**.
   - Необходимо параметризовать `tile_width` от `workspace_width` (для `920 px`: отступы `10 px`, промежутки `10 px`, тайлы `170×168 px` → `10 + 5×170 + 4×10 + 10 = 910 px <= 920 px`).
   - В `modules/deck/widgets/interactive_panel.py` (строка 43) уже задано `920×216 px` (`280 + 360 + 280`), а в `modules/deck/widgets/header_bar.py` (строка 30) — `setFixedWidth(944)`.
2. **Синхронизация ширины `left_dock_stack` (`SidebarDock` + `CarPlayDock`):**
   - В `ui/main_window.py` (строка 175) `left_dock_stack.setFixedWidth(80)` оборачивает и `SidebarDock` (`ui/sidebar.py:126`), и `CarPlayDock` (`ui/carplay_dock.py:44`).
   - `MainWindow` обязан синхронно обновлять ширину `left_dock_stack`, `workspace_host`, `workspace`, `ControlPopover` (`dock_width + 8`), `reposition_to_subscreen()` и `_tile_and_show_app()`.
3. **Координаты `QTouchEvent` в Qt6 (`ControlPopover.eventFilter`):**
   - У `QMouseEvent` координаты берутся через `event.globalPosition().toPoint()`, а у `QTouchEvent` — через `event.points()[0].globalPosition().toPoint()`. Для не-`QWidget` объектов (`QWindow`) необходимо возвращать `False`.
4. **Отдельный LRU-трекер и закреплённые слоты (`CarPlayDock`):**
   - Для вытеснения самого старого неактивного и незакреплённого слота на его текущем индексе требуется отдельный список порядка использования (`_mru_order`) и поддержка `_pinned_apps`.
5. **Миграция тестов и «живые» флаги (`GeneralSettingsTab` → `DockPlaySettingsTab`):**
   - `tests/ui/test_general_settings_tab.py` проверяет `tbl_tracked`, `cmb_shell_mode`, `cmb_ui_theme` на `GeneralSettingsTab` — при переносе тесты нужно перенести в `test_dockplay_settings_tab.py`, а в `GeneralSettingsTab.build_config()` сохранять `base.ui_shell_mode`, `base.ui_theme`, `base.tracked_apps`, `base.dockplay` (Anti Lost-Update).
   - Поля `auto_hide_inactive_windows`, `strip_window_decorations` (`DockPlayConfig`) и `launch_on_click` (`TrackedAppConfig`) должны быть подключены в `MainWindow`.

---

## 2. Поэтапный план реализации (Actionable Roadmap)

### Этап 1. Исправление `ControlPopover` и порядка иконок в `CarPlayDock`

**Затрагиваемые файлы:**
- `ui/control_popover.py`
- `ui/carplay_dock.py`
- `tests/ui/test_carplay_dock.py`

**Подшаги:**
- **1.1. Фикс `ControlPopover.eventFilter` (`ui/control_popover.py`):**
  - Игнорировать события, пришедшие не на `QWidget` (`if not isinstance(obj, QWidget): return False`), чтобы `QWidgetWindow` не закрывал шторку до доставки клика кнопке.
  - Извлекать глобальную позицию нажатия (`event.globalPosition().toPoint()` для `QMouseEvent`, `event.points()[0].globalPosition().toPoint()` для `QTouchEvent`).
  - Проверять попадание по глобальным координатам относительно `ControlPopover` (`mapToGlobal` / `rect()`) и `dock_status_btn` (или по иерархии `obj is self or self.isAncestorOf(obj) or obj.objectName() == "dock_status_btn"`), и скрывать шторку только при нажатии вне этих областей.
- **1.2. Стабильный порядок слотов в `CarPlayDock.push_mru` (`ui/carplay_dock.py`):**
  - Добавить внутренний LRU-трекер `self._mru_order: List[str]` и список закреплённых слотов `self._pinned_apps: List[str]`.
  - Если `app_id` уже находится в `self._mru_apps`, **не менять его индекс** — обновлять только `_custom_titles` (если передан `title`), актуализировать `_mru_order` и вызывать `set_active_app(app_id)`.
  - Новые приложения добавлять в конец до `MAX_MRU_SLOTS`; при переполнении находить самый старый по `_mru_order` слот (не являющийся `_active_app_id` и не входящий в `_pinned_apps`) и заменять его на том же индексе без сдвига остальных кнопок.
- **1.3. Регрессионные тесты (`tests/ui/test_carplay_dock.py`):**
  - Тест доставки `QMouseEvent` / `QTouchBegin` на кнопки шторки (`btn_dimmer`, `btn_input_lock`, `btn_settings`), включая событие на `QWindow` перед виджетом, и скрытия шторки при клике вне её области.
  - Тест неизменности индексов слотов в `CarPlayDock.push_mru()` при переключении между существующими приложениями и при вытеснении на месте.

---

### Этап 2. Увеличение левого дока (`104 px`), часов/индикаторов и пересчёт координат

**Затрагиваемые файлы:**
- `core/config_schema.py`
- `core/theme.py`
- `ui/carplay_dock.py`
- `ui/control_popover.py`
- `ui/main_window.py`
- `modules/deck/view.py`, `modules/deck/widgets/deck_grid.py`, `modules/deck/widgets/deck_button.py`, `modules/deck/widgets/header_bar.py`, `modules/deck/widgets/interactive_panel.py`
- `tests/ui/test_carplay_dock.py`, `tests/modules/deck/test_deck_view.py`, `tests/core/test_config.py`

**Подшаги:**
- **2.1. Конфигурация и QSS (`core/config_schema.py`, `core/theme.py`):**
  - В `LayoutConfig` обновить дефолты: `sidebar_width: 104`, `workspace_width: 920` (при `display.width == 1024`).
  - В `build_dock_qss()`: обновить `#dock_clock` (`font-size: 21px; font-weight: 700;`), `#dock_indicators` (`font-size: 16px;`), `[dockSlot="true"]` и `#dock_home_btn` (`min-width: 76px; min-height: 72px; font-size: 24px;`).
- **2.2. Геометрия `CarPlayDock` и `ControlPopover` (`ui/carplay_dock.py`, `ui/control_popover.py`):**
  - Сделать ширину `CarPlayDock` параметризуемой (`dock_width: int = 104`), выставить `btn_status` `88×86 px`, кнопки MRU и `btn_home` `76×72 px` (`>= TOUCH_MIN_SIZE`).
  - В `ControlPopover` убрать захардкоженные `88 px` — позиционировать от актуальной ширины дока `x = dock_width + 8` (`112 px` при `104 px`).
- **2.3. Синхронизация `MainWindow` (`ui/main_window.py`):**
  - Убрать захардкоженные `80 px` (`left_dock_stack.setFixedWidth(...)`).
  - В `reposition_to_subscreen()`, `_tile_and_show_app()` и при смене размера дока синхронно вычислять `workspace_width = target_w - dock_width` и тайлить внешние окна строго по актуальному `dock_width`.
- **2.4. Адаптация `modules/deck/` и тестов:**
  - В `DeckView`, `DeckGrid`, `DeckButtonWidget`, `HeaderBar` заменить жёсткие `944` и `174` на адаптивный расчёт от `workspace_width` (`920 px` по умолчанию → `DeckGrid` `920×372 px`, тайлы `170×168 px`, отступы и промежутки `10 px`).
  - Обновить проверки геометрии в `tests/modules/deck/test_deck_view.py`, `tests/ui/test_carplay_dock.py`, `tests/core/test_config.py`.

---

### Этап 3. Новая вкладка настроек `DockPlay` (окна и приложения)

**Затрагиваемые файлы:**
- `core/config_schema.py`
- `core/module_registry.py`
- `modules/settings/center/dockplay_tab.py` *(новый)*
- `modules/settings/center/general_tab.py`
- `ui/main_window.py`, `ui/carplay_dock.py`, `ui/home_view.py`
- `locales/ru.json`, `locales/en.json`
- `tests/ui/test_settings_center.py`, `tests/ui/test_general_settings_tab.py`, `tests/ui/test_dockplay_settings_tab.py` *(новый)*

**Подшаги:**
- **3.1. Схема конфигурации (`core/config_schema.py`):**
  - Добавить `DockPlayConfig(BaseModel)` в `AppConfig`:
    - `dock_size_preset: Literal["compact", "large"] = "large"` (`80 px` / `104 px`)
    - `default_start_view: Literal["home", "dashboard"] = "home"`
    - `pinned_dock_apps: List[str]` (список закреплённых `module_id` / `app:<proc>` в левом доке, до `MAX_MRU_SLOTS`)
    - `auto_hide_inactive_windows: bool = True`
    - `strip_window_decorations: bool = True`
  - В `TrackedAppConfig`: опциональные поля `pin_to_dock: bool = False` и `launch_on_click: bool = True` (с дефолтами для 100% обратной совместимости `config.json`).
- **3.2. Регистрация вкладки (`core/module_registry.py`, `ui/main_window.py`):**
  - Добавить `ModuleDescriptor(module_id="dockplay", ...)` в `MODULE_REGISTRY` и `"dockplay"` в `SETTINGS_TAB_ORDER`.
  - Зарегистрировать фабрику `SettingsCenterManager.register_tab_factory("dockplay", lambda: DockPlaySettingsTab())` в `MainWindow.__init__`.
- **3.3. UI вкладки `DockPlaySettingsTab(BaseSettingsTab)` и очистка `GeneralSettingsTab`:**
  - **Секция 1 — Оболочка и Левый док:** режим (`Classic` / `CarPlay`), тема (`Obsidian` / `CarPlay`), размер дока (`Compact 80px` / `Large 104px`), стартовый экран (`Home` / `Dashboard`), настройка закреплённых слотов (`pinned_dock_apps`).
  - **Секция 2 — Окна и тайлинг:** глобальные опции (`auto_hide_inactive_windows`, `strip_window_decorations`).
  - **Секция 3 — Приложения (`TrackedAppConfig`):** перенести управление списком приложений (`tbl_tracked`), `ui_shell_mode` и `ui_theme` из `GeneralSettingsTab` в `DockPlaySettingsTab`, добавить выбор `.exe` и иконки (`.png`/`.ico`) через `QFileDialog`, флаги `auto_tile`, `show_on_home`, `pin_to_dock`, `launch_on_click`, изменение порядка / добавление / удаление.
  - **Anti Lost-Update:** `DockPlaySettingsTab.apply_changes()` и `GeneralSettingsTab.apply_changes()` перечитывают `load_config(self._config_path)` и обновляют строго свои секции перед `save_config()` (в `GeneralSettingsTab.build_config()` сохраняются `base.ui_shell_mode`, `base.ui_theme`, `base.tracked_apps`, `base.dockplay`).
  - Подключить применение `DockPlayConfig` (`dock_size_preset`, `default_start_view`, `pinned_dock_apps`, `auto_hide_inactive_windows`, `strip_window_decorations`, `launch_on_click`) в `MainWindow` и `CarPlayDock`.
- **3.4. Локализация и тесты:**
  - Добавить ключи `settings.center.tabs.dockplay` и `settings.center.dockplay.*` в `locales/ru.json` и `locales/en.json` со 100% паритетом, реализовать `retranslate_ui()`.
  - Написать `tests/ui/test_dockplay_settings_tab.py` (включая `_config_path=None` и Anti Lost-Update с `GeneralSettingsTab`), обновить `tests/ui/test_general_settings_tab.py` и `tests/ui/test_settings_center.py`.

---

## 3. Единые короткие промпты для запуска этапов

```text
# Этап 1
@bug-hunter выполни Этап 1 по .md/deck/DockPlay.md:
1. В ui/control_popover.py исправь eventFilter (игнорируй не-QWidget, проверяй глобальные координаты для мыши и тача относительно шторки и dock_status_btn).
2. В ui/carplay_dock.py обнови push_mru: не перемещай уже добавленные приложения, вытесняй самый старый неактивный слот на месте.
3. Добавь тесты в tests/ui/test_carplay_dock.py и прогони pytest tests/ui/test_carplay_dock.py.
```

```text
# Этап 2
@fullstack-builder выполни Этап 2 по .md/deck/DockPlay.md:
1. Обнови ширину дока на 104px (workspace 920px) в core/config_schema.py, core/theme.py (часы 21px, индикаторы 16px, кнопки 76x72px, статус 88x86px) и ui/carplay_dock.py.
2. Убери хардкод 80px/88px в ui/main_window.py и ui/control_popover.py (позиция dock_width + 8, синхронный тайлинг и left_dock_stack).
3. В modules/deck/ (view.py, deck_grid.py, deck_button.py, header_bar.py) замени жёсткие 944px и 174px на адаптивный расчёт от workspace_width (920px -> тайлы 170x168px).
4. Обнови и прогони pytest tests/ui/test_carplay_dock.py tests/modules/deck/test_deck_view.py tests/core/test_config.py.
```

```text
# Этап 3
@fullstack-builder выполни Этап 3 по .md/deck/DockPlay.md:
1. Добавь DockPlayConfig и новые поля TrackedAppConfig в core/config_schema.py; зарегистрируй "dockplay" в core/module_registry.py и ui/main_window.py.
2. Создай DockPlaySettingsTab (оболочка/док, окна/тайлинг, TrackedAppConfig с QFileDialog), перенеси туда ui_shell_mode, ui_theme и tbl_tracked из GeneralSettingsTab с соблюдением Anti Lost-Update.
3. Подключи DockPlayConfig в MainWindow и CarPlayDock, добавь ключи в locales/ru.json и locales/en.json.
4. Напиши tests/ui/test_dockplay_settings_tab.py, обнови tests/ui/test_general_settings_tab.py и прогони pytest tests/, ruff check ., pytest tests/core/test_i18n_linter.py.
```

```text
# Финальное ревью кода (после реализации этапов 1–3)
@code-review проведи полный Pre-Flight аудит изменений по .md/deck/DockPlay.md:
Проверь Qt.NoFocus и WS_EX_NOACTIVATE, отсутствие утечек eventFilter/сигналов, Anti Lost-Update между GeneralSettingsTab и DockPlaySettingsTab, 100% паритет locales/ru.json и locales/en.json, отсутствие хардкода строк и прохождение pytest tests/ + ruff check . + test_i18n_linter.py.
```

---

## 4. Матрица ответственности (RACI) и критерии готовности

| Этап | Исполнитель (R) | Аудитор (A/C) | Критерий завершения (DoD) |
| :--- | :--- | :--- | :--- |
| **Этап 1.** Fix `ControlPopover` + порядок слотов `CarPlayDock` | `@bug-hunter` | `@code-review` | Кнопки шторки нажимаются мышью и тачем; иконки в доке не меняют позицию при переключении |
| **Этап 2.** Док `104 px`, крупные кнопки/часы, адаптация `DeckView` | `@fullstack-builder` | `@code-review` | Док `104×600`, кнопки `76×72`, часы `21px`, `DeckView` (тайлы `170×168`) и внешние окна корректно тайлятся в `920×600` |
| **Этап 3.** Вкладка `DockPlay` в `SettingsCenterWindow` | `@fullstack-builder` | `@code-review` | 7-я вкладка `DockPlay`, `pytest tests/`, `ruff check .` и `test_i18n_linter.py` — 100% PASS |
