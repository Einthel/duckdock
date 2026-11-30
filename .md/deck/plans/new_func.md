# Бэклог идей и новых функций DuckDock / TouchWM

> **Статус:** Активный бэклог (частично выполнен: п. 1.1 в `v0.6.3`, п. 1.7 в `v0.6.4`, п. 2.2 `eCapture` в `v0.6.2`)  
> **Базовая версия проекта:** v0.6.1 (актуализировано на v0.7.0)  
> **Ключевая ценность:** 7" сенсорный экран (`1024×600`) + Stealth Focus (`WS_EX_NOACTIVATE`) + `EventBus` + изоляция на iGPU — управление системой, медиа и автоматизацией без `Alt+Tab` и потери фокуса на основном 27" мониторе.

---

## 1. Новые самостоятельные модули (вкладки сайдбара `944×600`)

### 1.1. Universal Media & SMTC Hub (`modules.media`) — ✅ Выполнено (`v0.6.3`)
- **Статус:** Реализовано ([01_universal_media_smtc.md](file:///d:/Projects_X/duckdock/.md/.archive/deck/plans/01_universal_media_smtc.md)).
- **Идея:** Интеграция с **Windows System Media Transport Controls (SMTC)** через WinRT (`GlobalSystemMediaTransportControlsSessionManager`).
- **Зачем:** `MiniMediaBar` в сайдбаре и медиа-пульт в `DeckInteractivePanel` смогут отображать текущий трек/обложку и управлять воспроизведением (**Spotify, Яндекс Музыка, VLC, браузеры** на основном экране), даже если встроенная вкладка YouTube закрыта.
- **Дополнительно:** Переключатель веб-сервисов внутри `modules.media` (YouTube, Twitch, Kick, Spotify Web) на базе существующего `WebProfileManager` + `AdBlockInterceptor` (iGPU).

### 1.2. Менеджер буфера обмена и быстрых сниппетов (Touch Clipboard)
- **Идея:** Сенсорная история последних 10–20 копирований (текст, пути, команды, шаблоны ответов) + закреплённые сниппеты.
- **Механика:** Тап по карточке отправляет текст или эмулирует `Ctrl+V` в активное окно на 27" экране через `SendInput` (без перехвата фокуса).

### 1.3. OBS Studio / Streaming Deck
- **Идея:** Отдельная вкладка с управлением OBS Studio через `obs-websocket`.
- **Функционал:** Сетка сцен, кнопки `REC` / `STREAM` / `Replay Buffer`, таймер эфира, индикатор пропущенных кадров, отдельные слайдеры аудиодорожек (микрофон / игра / музыка).

### 1.4. Smart Home & RGB Hub
- **Идея:** Полноценная тач-панель поверх уже существующего `http_client.py` (Home Assistant / OpenRGB / WLED), чтобы не занимать слоты макро-панели DuckDeck.
- **Функционал:** Карточки освещения, сцен, умных розеток, климата в комнате и управления RGB-подсветкой рабочего места.

### 1.5. Focus Timer / Pomodoro & Таймеры
- **Идея:** Сенсорные таймеры для работы (Pomodoro), сборки проектов или бытовых задач.
- **Интеграция:** Звуковое оповещение через `DeckSoundEngine` и уведомление в `NotificationTicker` без всплывающих окон, отбирающих фокус.

### 1.6. Window & Gaming Mode Controller
- **Идея:** Использование `core.window_manager` и `ProcessWatcher` для управления окнами основного 27" монитора.
- **Функционал:**
  - Быстрые раскладки окон (Snap 50/50, 70/30, «свернуть всё кроме активного»);
  - Кнопка **Game Mode**: переключение плана питания Windows на High Performance, приглушение мессенджеров, включение диммера на 7" экране.

### 1.7. Монитор беспроводной периферии (HID / Bluetooth Battery) — ✅ Выполнено (`v0.6.4`)
- **Статус:** Реализовано ([05_wireless_battery_monitor.md](file:///d:/Projects_X/duckdock/.md/.archive/deck/plans/05_wireless_battery_monitor.md)).
- **Идея:** Отслеживание уровня заряда беспроводной мыши, наушников, клавиатуры и геймпада без запуска тяжёлых фирменных утилит (G Hub / Synapse и др.).

---

## 2. Развитие существующих модулей

### 2.1. DuckDeck (`modules.deck` и `modules.deck.editor`)
- **Контекстные авто-профили (`switch_profile`):**
  - В `ActionPresetsRegistry` уже есть заготовка под `switch_profile`, а в ядре — `ProcessWatcher`.
  - Автоматическое переключение страницы DuckDeck в зависимости от активного окна на 27" экране (VS Code → Git/терминал; игра → Discord mute / Replay Buffer / аудио; браузер → табы и медиа).
- **Полноценный `MacroSequencer` (`macro_sequence`):**
  - Вывод из статуса `WIP`: цепочки из 8 базовых примитивов с задержками (`delay_ms`).
  - Пример: «Старт работы» → переключить аудио на наушники → запустить IDE → открыть локальный URL → выставить диммер.
- **Вариативные жесты на кнопке (Long-Press / Double-Tap):**
  - Короткий тап — основное действие, долгое удержание (~500 мс) — альтернативное действие или мини-меню выбора.
- **Живые тайлы (`status_source`):**
  - Отображение динамического состояния прямо на кнопке `174×168`: статус записи OBS, активный VPN/IP, пинг до сервера, обратный отсчёт таймера, текущая нагрузка CPU/GPU.
- **Доведение редактора `DeckEditorWindow`:**
  - Реализация отключённых пунктов контекстного меню ячейки (`copy` / `cut` / `paste` / `duplicate`);
  - Поддержка вложенных папок (`folder_back`);
  - Экспорт и импорт профилей в `.zip` (конфиг деки + кастомные иконки + `deck_custom_library.json`).

### 2.2. Аудиомикшер (`modules.audio`)
- **Live VU-метр (пикметр):** визуальная полоска уровня сигнала для микрофона и мастер-канала в реальном времени.
- **Аудио-сцены (Пресеты в 1 тап):** например, *«Ночь»* (наушники, мастер 35%, браузер 50%), *«Созвон»* (приглушить всё кроме браузера/Discord/Meet), *«Колонки»*.
- ✅ **Секция устройств записи (`eCapture`) — Выполнено (`v0.6.2`):** переключение активного микрофона и слайдер его уровня усиления (реализовано в `AudioSettingsTab`, `AudioManager` и `device_switcher.py`).

### 2.3. Телеметрия (`modules.telemetry`)
- **Пороговые алерты:** подсветка/пульсация карточки в `SensorsView` и алерт в `NotificationTicker` при перегреве (GPU Hotspot > 90 °C), нехватке места на NVMe или скачке пинга.
- **Сетевой трафик по процессам:** быстрый просмотр, какой процесс нагружает сеть во время игры или созвона.
- **Сессионная статистика (Min / Avg / Max):** агрегация температур и загрузки CPU/GPU за последние 30–60 минут.

---

## 3. Системные фичи оболочки (`core/` и `ui/`)

- **Ambient / Night Clock Mode:** при простое ПК или по кнопке блокировки экран переходит в тёмный OLED-режим с крупными часами, датой, текущим треком, мини-температурой CPU/GPU и затемнением через `DimmerOverlay`.
- **Аппаратная яркость мониторов (DDC/CI):** ползунок управления яркостью/контрастом 27" и 7" экранов прямо из сайдбара или настроек.
- **Лёгкая система пользовательских плагинов (`plugins/`):** загрузка сторонних вкладок, наследующих `TouchModuleView` и работающих через `EventBus` (статус Docker, задачи Todoist/Linear, курсы валют и т.д.).

---

## 4. Архитектурные требования при реализации (из `GEMINI.md`)

При переходе к проектированию любой выбранной фичи обязательно учитываются инварианты:
1. **Stealth Focus:** `TouchModuleView` + `Qt.NoFocus`, отсутствие перехвата фокуса у 27" экрана.
2. **Modularity Laws:** строгая изоляция соседних модулей (`modules/*` общаются только через `core.event_bus.bus` и DTO).
3. **Localization-First (RU/EN):** 100% паритет ключей в `locales/ru.json` и `locales/en.json`, `retranslate_ui()`, отсутствие хардкода строк в UI (проверка через `test_i18n_linter.py`).

---

## 5. AirPods Pro Battery Monitor (Apple AAP / BLE Beacon)

> **Статус:** Идея (будущий спринт)  
> **Дата фиксации:** 2026-11-29  
> **Устройство:** AirPods Pro — Einthel (`DC:80:84:D2:8A:63`)

### Суть

Добавить `AppleAAPBatteryProvider` в `modules/peripherals/providers/aap_provider.py` для получения заряда левого наушника, правого наушника и кейса AirPods Pro и отображения в `BatteryPanel` / `BatteryBadgeStrip`.

### Почему стандартные пути не работают

- **`DEVPKEY_Device_BatteryLevel` (PnP)** — не экспонируется для AirPods через стандартный Bluetooth-стек Windows.
- **GATT Battery Service (`0x180F`)** — Apple не реализует стандартный BLE Battery Service на AirPods.
- Apple передаёт данные о заряде через проприетарный **AAP-протокол** (Apple Accessory Protocol).

### Технические детали

- В системе виден узел `BTHENUM\{74EC2172-0BAD-4D0...}` (AAP Server) — это точка входа для RFCOMM-соединения.
- BLE-реклама содержит `manufacturer_specific_data` с vendor ID `0x004C` (Apple) и закодированным зарядом (используется в *AirPodsDesktop* / *MagicPods*).

### Протоколы (выбрать один при реализации)

| # | Метод | Плюсы | Минусы |
|---|-------|--------|--------|
| 1 | **BLE Advertisement sniffing** (`0x004C` Manufacturer Specific Data) | Пассивный, не требует подключения, не мешает звуку | Требует BLE-адаптер, `bleak >= 0.21`, декодирование проприетарного формата Apple |
| 2 | **Apple AAP / RFCOMM** (`{74EC2172-0BAD-4D0...}`) | Активный запрос, точные данные (L/R/Case%) | Требует reverse-engineering протокола (RFC 5389, частично открыт в *OpenPods*) |

> [!TIP] Рекомендуется начать с **BLE Advertisement sniffing** — этот путь открыт и задокументирован в проектах *AirPodsDesktop* и *MagicPods*. RFCOMM оставить на следующую итерацию.

### Задачи для реализации

1. **`providers/aap_provider.py`** — реализовать `AppleAAPBatteryProvider(BatteryProvider)` с `source="aap"`.
   - Метод `poll_once()` → `List[PeripheralDevice]` с тремя позициями: `aap:left`, `aap:right`, `aap:case`.
   - Использовать `bleak` (async BLE) или `winrt.windows.devices.bluetooth.advertisement` (нативный WinRT).
2. **`models.py`** — добавить `source: Literal[..., "aap"]` в `PeripheralDevice`.
3. **`locales/ru.json` / `locales/en.json`** — добавить ключи:
   - `peripherals.source.aap` → `"Apple AAP"` / `"Apple AAP"`
   - `peripherals.device.airpods_left` → `"Левый наушник"` / `"Left Earphone"`
   - `peripherals.device.airpods_right` → `"Правый наушник"` / `"Right Earphone"`
   - `peripherals.device.airpods_case` → `"Кейс"` / `"Case"`
4. **`PeripheralsService`** — подключить `AppleAAPBatteryProvider` стандартным путём (список `_providers`).
5. **Тесты** — добавить в `tests/modules/test_peripherals_providers.py` suite с mock-BLE reader.

### Ссылки и источники

- [AirPodsDesktop (GitHub)](https://github.com/SpriteOvO/AirPodsDesktop) — C++ реализация BLE-снифинга `0x004C`
- [MagicPods (GitHub)](https://github.com/nicklvsa/magic-pods) — Python-прототип
- [OpenPods Protocol Docs](https://github.com/adolfintel/OpenPods/blob/master/PROTOCOL.md) — частичная документация AAP
