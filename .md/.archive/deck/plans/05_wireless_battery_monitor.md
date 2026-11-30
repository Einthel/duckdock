# План реализации: Модуль мониторинга заряда беспроводной периферии (`modules/peripherals/`)

> **Этап 1 — Шаг 5 (v2.0 Architecture)**  
> **Статус:** ✅ Завершено и верифицировано (`v0.6.4`–`v0.6.5`, архив)  
> **Архитектурный паттерн:** Выделенный Feature-модуль `modules/peripherals/` (по аналогии с `modules/media/`), публикация состояния в `core/event_bus.py`, переиспользуемые виджеты (`TouchModuleView`, `Qt.NoFocus`, `retranslate_ui()`) для `DeckButton`, `DeckInteractivePanel`, `ShowcaseView` и `SensorsView`.

---

## 1. Цель, ценность и архитектурные инварианты

Единый лёгкий модуль отслеживания заряда беспроводной периферии (мышь, наушники, клавиатура, геймпад) без установки тяжёлых фирменных комбайнов (Logitech G Hub, Razer Synapse, Armoury Crate), чьи данные и виджеты встраиваются во все ключевые поверхности DuckDock:
- **Кнопки DuckDeck (`DeckButton`):** `status_source='battery:<device_id_или_категория>'` с живым процентом и цветовой индикацией + действие по тапу (принудительный опрос или назначенный экшен).
- **Нижняя панель деки (`DeckInteractivePanel`):** компактные бейджи батарей в `DeckRightSection` (рядом с CPU/GPU) и выбор секции батареи в слотах TouchBar в редакторе `TouchbarSectionWidget`.
- **Первая страница (`ShowcaseView`):** компактная обзорная карточка активных устройств.
- **Мониторинг ПК (`SensorsView`):** расширенная секция с деталями (источник `pnp` / `gatt` / `xinput`, время обновления, ручной опрос, спящие/отключённые устройства).
- **Настройки (`SettingsCenter`):** вкладка конфигурации интервала опроса, порога алерта, звука, алиасов и скрытия устройств.

### Инварианты (`GEMINI.md`)
1. **Sibling Isolation:** `modules/peripherals/` не импортирует `modules/telemetry/`, `modules/deck/`, `ui/` напрямую. Вся коммуникация — строго через `core.event_bus.bus` и DTO.
2. **Stealth Focus:** все виджеты и кнопки наследуют `TouchModuleView` или выставляют `Qt.NoFocus`.
3. **Localization-First (RU/EN):** 100% ключей в `locales/ru.json` и `locales/en.json`, `retranslate_ui()`, `t()` / `tp()`, прохождение `tests/unit/test_i18n_linter.py`.
4. **Неблокирующий опрос и защита от утечек:** опрос WinAPI/BLE выполняется в фоновом потоке с закрытием всех хэндлов (`SetupDiDestroyDeviceInfoList`) и кэшированием (30–60 с).

---

## 2. Целевая структура модуля и контракты

```text
modules/peripherals/
├── __init__.py
├── models.py                  # Pydantic v2: PeripheralBatteryInfo, PeripheralsSnapshot, PeripheralsConfig
├── providers/
│   ├── __init__.py
│   ├── base.py                # Protocol/ABC BatteryProvider (расширяемый под HID++ и др.)
│   ├── pnp_provider.py        # SetupAPI DEVPKEY_Device_BatteryLevel
│   ├── gatt_provider.py       # Bluetooth LE GATT Battery Service
│   └── xinput_provider.py     # XInputGetBatteryInformation (геймпады)
├── service.py                 # PeripheralsService (фоновый QThread/таймер, дедупликация алертов, алиасы)
├── settings_tab.py            # Вкладка настроек для SettingsCenter (BaseSettingsTab)
└── widgets/
    ├── __init__.py
    ├── battery_badge_strip.py # Компактная полоса бейджей для DeckRightSection и TouchBar
    ├── battery_card.py        # Обзорная карточка для ShowcaseView
    └── battery_panel.py       # Расширенная панель для SensorsView (включая Offline/Sleep и Refresh)
```

### Ключевые контракты `EventBus` (`core/event_bus.py`)
- `peripherals_updated = Signal(list)` — список сериализованных `PeripheralBatteryInfo` (или snapshot `dict`).
- `peripherals_refresh_requested = Signal()` — запрос принудительного внеочередного опроса (от кнопок `DeckButton`, `SensorsView`, `SettingsCenter`).
- `peripherals_config_updated = Signal(dict)` — горячее обновление настроек (`PeripheralsConfig.model_dump()`).

### Модель данных (`modules/peripherals/models.py`)
- `PeripheralBatteryInfo`:
  - `device_id: str`
  - `name: str` (оригинальное имя из ОС)
  - `alias: Optional[str] = None` (пользовательское имя)
  - `category: Literal["mouse", "keyboard", "headset", "gamepad", "other"]`
  - `battery_percent: Optional[int]` (`0..100`)
  - `is_charging: bool = False`
  - `is_connected: bool = True` (`False` для спящих/отключённых устройств)
  - `source: Literal["pnp", "gatt", "xinput"]`
  - `last_seen_ts: float`
- `PeripheralsConfig` (в `modules/settings/config.py` как часть `AppConfig`):
  - `enabled: bool = True`
  - `poll_interval_sec: int = 45` (`15..300`)
  - `low_battery_threshold: int = 15` (`5..50`)
  - `alert_sound_enabled: bool = True`
  - `aliases: dict[str, str]` (`device_id -> alias`)
  - `categories: dict[str, str]` (`device_id -> category`)
  - `hidden_devices: list[str]`

---

## 3. Actionable Roadmap

### ✅ Этап 1. Фундамент модуля: модели, конфиг и шина событий — Выполнено (`v0.6.4`)

#### Шаг 1.1: Модели данных и конфигурация
1. Создать `modules/peripherals/models.py` с Pydantic v2 моделями `PeripheralBatteryInfo`, `PeripheralsSnapshot`, `PeripheralsConfig`.
2. Подключить `peripherals: PeripheralsConfig = Field(default_factory=PeripheralsConfig)` в `AppConfig` (`modules/settings/config.py`) с сохранением обратной совместимости со старыми `config.json`.
3. Добавить сигналы `peripherals_updated`, `peripherals_refresh_requested`, `peripherals_config_updated` в `core/event_bus.py`.

#### Шаг 1.2: Слой провайдеров сбора заряда (`providers/`)
1. Описать базовый контракт `BatteryProvider` (`providers/base.py`: `name`, `is_supported()`, `poll() -> list[PeripheralBatteryInfo]`).
2. Реализовать `PnPBatteryProvider` (`providers/pnp_provider.py` через `SetupAPI` / `DEVPKEY_Device_BatteryLevel` с обязательным `SetupDiDestroyDeviceInfoList`).
3. Реализовать `XInputBatteryProvider` (`providers/xinput_provider.py` через `XInputGetBatteryInformation` для 0..3 слотов).
4. Реализовать `GattBatteryProvider` (`providers/gatt_provider.py` для Bluetooth LE GATT Battery Service с безопасным fallback при отсутствии BLE-стека).
5. Написать unit-тесты с моками WinAPI/BLE в `tests/modules/test_peripherals_providers.py`.

#### Шаг 1.3: Сервис опроса, кэш спящих устройств и алерты (`service.py`)
1. Реализовать `PeripheralsService` (фоновый `QThread` / неблокирующий цикл по `poll_interval_sec`).
2. Реализовать трекинг состояния `is_connected`: при пропадании устройства оно помечается `is_connected=False` с сохранением последнего `battery_percent` и `last_seen_ts`.
3. Применение пользовательских `aliases`, `categories` и фильтра `hidden_devices` из `PeripheralsConfig`.
4. Однократное оповещение при `battery_percent <= low_battery_threshold` и `not is_charging` через `bus.deck_notification` (+ звук при `alert_sound_enabled=True`) с защитой от повторов до восстановления заряда выше порога.
5. Написать тесты сервиса в `tests/modules/test_peripherals_service.py`.

#### Запуск этапа 1 (шаги 1.1–1.3):
```text
@fullstack-builder реализуй Этап 1 из .md/deck/plans/05_wireless_battery_monitor.md:
1. Создай modules/peripherals/models.py, добавь PeripheralsConfig в modules/settings/config.py и сигналы в core/event_bus.py.
2. Реализуй providers/ (base, pnp_provider, xinput_provider, gatt_provider) с graceful degradation.
3. Реализуй PeripheralsService (фоновый опрос, кэш спящих устройств, однократный алерт <= порога) и покрой тестами tests/modules/test_peripherals_providers.py и test_peripherals_service.py.
```

#### Pre-Flight проверка этапа 1:
```text
@code-review проведи аудит Этапа 1:
Проверь отсутствие утечек хэндлов WinAPI (SetupDiDestroyDeviceInfoList), неблокирующий фоновый опрос, отсутствие прямых импортов соседних модулей (Sibling Isolation) и корректность дедупликации алертов.
```

---

### ✅ Этап 2. Библиотека переиспользуемых виджетов и интеграция в экраны — Выполнено (`v0.6.4`)

#### Шаг 2.1: Локализация и базовый стиль индикации
1. Добавить ключи `peripherals.*` в `locales/ru.json` и `locales/en.json` (категории устройств, статусы зарядки/сна, источники `PnP`/`GATT`/`XInput`, текст алерта, подсказки).
2. Вынести общую логику цветовой индикации (`> 40%` зелёный, `16–40%` жёлтый, `<= 15%` красный, зарядка `⚡`) и иконок категорий в единый helper внутри `modules/peripherals/widgets/`.

#### Шаг 2.2: Расширенная панель в `SensorsView` (`widgets/battery_panel.py`)
1. Создать `PeripheralsSensorsWidget(TouchModuleView)` с `Qt.NoFocus` и `retranslate_ui()`:
   - отображение активных и спящих/отключённых (`is_connected=False`) устройств;
   - источник данных (`pnp`/`gatt`/`xinput`), время последнего обновления, кнопка ручного опроса (`bus.peripherals_refresh_requested.emit()`).
2. Встроить виджет в `modules/telemetry/view.py` (`SensorsView`) с подпиской на `bus.peripherals_updated` (без импорта логики сбора — только отображение через виджет/DTO и `EventBus`).

#### Шаг 2.3: Обзорная карточка в `ShowcaseView` (`widgets/battery_card.py`)
1. Создать `PeripheralsShowcaseCard(TouchModuleView)` с `Qt.NoFocus` и `retranslate_ui()`:
   - фильтрация: показывать только подключённые (`is_connected=True`) и не скрытые устройства;
   - компактный список: иконка категории + имя/алиас + `%` + индикатор зарядки (и пустое состояние, если устройств нет).
2. Встроить карточку в сетку `ui/showcase_view.py`.
3. Написать UI-тесты для `SensorsView` и `ShowcaseView` в `tests/ui/test_peripherals_views.py`.

#### Запуск этапа 2 (шаги 2.1–2.3):
```text
@fullstack-builder реализуй Этап 2 из .md/deck/plans/05_wireless_battery_monitor.md:
1. Добавь ключи peripherals.* в locales/ru.json и locales/en.json.
2. Создай переиспользуемые виджеты battery_panel.py и battery_card.py (TouchModuleView, Qt.NoFocus, retranslate_ui()).
3. Встрой виджеты в modules/telemetry/view.py и ui/showcase_view.py через EventBus и покрой тестами tests/ui/test_peripherals_views.py.
```

#### Pre-Flight проверка этапа 2:
```text
@code-review проведи аудит Этапа 2:
Проверь Qt.NoFocus на всех виджетах и кнопках, отписку от EventBus при cleanup(), 100% паритет RU/EN ключей и прохождение tests/unit/test_i18n_linter.py.
```

---

### ✅ Этап 3. Интеграция в DuckDeck (кнопки, нижняя панель и редактор) — Выполнено (`v0.6.4`)

#### Шаг 3.1: Живые тайлы в кнопках `DeckButton` (`status_source`)
1. Расширить обработку `status_source` в `modules/deck/models.py` и `modules/deck/widgets/deck_button.py` поддержкой формата:
   - `battery:<device_id>` — конкретное устройство;
   - `battery:category:<mouse|headset|keyboard|gamepad>` — активное устройство категории;
   - `battery:lowest` — устройство с минимальным зарядом.
2. Отображать иконку/процент/цвет в `DeckButton.lbl_status` при `bus.peripherals_updated`.
3. Добавить в `modules/deck/presets.py` и `ActionDispatcher` пресет действия `peripherals_refresh` (принудительный опрос по тапу) и возможность привязать `status_source` к любому действию кнопки.

#### Шаг 3.2: Интеграция в `DeckInteractivePanel` и `TouchbarSectionWidget`
1. Создать компактный виджет `BatteryBadgeStrip` (`modules/peripherals/widgets/battery_badge_strip.py`, `Qt.NoFocus`): отображает до 3–4 активных устройств в виде мини-бейджей (`🖱 82%`, `🎧 45%`).
2. Встроить `BatteryBadgeStrip` в среднюю/верхнюю зону `DeckRightSection` (`modules/deck/widgets/interactive_panel.py`) рядом с `CPU`/`GPU` (скрывая отключённые устройства).
3. Добавить тип секции `"peripherals"` в `TouchbarSectionWidget` (`modules/deck/editor/widgets/touchbar_section.py`) и форму настройки в `touchbar_property_forms.py`, чтобы пользователь мог выбирать виджет батареи в слотах TouchBar из редактора Деки.
4. Написать тесты для `DeckButton` (`status_source='battery:...'`) и `DeckInteractivePanel` в `tests/ui/test_deck_peripherals.py`.

#### Запуск этапа 3 (шаги 3.1–3.2):
```text
@fullstack-builder реализуй Этап 3 из .md/deck/plans/05_wireless_battery_monitor.md:
1. Поддержи status_source='battery:...' и пресет обновления в modules/deck/models.py, presets.py и deck_button.py.
2. Создай BatteryBadgeStrip и встрой в DeckRightSection (modules/deck/widgets/interactive_panel.py) и TouchbarSectionWidget (редактор Деки).
3. Напиши тесты tests/ui/test_deck_peripherals.py.
```

#### Pre-Flight проверка этапа 3:
```text
@code-review проведи аудит Этапа 3:
Проверь отсутствие конфликтов со свайпами DeckSwipeDetector, Stealth Focus (Qt.NoFocus) и чистоту интеграции с редактором DuckDeck.
```

---

### ✅ Этап 4. Вкладка настроек `SettingsCenter` и финальная верификация — Выполнено (`v0.6.4`–`v0.6.5`)

#### Шаг 4.1: Вкладка настроек в `SettingsCenter` (`settings_tab.py`)
1. Создать `PeripheralsSettingsTab(BaseSettingsTab)` в `modules/peripherals/settings_tab.py` с `Qt.NoFocus` и `retranslate_ui()`:
   - переключатель включения, слайдер/спинбокс интервала опроса (`15–300 с`), порога оповещения (`5–50%`), тумблер звука;
   - список обнаруженных устройств с полями редактирования алиаса, выбора категории (`mouse` / `keyboard` / `headset` / `gamepad` / `other`) и чекбоксом «Скрыть устройство»;
   - кнопка «Обновить сейчас».
2. Зарегистрировать вкладку `"peripherals"` в `modules/settings/center/window.py` (`SettingsCenter`).
3. Подключить сохранение в `config.json` и эмиссию `bus.peripherals_config_updated`.

#### Шаг 4.2: Финальный прогон и Definition of Done
1. Прогнать полный набор тестов `pytest tests/` (100% PASS).
2. Прогнать линтер локализации `pytest tests/unit/test_i18n_linter.py` (0 хардкода, 100% паритет RU/EN).
3. Проверить чеклист релиза по `GEMINI.md`: `pyproject.toml`, `.md/changelog.md`, `.md/backend.md`, памяти Serena и Memory Bank.

#### Запуск этапа 4 (шаги 4.1–4.2):
```text
@fullstack-builder реализуй Этап 4 из .md/deck/plans/05_wireless_battery_monitor.md:
1. Создай modules/peripherals/settings_tab.py и зарегистрируй вкладку в modules/settings/center/window.py.
2. Добавь локализацию настроек в locales/ru.json и locales/en.json.
3. Запусти pytest tests/ и tests/unit/test_i18n_linter.py и убедись в 100% PASS.
```

#### Pre-Flight проверка этапа 4:
```text
@code-review проведи финальный аудит всех этапов:
Проверь выполнение всех инвариантов GEMINI.md (Stealth Focus, Sibling Isolation, RU/EN паритет, отсутствие утечек WinAPI).
```
