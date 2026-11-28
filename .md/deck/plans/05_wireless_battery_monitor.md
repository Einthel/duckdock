# План реализации: Монитор беспроводной периферии (`HID / Bluetooth Battery`)

> **Этап 1 — Шаг 5**  
> **Статус:** Проектирование  
> **Затрагиваемые модули:** `modules/telemetry/` (расширение) или `modules/peripherals/`, `core/event_bus.py`, `locales/*.json`

---

## 1. Цель и ценность

Отображение заряда батареи беспроводной периферии (мышь, наушники, клавиатура, геймпад) прямо на 7" экране без установки тяжёлых фирменных комбайнов (Logitech G Hub, Razer Synapse, Armoury Crate):
- Мониторинг стандартных **Bluetooth GATT Battery Service** устройств и **Windows PnP / HID Battery Properties** (`DEVPKEY_Device_BatteryLevel` / XInput battery);
- Предупреждение в `NotificationTicker`, когда заряд устройства падает ниже порога (например, `<= 15%`).

---

## 2. Архитектура и контракты

### 2.1. Размещение и изоляция
- Логично реализовать как выделенный провайдер `modules/telemetry/battery_monitor.py` с отображением в отдельной секции/карточке `SensorsView` (или переключение режима карточки), чтобы не перегружать сайдбар лишней иконкой, но сохранить строгую модульность.

### 2.2. Источники данных о батарее (`modules/telemetry/battery_monitor.py`)
1. **Windows PnP Device Properties (SetupAPI / Ctypes):** чтение `DEVPKEY_Device_BatteryLevel` (или WMI `Win32_Battery` / Bluetooth LE PnP nodes) — работает для большинства современных Bluetooth/USB-радио донглов и геймпадов (Xbox/DualSense).
2. **XInput API (`XInputGetBatteryInformation`):** нативный WinAPI-вызов для геймпадов (уровень: Empty / Low / Medium / Full).
3. **Graceful Degradation:** при отсутствии поддерживаемых устройств или ошибке WinAPI модуль возвращает пустой список без падений и без спама в логах.
4. **Интервал опроса:** редкий опрос (раз в 30–60 секунд в фоновом `QThread` / `TelemetryWorker`), чтобы не создавать нагрузку на USB/Bluetooth стек во время игр.

### 2.3. Модели (`modules/telemetry/models.py`)
Pydantic v2 схема:
- `PeripheralBatteryInfo`: `device_id: str`, `name: str`, `category: Literal["mouse", "keyboard", "headset", "gamepad", "other"]`, `battery_percent: Optional[int]` (`0..100`), `is_charging: bool = False`, `source: Literal["pnp", "xinput", "gatt"]`.
- Расширение `TelemetrySnapshot`: добавление поля `peripherals: List[PeripheralBatteryInfo] = Field(default_factory=list)`.

### 2.4. UI и уведомления
- Компактная панель/виджет в `SensorsView` (`TouchModuleView`, `Qt.NoFocus`): иконка типа устройства, имя, процент заряда с цветовой индикацией (`> 40%` зелёный, `16–40%` жёлтый, `<= 15%` красный).
- Однократное уведомление при падении заряда ниже `15%` через `bus.deck_notification` (с защитой от повторов на каждом опросе).
- Полная локализация RU/EN (`locales/ru.json`, `locales/en.json`).

---

## 3. Actionable Roadmap

### Шаг 5.1: Сборщик батарей `BatteryMonitor` и расширение `TelemetrySnapshot`
1. Добавить `PeripheralBatteryInfo` в `modules/telemetry/models.py` и поле `peripherals` в `TelemetrySnapshot`.
2. Реализовать `modules/telemetry/battery_monitor.py` (SetupAPI PnP `DEVPKEY_Device_BatteryLevel` + XInput fallback, кэширование с интервалом 30–60 с).
3. Интегрировать в `TelemetryWorker` без блокировки основного цикла 1000 мс.
4. Написать unit-тесты с моками WinAPI в `tests/modules/test_battery_monitor.py`.

#### Запуск шага 5.1:
```text
@fullstack-builder реализуй шаг 5.1 из .md/plans/05_wireless_battery_monitor.md:
1. Расширь modules/telemetry/models.py моделью PeripheralBatteryInfo.
2. Создай modules/telemetry/battery_monitor.py с поддержкой PnP/XInput и безопасным редким опросом.
3. Интегрируй в TelemetryWorker и покрой тестами tests/modules/test_battery_monitor.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 5.1:
Проверь отсутствие утечек хэндлов WinAPI (SetupDiDestroyDeviceInfoList), неблокирующий опрос и корректность fallback на системах без беспроводной периферии.
```

---

### Шаг 5.2: UI-виджет в `SensorsView`, порог уведомлений и локализация
1. Добавить карточку/блок отображения периферии в `modules/telemetry/view.py` с `Qt.NoFocus` и `retranslate_ui()`.
2. Реализовать логику однократного оповещения при низком заряде (`<= 15%`) через `bus.deck_notification`.
3. Добавить ключи `telemetry.peripherals.*` в `locales/ru.json` и `locales/en.json`.
4. Написать UI-тесты в `tests/ui/test_sensors_peripherals.py`.

#### Запуск шага 5.2:
```text
@fullstack-builder реализуй шаг 5.2 из .md/plans/05_wireless_battery_monitor.md:
1. Добавь отображение заряда периферии в modules/telemetry/view.py с цветовой индикацией и алертом при <= 15%.
2. Обеспечь RU/EN локализацию и Qt.NoFocus.
3. Прогони pytest tests/ и tests/unit/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 5.2:
Проверь Stealth Focus, отсутствие спама уведомлениями, 100% паритет RU/EN ключей и прохождение test_i18n_linter.py.
```
