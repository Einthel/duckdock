# План модернизации вкладки «Общие» Единого центра настроек (`GeneralSettingsTab`)

> **Статус:** Утверждённый Actionable Roadmap (после архитектурного аудита)  
> **Целевой модуль:** `modules/settings/center/general_tab.py`  
> **Затрагиваемые слои:** `core/` (`config_schema.py`, `autostart.py`, `dpi.py`, `event_bus.py`), `ui/` (`main_window.py`), `modules/settings/center/` (`general_tab.py`, `duckmain_tab.py`, `styles.py`), `modules/settings/widgets/`, `locales/` (`ru.json`, `en.json`), `tests/`  
> **Компоновка:** Вариант A — «Двухколоночная приборная панель» (1120×800, минимум скролла)

---

## 1. Выявленные проблемы, архитектурные нюансы и решения

### Что убираем / исправляем
1. **Мёртвая настройка `target_fps`:** поле `DisplayConfig.target_fps` нигде не используется в рантайме (`main.py`, `ui/main_window.py`). Убираем `lbl_target_fps` / `spn_target_fps` из UI (сохраняя поле в `DisplayConfig` для обратной совместимости старых `config.json`). Существующий тест `tests/ui/test_general_settings_tab.py` переводим с `spn_target_fps` на другой контрол и добавляем проверку отсутствия `spn_target_fps`.
2. **Визуальный шум `fallback_geometry`:** 4 спинбокса (`X/Y/W/H`) используются только как аварийный резерв при отсутствии физического экрана. Прячем под сворачиваемый спойлер «Дополнительно (Резервная геометрия)» (по умолчанию свёрнут).
3. **Смешение контекстов:** `grp_dimmer` переносим в верхний ряд 1:1 рядом с «Система и внешний вид»; `grp_display` разделяем на **«Целевой дисплей»** и **«Stealth Focus и защита ввода»**.
4. **Рассинхрон автозагрузки:** `_load_from_config` читает только `cfg.autostart`, игнорируя `core.autostart.is_windows_autostart_enabled()`. Синхронизируем с реальным состоянием реестра Windows.
5. **Отсутствие индикации перезапуска и управления `MouseBarrier`:**
   - `MouseBarrier` в `ui/main_window.py` сейчас включается безусловно на старте и не обновляется в `_on_app_config_updated`. Добавляем `StealthConfig.mouse_barrier_enabled` и привязываем к нему `enable()` / `disable()`.
   - `enable_stealth_focus` и `anti_cursor_warp` применяются только при старте `MainWindow.__init__`, поэтому в UI рядом с ними добавляем явный бейдж `⟳ Перезапуск`.
6. **Осторожно с «осиротевшими» ключами i18n в `settings.center.general.*`:**
   - Ключи `tracked_apps_title`, `col_*`, `add_app`, `remove_app` **активно используются** в `modules/settings/center/duckmain_tab.py`.
   - Ключи `panel_sound_*`, `add_app`, `remove_app` **активно используются** в `modules/audio/settings_tab.py`.
   - **Решение:** не удалять используемые ключи вслепую (удалять только реально неиспользуемые или мигрировать их синхронно во всех вкладках).

### Что добавляем и уточняем архитектурно
1. **Единый источник правды для `ui_shell_mode` и `ui_theme`:**
   - Переносим редактирование `ui_shell_mode` и `ui_theme` в секцию «Система и внешний вид» (`GeneralSettingsTab`) с эмитом `bus.shell_mode_changed` / `bus.theme_changed` при изменении.
   - Убираем дублирующие комбобоксы из `DuckMainSettingsTab` (в `build_config()` сохраняем `base.ui_shell_mode` / `base.ui_theme`), чтобы исключить гонку перезаписи при сохранении; обновляем `tests/ui/test_duckmain_settings_tab.py`.
2. **Процентные слайдеры диммера (`0%–95%`) + «Тест затемнения (2с)»:**
   - Заменяем дробные `QDoubleSpinBox (0.00–0.95)` на процентные `QSlider` с меткой `%` и конвертацией `int % <-> float`.
   - **Архитектурный нюанс `EventBus`:** `bus.dimmer_opacity_changed` — исходящее уведомление от `DimmerOverlay`, а не команда. Добавляем в `core/event_bus.py` управляющий сигнал `dimmer_preview_requested = Signal(float)` и подписываем на него `MainWindow` (`self.dimmer.set_dimmer_level(level, animated=True)`). По таймеру `QTimer(2000)` возвращаем исходный уровень с гарантированным сбросом в `cleanup()`.
3. **Интерактивная мини-карта мониторов (`_DisplayTopologyPreview`):**
   - 2D-схема `QGuiApplication.screens()` с номером `[idx]`, разрешением, DPR и пометкой `Primary` / `DuckDock`. Поддержка 1 и 2+ экранов, отрицательных координат и пустого списка `screens()`. Клик по экрану выбирает `screen_index` в `cmb_screen_index` и помечает вкладку `dirty`.
4. **Пресеты Stealth Focus 1 кликом + суффиксы + helper-тексты:**
   - Пресеты **«Игры / IDE (Stealth)»** и **«Ввод текста»** с автоподсветкой `[active="true"]`, переключатель `MouseBarrier`, helper-описания и суффиксы (`px`, `мс`, `%`).
5. **Блок «Конфигурация и диагностика»:**
   - Версия (`importlib.metadata.version("duckdock")` → fallback на `pyproject.toml` → `"dev"`).
   - Статус `DPI V2` (`core.dpi.get_dpi_awareness_status()`), `iGPU / CASO` (`QTWEBENGINE_CHROMIUM_FLAGS`), активный целевой `QScreen` и `DPR`.
   - Путь к `config.json` через `resolve_config_path(self._config_path)` + кнопка **«Открыть папку»**.
   - Кнопка **«Сбросить настройки»** с вынесенным методом `_confirm_reset_defaults() -> bool` (`QMessageBox.question`) для безопасного мокирования в headless-тестах.

---

## 2. Матрица ответственности (RACI)

| Этап | Ответственный (`R`) | Аудитор (`A/C`) | Область |
| :--- | :--- | :--- | :--- |
| **Этап 1** | `@fullstack-builder` | `@code-review` | `AppConfig`, `MouseBarrier`, `EventBus.dimmer_preview_requested`, `dpi.get_dpi_awareness_status`, `autostart`, перенос `ui_shell_mode`/`ui_theme`, удаление `spn_target_fps`, `locales/*.json` |
| **Этап 2** | `@frontend-ui-designer` | `@code-review` | Компоновка Вариант A, процентные слайдеры диммера, спойлер Fallback, helper-тексты, бейджи перезапуска, суффиксы, QSS в `styles.py` |
| **Этап 3** | `@ui-creator` | `@code-review` | Мини-карта `_DisplayTopologyPreview`, пресеты Stealth Focus, «Тест затемнения (2с)» и `cleanup()` |
| **Этап 4** | `@fullstack-builder` | `@code-review` | Блок «Конфигурация и диагностика», «Открыть папку», «Сбросить настройки» |
| **Этап 5** | `@bug-hunter` | `@code-review` | Тесты `test_general_settings_tab.py` и `test_duckmain_settings_tab.py`, `test_i18n_linter.py`, `ruff check .` |
| **Этап 6** | `@git-release-master` | `@code-review` | Документация `.md/`, Serena, Memory Bank, Release DoD |

---

## 3. Этапы реализации

### Этап 1. Конфигурация, рантайм-синхронизация и контракты

- [ ] **1.1.** В `core/config_schema.py` добавить `StealthConfig.mouse_barrier_enabled: bool = Field(default=True)`, экспортировать `resolve_config_path` (алиас `_resolve_config_path`) в `__all__`. Поле `DisplayConfig.target_fps` оставить в модели для обратной совместимости старых `config.json`.
- [ ] **1.2.** В `core/event_bus.py` добавить сигнал `dimmer_preview_requested = Signal(float)`. В `ui/main_window.py` (`__init__`, `_on_app_config_updated`, `_cleanup`) привязать `self.mouse_barrier.enable()` / `disable()` к `config.stealth.mouse_barrier_enabled` и подписать `dimmer_preview_requested` на `self.dimmer.set_dimmer_level(level, animated=True)`.
- [ ] **1.3.** В `core/dpi.py` добавить helper `get_dpi_awareness_status() -> str` (без побочных эффектов, безопасно на не-Windows).
- [ ] **1.4.** В `GeneralSettingsTab`: убрать `lbl_target_fps` / `spn_target_fps` (в `build_config()` передавать `target_fps=base.display.target_fps`); синхронизировать `chk_autostart` с `core.autostart.is_windows_autostart_enabled()` (на Windows); перенести редактирование `ui_shell_mode` и `ui_theme` в `GeneralSettingsTab` (с эмитом `bus.shell_mode_changed` / `bus.theme_changed` в `apply_changes()`), а из `DuckMainSettingsTab` убрать дублирующие контролы, сохраняя `base.ui_shell_mode` и `base.ui_theme`.
- [ ] **1.5.** Обновить `locales/ru.json` и `locales/en.json` со 100% паритетом ключей под `settings.center.general` (не удаляя ключи, используемые в `duckmain_tab.py` и `audio/settings_tab.py`).

#### Запуск этапа 1:
```text
@fullstack-builder реализуй Этап 1 из .md/setting2_fix.md:
1. В core/config_schema.py добавь StealthConfig.mouse_barrier_enabled (default=True) и экспортируй resolve_config_path; target_fps оставь в схеме.
2. В core/event_bus.py добавь сигнал dimmer_preview_requested = Signal(float); в ui/main_window.py подключи его к dimmer.set_dimmer_level и привяжи mouse_barrier.enable()/disable() к config.stealth.mouse_barrier_enabled при старте и в _on_app_config_updated.
3. В core/dpi.py добавь get_dpi_awareness_status().
4. В GeneralSettingsTab убери spn_target_fps, синхронизируй chk_autostart с is_windows_autostart_enabled(), перенеси редактирование ui_shell_mode/ui_theme из DuckMainSettingsTab (без гонок в build_config()).
5. Добавь недостающие ключи в locales/ru.json и locales/en.json (не удаляя ключи, используемые в duckmain_tab.py и audio/settings_tab.py).
```

#### Pre-Flight проверка:
```text
@code-review проверь Этап 1: обратную совместимость AppConfig, отсутствие гонок сохранения в GeneralSettingsTab/DuckMainSettingsTab, отписку сигналов в MainWindow._cleanup() и паритет locales/*.json.
```

---

### Этап 2. Новая компоновка (Вариант A) и модернизация контролов

- [ ] **2.1.** Перестроить `_init_ui()` в `modules/settings/center/general_tab.py` по двухколоночной сетке (Вариант A):
  - Верхний ряд (`QHBoxLayout`, 1:1):
    - Левая карточка **`grp_system` («Система и внешний вид»)**: Язык (`cmb_language`), Автозагрузка Windows (`chk_autostart`), Режим оболочки (`cmb_shell_mode`), Тема оформления (`cmb_ui_theme`).
    - Правая карточка **`grp_dimmer` («Диммер экрана»)**: процентные `QSlider` (`0–95%`) + метка текущего `%` для `default_opacity` и `night_mode_opacity` (конвертация `int % <-> float`), шаг регулировки в `%` (`1%–50%`), кнопка `btn_test_dimmer` («Тест затемнения (2с)»).
  - Средний блок **`grp_display` («Целевой дисплей»)**: выбор экрана `cmb_screen_index`, кнопки `btn_fill_from_screen` и `btn_test_screen`, `spn_width` / `spn_height` с суффиксом ` px`, сворачиваемый спойлер (`QToolButton` + контейнер, по умолчанию свёрнут) для `fallback_geometry` (`X/Y/W/H`).
  - Нижний блок **`grp_stealth` («Stealth Focus и защита ввода»)**: панель пресетов, переключатели `chk_stealth_focus`, `chk_anti_warp`, `chk_mouse_barrier`, `chk_lock_input` с helper-текстами и бейджем `⟳ Перезапуск` для `enable_stealth_focus` и `anti_cursor_warp`, задержки `spn_focus_delay` и `spn_cursor_delay` с суффиксом ` мс`.
- [ ] **2.2.** Вынести QSS-классы новых элементов (спойлер, helper text, бейдж перезапуска, активные кнопки-пресеты) в `modules/settings/center/styles.py` с использованием токенов `core/theme.py` (без inline hex-палитр в `general_tab.py`).
- [ ] **2.3.** Вызвать `disable_wheel_on_inputs(self)` для всех новых слайдеров/спинбоксов/комбобоксов и обновить `retranslate_ui()`.

#### Запуск этапа 2:
```text
@frontend-ui-designer реализуй Этап 2 из .md/setting2_fix.md:
1. Перестрой _init_ui() в modules/settings/center/general_tab.py по Варианту A: верхний ряд 1:1 (grp_system и grp_dimmer), затем grp_display и grp_stealth.
2. Замени дробные спинбоксы диммера на QSlider 0–95% с % метками (конвертация % <-> float), добавь суффиксы px/мс и спрячь fallback_geometry в сворачиваемый спойлер.
3. Добавь chk_mouse_barrier, helper text под Stealth-опциями и бейдж перезапуска для enable_stealth_focus/anti_cursor_warp.
4. Вынеси QSS-классы в modules/settings/center/styles.py через токены core/theme.py, вызови disable_wheel_on_inputs(self) и обнови retranslate_ui().
```

#### Pre-Flight проверка:
```text
@code-review проверь Этап 2: использование токенов core/theme.py, отсутствие хардкода строк, работу disable_wheel_on_inputs(), корректность конвертации % <-> float и вёрстку при 1040×720.
```

---

### Этап 3. Интерактивная визуализация (`_DisplayTopologyPreview`, пресеты, тест диммера)

- [ ] **3.1.** Реализовать виджет `_DisplayTopologyPreview` (в `modules/settings/widgets/display_topology.py` или в `general_tab.py`):
  - Читает `QGuiApplication.screens()`, корректно обрабатывает пустой список, 1 и 2+ мониторов, а также отрицательные координаты.
  - Отображает `[idx]`, разрешение, `DPR` (`100%/125%/150%`) и пометку `Primary` / `DuckDock`.
  - Клик по экрану выбирает `screen_index` в `cmb_screen_index` и помечает вкладку `dirty`.
  - Подписка на `screenAdded` / `screenRemoved` с обязательной отпиской в `cleanup()`.
- [ ] **3.2.** Подключить 2 быстрых пресета Stealth Focus:
  - **«Игры / IDE (Stealth)»**: `enable_stealth_focus=True`, `anti_cursor_warp=True`, `mouse_barrier_enabled=True`, `lock_input_mode=False`, задержки `80 / 25 мс`.
  - **«Ввод текста»**: `lock_input_mode=True`.
  - Динамическая подсветка `[active="true"]` при совпадении текущих значений контролов с пресетом.
- [ ] **3.3.** Реализовать кнопку **«Тест затемнения (2с)»**:
  - Эмитит `bus.dimmer_preview_requested.emit(night_opacity)` и запускает одноразовый `QTimer(2000)`, по истечении которого возвращает уровень `default_opacity`.
  - В `cleanup()` останавливает таймер и гарантированно сбрасывает превью-состояние.

#### Запуск этапа 3:
```text
@ui-creator реализуй Этап 3 из .md/setting2_fix.md:
1. Создай виджет _DisplayTopologyPreview для QGuiApplication.screens() (поддержка 1 и 2+ экранов, отрицательных координат, пустого списка; клик выбирает screen_index и обновляет cmb_screen_index).
2. Подключи 2 быстрых пресета Stealth Focus («Игры / IDE» и «Ввод текста») с автоподсветкой активного состояния.
3. Реализуй «Тест затемнения (2с)» через bus.dimmer_preview_requested с одноразовым QTimer(2000) и гарантированным сбросом в cleanup().
```

#### Pre-Flight проверка:
```text
@code-review проверь Этап 3: отсутствие утечек QTimer/подписок в cleanup(), обработку пустого screens(), масштабирование при отрицательных координатах и изоляцию модулей.
```

---

### Этап 4. Блок «Конфигурация, диагностика и сброс»

- [ ] **4.1.** Добавить нижнюю карточку **`grp_diagnostics` («Конфигурация и диагностика»)**:
  - Версия приложения (`importlib.metadata.version("duckdock")` → fallback на чтение `pyproject.toml` → `"dev"`).
  - Статус окружения: `get_dpi_awareness_status()`, `iGPU / CASO` (`QTWEBENGINE_CHROMIUM_FLAGS`), активный целевой `QScreen` и `devicePixelRatio()`.
  - Путь к конфигу (`resolve_config_path(self._config_path)`) + кнопка **«Открыть папку»** (`QDesktopServices.openUrl(QUrl.fromLocalFile(str(cfg_path.parent)))`).
  - Кнопка **«Сбросить настройки»** с вынесенным методом `_confirm_reset_defaults() -> bool` (`QMessageBox.question`): восстанавливает дефолты `AppConfig()`, обновляет UI и помечает вкладку `dirty`.

#### Запуск этапа 4:
```text
@fullstack-builder реализуй Этап 4 из .md/setting2_fix.md:
1. Добавь в GeneralSettingsTab карточку grp_diagnostics: версия (importlib.metadata -> pyproject.toml -> dev), статус DPI/iGPU/Screen, путь resolve_config_path(self._config_path) и кнопку «Открыть папку».
2. Реализуй кнопку «Сбросить настройки» с вынесенным методом _confirm_reset_defaults() (QMessageBox.question) и восстановлением дефолтов AppConfig.
3. Обнови retranslate_ui() и locales/*.json.
```

#### Pre-Flight проверка:
```text
@code-review проверь Этап 4: безопасность resolve_config_path в frozen/_MEIPASS и при _config_path=None, отсутствие хардкода строк и тестируемость сброса без зависания модального окна.
```

---

### Этап 5. Автоматическое тестирование и контроль качества

- [ ] **5.1.** Обновить и расширить `tests/ui/test_general_settings_tab.py`:
  - Убрать обращение к `spn_target_fps`, добавить `assert not hasattr(tab, "spn_target_fps")` и тест обратной совместимости старого `config.json` с `target_fps`.
  - Проверка загрузки/сохранения `mouse_barrier_enabled`, `ui_shell_mode`, `ui_theme`, конвертации диммера `% <-> float`.
  - Проверка `_DisplayTopologyPreview` (1 и 2+ экрана, отрицательные координаты, клик), пресетов Stealth, спойлера Fallback, «Теста затемнения (2с)» и `cleanup()`.
  - Проверка диагностики, сброса настроек (через monkeypatch `_confirm_reset_defaults`), `retranslate_ui()` и сохранения с `_config_path=None` (через monkeypatch `_resolve_config_path`).
- [ ] **5.2.** Актуализировать `tests/ui/test_duckmain_settings_tab.py` (убрать проверки удалённых из `DuckMainSettingsTab` комбобоксов `cmb_shell_mode` / `cmb_ui_theme`).
- [ ] **5.3.** Запустить полный прогон `pytest tests/`, `pytest tests/core/test_i18n_linter.py` и `ruff check .`.

#### Запуск этапа 5:
```text
@bug-hunter реализуй Этап 5 из .md/setting2_fix.md:
1. Актуализируй tests/ui/test_general_settings_tab.py и tests/ui/test_duckmain_settings_tab.py (убери spn_target_fps, покрой mouse_barrier_enabled, ui_shell_mode/ui_theme, % диммер, _DisplayTopologyPreview, пресеты, спойлер, тест диммера, диагностику, сброс, cleanup, _config_path=None).
2. Запусти pytest tests/, pytest tests/core/test_i18n_linter.py и ruff check . и доведи до 100% PASS / 0 ошибок.
```

---

### Этап 6. Документация и Release DoD

- [ ] **6.1.** Обновить `.md/backend.md` (контракт `StealthConfig.mouse_barrier_enabled`, сигнал `EventBus.dimmer_preview_requested`, `core.dpi.get_dpi_awareness_status`) и `.md/changelog.md`.
- [ ] **6.2.** При необходимости синхронизировать версию в `pyproject.toml`.
- [ ] **6.3.** Актуализировать слепок `architecture` в MCP Serena и файлы `activeContext.md` / `progress.md` в Memory Bank проекта `duckdock`.
- [ ] **6.4.** Провести финальную проверку `pytest tests/`, `tests/core/test_i18n_linter.py` и `ruff check .`, подготовить коммит по Conventional Commits.

#### Запуск этапа 6:
```text
@git-release-master выполни Этап 6 из .md/setting2_fix.md:
1. Обнови .md/backend.md и .md/changelog.md (и версию в pyproject.toml при необходимости).
2. Актуализируй слепок architecture в Serena и activeContext.md / progress.md в Memory Bank.
3. Проверь pytest tests/, tests/core/test_i18n_linter.py, ruff check . и подготовь коммит.
```

---

## 4. Итоговый чеклист приёмки (Verification Checklist)

### Конфигурация и рантайм
- [ ] `StealthConfig.mouse_barrier_enabled` добавлен (`default=True`), старые `config.json` загружаются без ошибок.
- [ ] `MouseBarrier.enable()` / `disable()` корректно переключается и при старте, и в `MainWindow._on_app_config_updated`.
- [ ] `DisplayConfig.target_fps` сохранён в схеме, но полностью удалён из UI `GeneralSettingsTab`.
- [ ] `chk_autostart` синхронизируется с реальным состоянием реестра через `is_windows_autostart_enabled()`.
- [ ] `ui_shell_mode` и `ui_theme` редактируются только в `GeneralSettingsTab` (в `DuckMainSettingsTab` дублирование удалено, гонок сохранения нет).
- [ ] `EventBus.dimmer_preview_requested` подключён в `MainWindow` и корректно отписывается в `_cleanup()`.

### Интерфейс, стили и локализация
- [ ] Компоновка Варианта A корректно отображается при `1040×720` и `1120×800` без лишнего скролла.
- [ ] Слайдеры диммера работают в `0%–95%` с шагом в `%` и корректной конвертацией `% <-> float`.
- [ ] `fallback_geometry` скрыта под сворачиваемым спойлером; у спинбоксов есть суффиксы `px` и `мс`.
- [ ] Для `enable_stealth_focus` и `anti_cursor_warp` отображается бейдж перезапуска, под Stealth-опциями есть helper-тексты.
- [ ] Все новые стили вынесены в `modules/settings/center/styles.py` через токены `core/theme.py`, вызван `disable_wheel_on_inputs(self)`.
- [ ] В `locales/ru.json` и `locales/en.json` соблюдён 100% паритет ключей (без поломки `duckmain_tab.py` и `audio/settings_tab.py`), `retranslate_ui()` обновляет все новые элементы.

### Интерактивность, диагностика и жизненный цикл
- [ ] `_DisplayTopologyPreview` корректно отрисовывает 1, 2+ экранов, отрицательные координаты и пустой список `screens()`, а клик выбирает `screen_index`.
- [ ] Пресеты Stealth Focus («Игры / IDE», «Ввод текста») применяют значения и подсвечиваются через `[active="true"]`.
- [ ] Кнопка «Тест затемнения (2с)» временно затемняет экран и возвращает исходный уровень по таймеру и в `cleanup()`.
- [ ] Блок «Конфигурация и диагностика» показывает версию, статус `DPI V2`, `iGPU / CASO`, целевой экран, путь к `config.json`, открывает папку и сбрасывает настройки после подтверждения.

### Качество, тесты и Release DoD
- [ ] `pytest tests/` — 100% `PASS` (включая обновлённые `test_general_settings_tab.py` и `test_duckmain_settings_tab.py`).
- [ ] `pytest tests/core/test_i18n_linter.py` — `PASS` (0 хардкода, 100% паритет локалей).
- [ ] `ruff check .` — 0 ошибок.
- [ ] Обновлены `.md/backend.md`, `.md/changelog.md`, слепок `architecture` в Serena и `activeContext.md` / `progress.md` в Memory Bank.
