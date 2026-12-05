# Аудит и план доработки Единого центра настроек DuckDock (`SettingsCenterWindow`)

> **Статус:** Этап 1 `[DONE]`, перенос `grp_panel_sound` и порядок `general` (индекс `0`) выполнены; Этапы 2–4 в работе  
> **Охват:** Каркас `SettingsCenterWindow` и все 7 вкладок из `SETTINGS_TAB_ORDER` (`core/module_registry.py`)  
> **Инварианты:** `GEMINI.md` (Localization-First RU/EN, Dark Obsidian v2 токены, Stealth Focus, Anti Lost-Update, `pytest tests/` + `ruff check .` + `test_i18n_linter.py`)

---

## 1. Краткий обзор текущей архитектуры и вкладок

| Вкладка (`module_id`) | Файл реализации | Основные группы и поля |
| :--- | :--- | :--- |
| **Каркас** | `modules/settings/center/window.py`<br>`modules/settings/center/manager.py`<br>`modules/settings/center/styles.py` | Фиксированное окно (min `1040×720`), левый сайдбар (`96px`, кнопки-иконки с подписями и `dirty`-точкой), `QStackedWidget`, футер (`lbl_dirty_status`, `btn_discard`, `btn_apply`, `btn_close`). Контракт `BaseSettingsTab` (`core/settings_base.py`). |
| `general` | `modules/settings/center/general_tab.py` | **Общие и диммер**: язык (`ru`/`en`), автозапуск Windows, `default_opacity`, `night_mode_opacity`, `dimmer.step`.<br>**Экран и Stealth Focus**: индекс экрана, `width`/`height`, `target_fps`, `fallback_geometry` (4 спинбокса), `enable_stealth_focus`, `anti_cursor_warp`, `lock_input_mode`, задержки фокуса/курсора. |
| `media` | `modules/media/settings_tab.py` | **Аккаунты**: таблица статусов (YouTube, Twitch), OAuth-логин, кастомный URL, очистка кэша/cookies.<br>**Браузер**: `default_url`, `user_agent_mode`, `zoom_factor` (50–200%), `adblock_enabled`.<br>**Сервисы**: таблица (`id`, `label`, `url`, `enabled`) + добавить/удалить.<br>**Яндекс.Музыка**: статус токена (DPAPI), write-only поле ввода, удаление. |
| `telemetry` | `modules/telemetry/settings_tab.py` | **Общие**: пресет сетки (`noc_2_4`, `compact_6`, `hero_only`), интервал опроса (250–10000 мс), °C/°F, источник (`lhm`/`aida64`).<br>**Карточки**: таблица (`id`, `visible`, `warn_temp`, `crit_temp`, `accent_color`) + вверх/вниз. |
| `deck` | `modules/deck/editor/settings_tab.py`<br>`modules/deck/editor/widget.py` | Обёртка над `DeckEditorWidget`: 70/30 `QSplitter` (канвас 2×5, тачбар, пагинация, инспектор свойств, библиотека действий), `QUndoStack`, `Ctrl+S` / `Ctrl+Z`. |
| `audio` | `modules/audio/settings_tab.py` | **Вывод (`eRender`)**: устройство по умолчанию + таблица (`quick_toggle`, `hidden`).<br>**Микрофон (`eCapture`)**: устройство по умолчанию, слайдер громкости, Mute.<br>**Звук панели и интерфейса**: устройство (`QMediaDevices`), громкость (0–100%), кнопка «Проверить» (`QSoundEffect`), заглушка редактора звуков.<br>**Фильтр процессов**: список `hidden_process_names` + ввод и добавить/удалить. |
| `peripherals` | `modules/peripherals/settings_tab.py` | **Основные**: вкл/выкл мониторинга, интервал опроса (15–300 с), порог низкого заряда (5–50%), звук оповещения.<br>**Устройства**: обновить + таблица (имя, алиас, категория, скрыть). |
| `duckmain` | `modules/settings/center/duckmain_tab.py` | **Оболочка и док**: `ui_shell_mode`, `ui_theme`, `home_icon_size`, `dock_size_preset`, `default_start_view`, `pinned_dock_apps` (строка через запятую).<br>**Окна**: `auto_hide_inactive_windows`, `strip_window_decorations`.<br>**Модули Home**: чекбоксы `HOME_MODULES`.<br>**Обои**: путь + обзор/сброс.<br>**TrackedApps**: таблица из 8 колонок + кнопки управления. |

---

## 2. Выявленные проблемы, оптимизации и что убрать

### 2.1. Каркас `SettingsCenterWindow` и общие паттерны
* **Нет кнопки «Сбросить» (`discard_changes`) в футере**: метод `discard_changes()` реализован во всех вкладках, но в UI недоступен.
* **3-вариантный диалог при закрытии**: при `has_unsaved_changes()` сейчас только `Yes/No` (закрыть без сохранения или остаться); нужен выбор *Сохранить / Не сохранять / Отмена*.
* **Несогласованность `discard_changes()`**: в `GeneralSettingsTab` и `DuckMainSettingsTab` сброс читает закэшированный `self._config` вместо `load_config(self._config_path)`.
* **Жёсткий `setFixedSize(1120, 800)`**: на 8-колоночной таблице `DuckMain` и в `DeckEditorWidget` тесно; на экранах с 150% DPI-масштабом высота `800px` избыточна. Заменить на `setMinimumSize` + возможность ресайза/максимизации.
* **Навигация без подписей**: в левом меню (`80px`) только эмодзи-иконки; при 7+ вкладках полезны мини-подписи под иконками и бейдж-точка несохранённых изменений на конкретной вкладке. Также в `styles.py` остался неиспользуемый `#settings_center_nav_title`.
* **Inline QSS и разные отступы**: `MediaSettingsTab` (`lbl_yandex_status`) и `PeripheralsSettingsTab` (`lbl_no_devices`) используют inline `setStyleSheet(...)`; в `PeripheralsSettingsTab` отступы `16px` вместо `20px`.

### 2.2. Проблемы по конкретным вкладкам
* **`deck` (`DeckSettingsTab`)**:
  * В `ui/main_window.py` `DeckSettingsTab()` создаётся без передачи `audio_manager`, из-за чего в `DeckEditorWidget` список `_audio_devices` остаётся пустым.
  * Дублирование точек сохранения: кнопка/`Ctrl+S` внутри `EditorHeaderBar` и кнопка «Применить» в футере `SettingsCenterWindow`.
* **`duckmain` (`DuckMainSettingsTab`)**:
  * **Убрать ручной ввод `pinned_dock_apps`** (`QLineEdit` через запятую) — заменить на чекбоксы / выбор из `HOME_MODULES` и `tracked_apps`.
  * **Перегруженная таблица `tracked_apps` (8 колонок)**: пути к `.exe` обрезаются, `tab_index` редактируется вручную с риском коллизий, а `icon_path` не отображается визуально (скрыт в `Qt.UserRole`). Разгрузить таблицу до 3–4 колонок, вынеся детали выбранного приложения в карточку редактирования ниже/сбоку.
  * Перенести/продублировать `ui_shell_mode` и `ui_theme` в `GeneralSettingsTab` (ожидаемое пользователем место для смены темы и режима оболочки).
* **`audio` (`AudioSettingsTab`)**:
  * **Смешанная модель применения**: слайдер громкости микрофона и Mute применяются мгновенно (без `dirty`), а устройства вывода/микрофона — только по «Применить».
  * **Нет кнопки «Обновить устройства»** для горячего подключения USB/Bluetooth-гарнитур.
  * **[DONE] Звук панели** (`panel_sound_device_id`, `panel_sound_volume`) перенесён из `GeneralSettingsTab` в `AudioSettingsTab` (с проверкой звука `btn_test_panel_sound` и заглушкой `btn_panel_sound_settings`).
* **`telemetry` (`TelemetrySettingsTab`)**:
  * В таблице карточек `warn_temp`, `crit_temp` и `accent_color` — обычные текстовые ячейки без спинбоксов, color-picker и валидации `warn_temp < crit_temp`.
  * В колонке карточки выводится сырой `id` (`cpu`, `gpu`, ...) вместо локализованного названия.
* **`general` (`GeneralSettingsTab`)**:
  * `fallback_geometry` представлен 4 немаркированными спинбоксами в ряд; нет кнопки «Заполнить из выбранного экрана» для `width`/`height`.
  * Настройки диммера смешаны в одну группу с языком и автозапуском.
* **`media` (`MediaSettingsTab`)**:
  * Нет валидации URL в `default_url` и `tbl_services`, нет выбора `default_url` из включённых сервисов, нет кнопок сортировки сервисов вверх/вниз.
* **`peripherals` (`PeripheralsSettingsTab`)**:
  * В таблице устройств не отображаются текущий заряд (%) и тип подключения (BLE/HID/XInput); оффлайн-устройства с сохранёнными алиасами/скрытием не видны и не могут быть разблокированы, пока не выйдут в онлайн.

---

## 3. Предложения по новому функционалу

1. **Поиск по настройкам и бейджи `dirty` на вкладках** — фильтр по названию параметра с переходом на нужную вкладку и подсветкой группы; индикатор несохранённых правок на иконке вкладки.
2. **Подхват запущенных окон и аудиосессий** — кнопка «Выбрать из запущенных окон» в `DuckMain` (автозаполнение `name`, `process_name`, `exe_path`, извлечение иконки) и «Добавить из активных аудиосессий» в `Audio`.
3. **Экспорт / Импорт профиля и сброс по умолчанию** — архивация `config.json` + конфигурации `DuckDeck` в `.zip` и кнопка «Сбросить раздел к значениям по умолчанию».
4. **Live Preview** — миниатюра обоев в `DuckMain`, схема расположения мониторов и кнопка «Тест экрана» (подсветка целевого дисплея) в `General`.
5. **Правила автоматизации** — автопереключение страницы `DuckDeck` / пресета `Telemetry` по активному процессу (`ProcessWatcher`) и расписание ночного режима диммера.
6. **Секция диагностики** — статус источников телеметрии (LHM / AIDA64), COM-аудио, Focus Guardian hook и быстрое открытие папки логов/конфига.

---

## 4. Архитектурные риски и инварианты (дополнение по аудиту)

1. **Двойная регистрация `DeckSettingsTab` и Sibling Isolation**:
   * `DeckSettingsTab()` регистрируется и в `ui/main_window.py`, и лениво в `modules/deck/widgets/right_section.py`.
   * По закону **Sibling Isolation** (`GEMINI.md` §6.2) `modules/deck` не должен импортировать `modules/audio`. Передача `audio_manager` / `audio_devices_provider` выполняется из `ui/main_window.py`.
2. **[DONE] Anti Lost-Update при переносе `panel_sound_*`**:
   * После удаления полей звука панели из `GeneralSettingsTab` его `apply_changes()` сохраняет `audio=base.audio` без перезаписи.
3. **Ширина левой навигации (`NAV_WIDTH`)**:
   * При добавлении подписей под иконками расширить `NAV_WIDTH` с `80px` до `92–96px` и использовать короткие ключи локализации с `TextElideMode`.
4. **Синхронное обновление тестов `closeEvent`**:
   * Переход на 3-кнопочный диалог (*Сохранить / Не сохранять / Отмена*) требует обновления `test_settings_center_window_dirty_close_event` в `tests/ui/test_settings_center.py`.
5. **Изоляция WinAPI и frozen-сборка (`_MEIPASS`)**:
   * Перечисление запущенных окон и подсветка целевого экрана реализуются только через фасады `core/` (`core/window_manager.py`, `core/dpi.py`).
   * Экспорт/импорт `.zip` работает строго через `_resolve_config_path()`.

---

## 5. План реализации (Actionable Roadmap)

### Матрица ответственности (RACI)
* **`@fullstack-builder`** — доработка каркаса `SettingsCenterWindow`, связывание сервисов (`audio_manager`, `window_manager`), конфигурация, экспорт/импорт и тесты.
* **`@frontend-ui-designer`** — редизайн таблиц/форм, унификация отступов и QSS-токенов, Live Preview и виджеты выбора.
* **`@code-review`** — Pre-Flight аудит инвариантов (Localization-First, QSS-токены, Anti Lost-Update, Sibling Isolation, `cleanup()`).
* **`@git-release-master`** — документация, актуализация памяти, проверка релизного чеклиста.

---

### Этап 1. Каркас `SettingsCenterWindow`, стили и единый UX `[DONE]`
* **1.1. Футер и диалог закрытия** (`modules/settings/center/window.py`):
  * Добавить кнопку `btn_discard` («Сбросить») в футер слева от `btn_apply`, привязанную к `discard_all()` (сбрасывает все `dirty`-вкладки и обновляет индикатор).
  * Заменить 2-кнопочный `QMessageBox` в `closeEvent` на 3-кнопочный: **Сохранить** (`apply_all()` -> закрыть при `True`), **Не сохранять** (закрыть), **Отмена** (`event.ignore()`).
* **1.2. Ресайз окна** (`modules/settings/center/window.py`, `modules/settings/center/styles.py`):
  * Заменить `setFixedSize(1120, 800)` на `setMinimumSize(1040, 720)` и `resize(WINDOW_DEFAULT_SIZE[0], WINDOW_DEFAULT_SIZE[1])`.
  * Обновить `WINDOW_MIN_SIZE = (1040, 720)` в `styles.py`.
* **1.3. Навигация с подписями и индикатором `dirty`** (`modules/settings/center/window.py`, `modules/settings/center/styles.py`):
  * Расширить `NAV_WIDTH` до `92–96px`, добавить компактные подписи под иконками с обновлением в `retranslate_ui()`.
  * Добавить визуальный индикатор `[dirty="true"]` (бейдж-точку) на кнопке каждой изменённой вкладки.
  * Удалить неиспользуемый `#settings_center_nav_title` из `styles.py`.
* **1.4. Исправление `discard_changes()`** (`modules/settings/center/general_tab.py`, `modules/settings/center/duckmain_tab.py`):
  * Перевести `GeneralSettingsTab.discard_changes()` и `DuckMainSettingsTab.discard_changes()` на чтение актуального конфига с диска через `load_config(self._config_path)`.
* **1.5. Унификация QSS, отступов и тестов** (`modules/media/settings_tab.py`, `modules/peripherals/settings_tab.py`, `locales/*.json`, `tests/ui/test_settings_center.py`):
  * Убрать inline `setStyleSheet(...)` у `lbl_yandex_status` и `lbl_no_devices`, перенести стили в `styles.py` через объектные имена / свойства `[state="ok"|"muted"]`.
  * Выровнять отступы `PeripheralsSettingsTab` до `20px`.
  * Добавить ключи локализации в `locales/ru.json` и `locales/en.json`, обновить `tests/ui/test_settings_center.py`.

#### Запуск шагов 1.1–1.5:
```text
@fullstack-builder реализуй Этап 1 (1.1–1.5) из .md/setting_fix.md:
1. В modules/settings/center/window.py и styles.py: добавь btn_discard ("Сбросить") -> discard_all(), 3-кнопочный диалог закрытия (Сохранить/Не сохранять/Отмена), ресайз от setMinimumSize(1040, 720), подписи и [dirty="true"] индикатор на кнопках навигации (расширив NAV_WIDTH до 96px), удали #settings_center_nav_title.
2. В general_tab.py и duckmain_tab.py переведи discard_changes() на load_config(self._config_path).
3. Убери inline setStyleSheet в modules/media/settings_tab.py и modules/peripherals/settings_tab.py, выровняй отступы (20px), добавь ключи в locales/ru.json и locales/en.json, обнови tests/ui/test_settings_center.py.
Проверка: pytest tests/ui/test_settings_center.py tests/core/test_i18n_linter.py и ruff check .
```

#### Pre-Flight проверка:
```text
@code-review проверь изменения Этапа 1 из .md/setting_fix.md: 100% паритет locales/ru.json и en.json, отсутствие inline-цветов, корректность discard_all() и 3-кнопочного closeEvent.
```

---

### Этап 2. Оптимизация вкладок `Deck`, `Audio`, `Telemetry`, `General`, `Media`, `Peripherals`
* **2.1. `DeckSettingsTab`: проброс аудиоустройств и синхронизация сохранения** (`modules/deck/editor/settings_tab.py`, `ui/main_window.py`, `modules/deck/widgets/right_section.py`):
  * Добавить в `DeckSettingsTab.__init__` опциональные параметры `audio_manager` / `audio_devices_provider` и передать их в `DeckEditorWidget` без импорта `modules.audio` внутри `modules.deck`.
  * Прокинуть провайдер устройств из `ui/main_window.py` при регистрации фабрики `"deck"`.
  * При сохранении через `Ctrl+S` внутри `DeckEditorWidget` гарантировать эмиссию `dirty_changed(False)` для обновления футера.
* **2.2. `AudioSettingsTab`: обновление устройств и аудиосессии** (`modules/audio/settings_tab.py`, `modules/settings/center/general_tab.py`):
  * `[DONE]` Перенос группы `grp_panel_sound` (`panel_sound_device_id`, `panel_sound_volume`, `btn_test_panel_sound`, заглушка `btn_panel_sound_settings`) в `AudioSettingsTab` с сохранением `audio=base.audio` в `GeneralSettingsTab.apply_changes()`.
  * Добавить кнопку «Обновить устройства» (перечитывает `get_playback_devices()`, `get_capture_devices()` и `QMediaDevices.audioOutputs()` с сохранением текущего выбора).
  * Добавить пикер «Добавить из активных аудиосессий» рядом с `hidden_process_names`.
* **2.3. `TelemetrySettingsTab`: контролы в таблице и локализация имён** (`modules/telemetry/settings_tab.py`):
  * Заменить текстовые ячейки `warn_temp` и `crit_temp` на `QSpinBox` (`setCellWidget`) с валидацией `warn_temp < crit_temp`.
  * Заменить текстовую ячейку `accent_color` на кнопку-свотч с `QColorDialog` и сбросом к цвету по умолчанию.
  * Выводить локализованные имена карточек, сохраняя `card.id` в `Qt.UserRole`.
* **2.4. `GeneralSettingsTab`: группировка диммера и `fallback_geometry`** (`modules/settings/center/general_tab.py`):
  * Вынести настройки диммера (`default_opacity`, `night_mode_opacity`, `dimmer.step`) в отдельный `QGroupBox` (`grp_dimmer`).
  * Добавить подписи `X`, `Y`, `W`, `H` перед 4 спинбоксами `fallback_geometry`.
  * Добавить кнопку «Заполнить из выбранного экрана» (берёт `geometry()` выбранного `QScreen`).
* **2.5. `MediaSettingsTab`: валидация URL и порядок сервисов** (`modules/media/settings_tab.py`):
  * Добавить выбор `default_url` из включённых сервисов (с возможностью ручного ввода) и валидацию схемы `http://` / `https://`.
  * Добавить кнопки «Вверх» / «Вниз» для `tbl_services`.
* **2.6. `PeripheralsSettingsTab`: телеметрия заряда и оффлайн-устройства** (`modules/peripherals/settings_tab.py`):
  * Добавить колонки «Заряд (%)» и «Тип подключения» (BLE / HID / XInput) для онлайн-устройств.
  * Отображать сохранённые в конфиге оффлайн-устройства (`aliases`, `hidden_devices`) со статусом «Не в сети» для управления алиасами и разблокировки.

#### Запуск шагов 2.1–2.6:
```text
@fullstack-builder реализуй Этап 2 (2.1–2.6) из .md/setting_fix.md:
1. Пробрось audio_devices_provider / audio_manager в DeckSettingsTab (ui/main_window.py -> modules/deck/editor/settings_tab.py) без нарушения Sibling Isolation.
2. В AudioSettingsTab добавь кнопку "Обновить устройства" (включая QMediaDevices для звука панели) и пикер активных аудиосессий (grp_panel_sound уже перенесён).
3. В TelemetrySettingsTab замени текстовые ячейки warn_temp/crit_temp/accent_color на QSpinBox (валидация warn < crit) и QColorDialog, локализуй имена карточек.
4. В GeneralSettingsTab выдели grp_dimmer, подпиши X/Y/W/H у fallback_geometry и добавь "Заполнить из выбранного экрана".
5. В MediaSettingsTab добавь выбор default_url из сервисов, валидацию URL и кнопки вверх/вниз для tbl_services.
6. В PeripheralsSettingsTab добавь колонки заряда/типа подключения и отображение оффлайн-устройств из конфига.
Проверка: pytest tests/ и ruff check .
```

#### Pre-Flight проверка:
```text
@code-review проверь Этап 2 из .md/setting_fix.md: соблюдение Sibling Isolation (deck/audio), отсутствие Lost-Update между GeneralSettingsTab и AudioSettingsTab, 100% паритет RU/EN ключей и отсутствие хардкода строк.
```

---

### Этап 3. Рефакторинг `DuckMainSettingsTab` и новый UX-функционал
* **3.1. Замена `pinned_dock_apps` на чекбоксы / мультивыбор** (`modules/settings/center/duckmain_tab.py`):
  * Убрать ручной `QLineEdit` со списком через запятую.
  * Сделать список чекбоксов на базе `HOME_MODULES` + активных `tracked_apps`.
* **3.2. Компактная таблица `tracked_apps` + карточка деталей** (`modules/settings/center/duckmain_tab.py`):
  * Сократить `tbl_tracked` с 8 колонок до 3–4 (`Название`, `Процесс`, `Автотайлинг`, `В доке`).
  * Вынести редактирование `exe_path`, `tab_index`, `icon_path` (с превью иконки), `auto_tile` в карточку деталей выбранной строки.
* **3.3. Пикер запущенных окон и превью обоев** (`modules/settings/center/duckmain_tab.py`, `core/window_manager.py`):
  * Добавить в `core/window_manager.py` метод перечисления видимых пользовательских окон (HWND, title, process_name, exe_path).
  * В `DuckMainSettingsTab` добавить кнопку «Выбрать из запущенных окон» и мини-превью выбранных обоев.
* **3.4. «Тест экрана» и поиск по настройкам** (`modules/settings/center/general_tab.py`, `modules/settings/center/window.py`):
  * В `GeneralSettingsTab` добавить кнопку «Тест экрана» — кратковременный (`1.5–2с`) frameless-оверлей с номером и разрешением на выбранном `QScreen` (с обязательным `cleanup()`).
  * В `SettingsCenterWindow` добавить строку быстрого поиска (`QLineEdit`), фильтрующую/подсвечивающую группы (`QGroupBox`) с переключением на нужную вкладку.
* **3.5. Экспорт / Импорт профиля (`.zip`)** (`modules/settings/center/window.py`, `core/config_schema.py`):
  * Добавить экспорт/импорт `config.json` и конфигурации `DuckDeck` в `.zip` с валидацией через Pydantic и записью строго по `_resolve_config_path()`.

#### Запуск шагов 3.1–3.5:
```text
@frontend-ui-designer и @fullstack-builder реализуйте Этап 3 (3.1–3.5) из .md/setting_fix.md:
1. В duckmain_tab.py замените QLineEdit для pinned_dock_apps на чекбоксы (HOME_MODULES + tracked_apps), сократите tbl_tracked до 3-4 колонок с панелью деталей и превью иконки/обоев.
2. Добавьте метод перечисления видимых окон в core/window_manager.py и кнопку "Выбрать из запущенных окон" в duckmain_tab.py.
3. Добавьте "Тест экрана" в general_tab.py, быстрый поиск по параметрам и экспорт/импорт профиля (.zip) в SettingsCenterWindow с соблюдением Dark Obsidian v2 и _resolve_config_path().
Проверка: pytest tests/, tests/core/test_i18n_linter.py, ruff check .
```

#### Pre-Flight проверка:
```text
@code-review проверь Этап 3 из .md/setting_fix.md: отсутствие прямых вызовов WinAPI в UI/modules/settings, корректность cleanup() у оверлея теста экрана, безопасность импорта .zip в frozen-сборке и токены core/theme.py.
```

---

### Этап 4. Документация и Release DoD
* **4.1. Финальный прогон проверок**: `pytest tests/`, `ruff check .`, `pytest tests/core/test_i18n_linter.py` (100% PASS, 0 ошибок).
* **4.2. Обновление проектной документации**: актуализировать `.md/backend.md` (контракты `BaseSettingsTab`, `SettingsCenterWindow`, сигналы) и `.md/changelog.md` (секция `Added / Changed / Fixed`), при релизе синхронизировать версию в `pyproject.toml`.
* **4.3. Синхронизация памяти**: обновить слепок `architecture` в MCP Serena и `activeContext.md` / `progress.md` в Memory Bank.

#### Запуск этапа 4 (Документация и Release DoD):
```text
@git-release-master выполни Этап 4 (4.1–4.3) из .md/setting_fix.md:
1. Прогони pytest tests/, ruff check . и pytest tests/core/test_i18n_linter.py.
2. Обнови .md/backend.md, .md/changelog.md (и pyproject.toml при релизе).
3. Актуализируй память Serena (architecture) и Memory Bank (activeContext.md, progress.md) и подготовь Conventional Commit.
```
