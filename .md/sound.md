# Концепция универсального аудиодвижка и редактора звуков DuckDock

> **Статус:** Драфт архитектуры и плана реализации  
> **Выбранный стек:** Вариант А — `sounddevice` (PortAudio WASAPI) + `numpy` (+ `soundfile` / `miniaudio` для декодирования MP3/OGG/FLAC)  
> **Связанные модули:** `core/audio_engine/`, `core/config_schema.py`, `core/event_bus.py`, `modules/audio/`, `modules/deck/`

---

## 1. Цели и задачи

Объединить в одном ядре `core/audio_engine/` два сценария использования звука в DuckDock:
1. **Звуки интерфейса и нажатий (`UI SFX`):** нулевая задержка, предзагрузка в RAM, проигрывание событий (`tap`, `page_switch`, `success`, `error`, `peripherals_alert`), пользовательские `.wav`/`.mp3`/`.ogg`, обрезка (trim) и нормализация громкости.
2. **Универсальный саундборд (`Soundboard` + `Virtual Mic`):** воспроизведение клипов с кнопок макро-панели DuckDeck одновременно или раздельно:
   - в **Monitor** (наушники/колонки пользователя);
   - в **Virtual Mic** (в виртуальный микрофон, чтобы звук слышали собеседники в Discord, играх или OBS, **без потери голоса** с физического микрофона и **без попадания** туда кликов UI).

---

## 2. Принцип маршрутизации в Windows («звук в микрофон»)

На Windows user-mode приложение не может напрямую подмешивать звук в физический микрофон без драйвера уровня ядра. Поэтому используется стандартная схема **Software Mixer + Virtual Audio Cable (например, VB-Cable)**:

1. В системе устанавливается виртуальный кабель (`CABLE Input` для воспроизведения и `CABLE Output` как виртуальный микрофон для Discord/OBS).
2. Универсальный аудиодвижок DuckDock работает как **реалтайм-микшер**:
   - **Вход 1 (Capture):** физический микрофон пользователя.
   - **Вход 2 (RAM PCM):** активные дорожки саундборда (до 8 параллельных голосов) и звуки UI.
   - **Выход A (Monitor / Speakers):** `UI SFX` + `Soundboard (Monitor Send)` + *(опционально)* Sidetone.
   - **Выход B (Virtual Mic / `CABLE Input`):** `Mic Passthrough` + `Soundboard (Mic Send)`. Звуки кликов UI в этот выход **не попадают**.
3. **Graceful Fallback:** если виртуальный кабель не установлен или не выбран в настройках, движок не поднимает виртуальную шину и работает как обычный low-latency движок вывода на динамики.

---

## 3. Архитектура `core/audio_engine/`

Соблюдение законов модульности (`GEMINI.md` §6):
- **Dependency Rule:** движок живёт в `core/audio_engine/` и не импортирует ничего из `modules/` или `ui/`.
- **Sibling Isolation:** `modules/audio` и `modules/deck` не импортируют друг друга напрямую; настройки хранятся в `core/config_schema.py`, а обновления распространяются через `core/event_bus.py`.
- **Обратная совместимость:** `modules/deck/sound_engine.py` (`DeckSoundEngine`) сохраняет публичный API (`play_tap`, `play_page_switch`, `play_error`, `play_success`, `play_soundboard`, `stop_soundboard`, `preview_sound`, `cleanup`), делегируя выполнение в `core/audio_engine/`.

### Основные компоненты:
1. **`AudioAssetCache`**
   - Декодирует `.wav`, `.mp3`, `.ogg`, `.flac` в единый внутренний формат (`48000 Hz`, `float32`, `stereo`) в оперативной памяти.
   - Поддерживает обрезку (`trim_start_ms`, `trim_end_ms`), `fade_in/fade_out` (против щелчков) и индивидуальный `gain`.
   - Хранит импортированные пользовательские файлы в user-data каталоге (не в `sys._MEIPASS`), с fallback на стандартный семпл при удалении файла.
2. **`MixerCore` (3-Bus Mixer)**
   - **Шина `UI SFX`:** только на Monitor.
   - **Шина `Soundboard`:** раздельные посылы `monitor_gain` и `mic_gain`.
   - **Шина `Mic Passthrough`:** ring-buffer физического микрофона, `mic_mute`, `mic_gain`, опциональный Noise Gate.
   - Мягкий клиппинг (`np.clip` / `np.tanh`) при суммировании дорожек.
3. **`AudioRouter`**
   - Управляет потоками `sounddevice` (WASAPI): `monitor_stream` (`OutputStream`), опциональным `virtual_mic_stream` (`OutputStream`) и `mic_input_stream` (`InputStream`).
   - Корректно пересоздаёт потоки при смене устройства в настройках, `WM_DEVICECHANGE` и освобождает ресурсы в `cleanup()`.

---

## 4. Выбранный стек (Вариант А) и влияние зависимостей

| Библиотека | Назначение | Влияние на проект |
| :--- | :--- | :--- |
| **`numpy`** | Реалтайм-микширование буферов, ресемплинг, расчёт waveform для UI-редактора, клиппинг/лимитер | +~15–25 МБ к сборке PyInstaller (включая OpenBLAS, часть неиспользуемых модулей можно исключить в `.spec`), микширование в C без удержания GIL на длительных операциях. |
| **`sounddevice`** | Потоковый ввод/вывод через PortAudio (Windows WASAPI) | +~1–2 МБ (включает `portaudio` DLL). Даёт низкую задержку (10–20 мс) и прямой доступ к буферам. Требует учёта `collect_all` / бинарников в `DuckDock.spec` при необходимости. |
| **`soundfile`** *(или `miniaudio`)* | Декодирование WAV/FLAC/OGG/MP3 при загрузке в `AudioAssetCache` | `soundfile` (+`libsndfile` ~2–3 МБ) отлично читает WAV/FLAC/OGG/MP3 (в современных версиях). Альтернатива — `miniaudio` (~1 МБ, без внешних DLL). Декодирование выполняется один раз при загрузке/импорте, а не в audio-callback. |

### Ключевые технические последствия:
1. **Идентификаторы устройств (`sounddevice` vs `QMediaDevices`):** `sounddevice` оперирует индексами/именами PortAudio (MME/DirectSound/WASAPI), а текущие `AudioConfig.panel_sound_device_id` и `AudioSettingsTab` используют `QMediaDevices` ID. Понадобится единый маппер устройств (фильтр строго по **WASAPI** хост-API и сопоставление по имени/WASAPI-идентификатору).
2. **Потокобезопасность (Audio Callback Thread):** callback PortAudio не должен аллоцировать память под UI, вызывать Qt-виджеты или блокироваться на мьютексах/диске. Все взаимодействия между GUI и `MixerCore` — через lock-free / минимальные структуры или потокобезопасную очередь команд.
3. **PyInstaller (`DuckDock.spec`):** потребуется добавить `numpy`, `sounddevice` (и выбранный декодер) в `pyproject.toml`, `requirements.txt` и проверить упаковку нативных DLL (`_sounddevice_data`, `libsndfile`) в `DuckDock.spec`.
4. **Стабильность частоты дискретизации:** если физический микрофон работает на 44.1 кГц, а виртуальный кабель на 48 кГц, движок должен выполнять быстрый ресемплинг на лету (или принудительно открывать оба потока на 48 кГц в WASAPI shared mode).

---

## 5. Драфт-план реализации (Actionable Roadmap)

### Этап 1. Зависимости и ядро `core/audio_engine/`
1. Добавить `numpy`, `sounddevice`, `soundfile` (или `miniaudio`) в `pyproject.toml`, `requirements.txt` и `DuckDock.spec`.
2. Реализовать `AudioAssetCache` (декодирование, приведение к `48 kHz float32`, `trim`, расчёт амплитуд для waveform, безопасное хранение в user-data).
3. Реализовать `MixerCore` и `AudioRouter` (шины `UI SFX`, `Soundboard`, `Mic Passthrough`, WASAPI-потоки, `cleanup()`).
4. Адаптировать `modules/deck/sound_engine.py` как фасад над `core/audio_engine/`.

```text
#### Запуск шагов [1.1 - 1.4]:
@fullstack-builder реализуй Этап 1 из .md/sound.md:
1. Добавь зависимости Варианта А в pyproject.toml, requirements.txt и проверь hiddenimports/binaries в DuckDock.spec.
2. Создай core/audio_engine/ (AudioAssetCache, MixerCore, AudioRouter) с единым форматом 48kHz float32, поддержкой trim и 3-Bus маршрутизации.
3. Подключи modules/deck/sound_engine.py к core/audio_engine/ без поломки существующих контрактов и тестов.
4. Напиши unit-тесты на микширование, trim, fallback при отсутствии файла и cleanup() (с моками аудиоустройств).

#### Pre-Flight проверка:
@code-review проведи аудит Этапа 1:
Проверь отсутствие импортов modules/ в core/audio_engine/, потокобезопасность callback, корректность cleanup() и отсутствие записи в sys._MEIPASS.
```

### Этап 2. Конфигурация, шина событий и маршрутизация в микрофон
1. Расширить `AudioConfig` в `core/config_schema.py` полями для событий UI (`tap`, `page_switch`, `success`, `error`, настройки trim/gain) и виртуального микрофона (`virtual_mic_device_id`, `physical_mic_device_id`, `soundboard_to_mic_enabled`, `soundboard_mic_volume`, `mic_passthrough_enabled`).
2. Добавить сигналы `panel_sounds_updated` и `audio_routing_updated` в `core/event_bus.py`.
3. Поддержать автодетекцию виртуального кабеля (`CABLE Input`) и UI настройки маршрутизации в `modules/audio/settings_tab.py`.

```text
#### Запуск шагов [2.1 - 2.3]:
@fullstack-builder реализуй Этап 2 из .md/sound.md:
1. Расширь AudioConfig в core/config_schema.py с сохранением обратной совместимости config.json.
2. Добавь события маршрутизации и обновления звуков в core/event_bus.py.
3. Добавь в modules/audio/settings_tab.py выбор виртуального кабеля и балансов Monitor / Mic Out с локализацией RU/EN.
```

### Этап 3. Редактор звуков UI (`PanelSoundEditorDialog`) и локализация
1. Реализовать `PanelSoundEditorDialog` (открывается по `btn_panel_sound_settings` ⚙ в `AudioSettingsTab`):
   - Матрица событий (`tap`, `page_switch`, `success`, `error`) + выбор встроенных/пользовательских файлов + импорт + сброс.
   - Визуальный просмотр Waveform (по данным `AudioAssetCache`) и ползунки обрезки `Start / End` + индивидуальная громкость.
   - Предпрослушка на выбранном устройстве вывода.
2. Вынести все строки в `locales/ru.json` и `locales/en.json`, реализовать `retranslate_ui()` и `cleanup()`.
3. Исправить статический вызов `DeckSoundEngine` в `modules/deck/editor/widgets/button_property_form.py`.

```text
#### Запуск шагов [3.1 - 3.3]:
@frontend-ui-designer реализуй Этап 3 из .md/sound.md:
1. Создай PanelSoundEditorDialog с матрицей событий, waveform-инспектором и обрезкой Start/End на токенах core/theme.py.
2. Подключи его к btn_panel_sound_settings в modules/audio/settings_tab.py и реализуй retranslate_ui() + cleanup().
3. Обеспечь 100% паритет ключей в locales/ru.json и locales/en.json.

#### Pre-Flight проверка:
@code-review проведи аудит Этапа 3:
Проверь test_i18n_linter.py, отсутствие локальных hex-цветов и корректное освобождение аудиоресурсов.
```

### Этап 4. Тестирование, документация и Release DoD
```text
#### Запуск этапа 4 (Документация и Release DoD):
@git-release-master выполни Этап 4 из .md/sound.md:
1. Прогони pytest tests/, tests/core/test_i18n_linter.py и ruff check . (100% PASS).
2. Обнови .md/backend.md, .md/changelog.md, .md/toDo.md и версию в pyproject.toml.
3. Актуализируй слепок архитектуры в Serena и activeContext.md / progress.md в Memory Bank.
```

---

## 6. Verification Checklist
- [ ] `core/audio_engine/` изолирован от `modules/` и `ui/`.
- [ ] Реализованы 3 шины: `UI SFX` (только Monitor), `Soundboard` (Monitor + Virtual Mic), `Mic Passthrough` (Physical Mic -> Virtual Mic).
- [ ] Graceful fallback при отсутствии VB-Cable или удалении пользовательского файла.
- [ ] `DuckDock.spec`, `pyproject.toml` и `requirements.txt` синхронизированы с новыми зависимостями.
- [ ] `retranslate_ui()`, паритет `locales/ru.json` / `locales/en.json` и `cleanup()` соблюдены.
- [ ] `pytest tests/`, `tests/core/test_i18n_linter.py` и `ruff check .` проходят без ошибок.
