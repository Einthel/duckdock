# План реализации: Модуль управления туннелем DuckHapp (`modules.duck_happ`) и базовый мониторинг IP (`Telemetry`)

> **Статус:** Утверждённый драфт-план (с учётом рецензии архитектуры)
> **Затрагиваемые модули:**
>
> - `core/network_info.py` (новый), `core/event_bus.py`, `core/module_registry.py`, `core/config_schema.py`, `core/window_manager.py`
> - `modules/telemetry/` (`models.py`, `worker.py`, `widgets/network_card.py`)
> - `modules/duck_happ/` (новый: `models.py`, `platform/happ_bridge.py`, `service.py`, `view.py`, `widgets/power_button.py`, `settings_tab.py`)
> - `ui/carplay_dock.py`, `ui/home_view.py`, `ui/main_window.py`
> - `modules/deck/` (`models.py`, `executors.py`, `presets.py`, `widgets/deck_button.py`, `widgets/right_section.py`, `view.py`)
> - `locales/ru.json`, `locales/en.json`

---

## 1. Цель и результаты исследования среды (Discovery)

### 1.1. Контекст задачи

Окно десктопного клиента **Happ** (`Qt6 Quick`) не рассчитано на узкий сенсорный экран (`920×600` / `1024×600`): интерфейс обрезается, а элементы управления слишком мелкие для касаний.
Цель — создать нативный сенсорный модуль **`DuckHapp`** (`modules/duck_happ/`, `module_id="duckhapp"`), визуально повторяющий тёмную эстетику самого Happ (рис. 1 и рис. 2), с отображением текущего внешнего IP (на базе общего сервиса `core/network_info.py` и `Telemetry`), кнопками быстрого пинга и обновления подписки, а также интеграцией в **HomeView**, **CarPlayDock** (под часами) и **DuckDeck**.

### 1.2. Наблюдаемая архитектура Happ в Windows

1. **Процессы:**
   - `C:\Program Files\FlyFrogLLC\Happ\Happ.exe` — Qt6 QML GUI (в свёрнутом состоянии работает в системном трее без видимого top-level окна).
   - `C:\Program Files\FlyFrogLLC\Happ\happd.exe` — привилегированный демон управления TUN-адаптером и 17 WFP-фильтрами.
   - `C:\Program Files\FlyFrogLLC\Happ\core\xray.exe` — прокси-ядро, слушающее локальные порты `10808` / `10809`.
2. **Сетевой интерфейс и логи:**
   - При активном туннеле в системе поднят адаптер **`happ-default-tun`** (`SocksTunnel Tunnel`, `Status: Up`) и запущен `xray.exe`.
   - Демон `happd` ведёт журнал `C:\ProgramData\Happ\logs\happd.log`.
3. **Хранилище и реестр:**
   - В `HKCU\Software\Happ\OrganizationDefaults\Preferences` в открытом виде хранятся:
     - `lastServerName` (например, `Steal`), `lastServerHost`, `lastServerPort`, `lastServerGuid`
     - `lastSubscription`
     - `screenIndex`, `windowX`, `windowY`, `windowWidth`, `windowHeight`, `windowVisibility`
   - База подписок `C:\Users\nexus\AppData\Local\Happ\subs.db` (`subscriptions(version, data, tag, updated_at)`) хранит `data` в **зашифрованном BLOB**.
   - Зарегистрирована URL-схема `happ://` (`HKEY_CLASSES_ROOT\happ`).

### 1.3. Архитектурные решения

1. **Единый источник текущего IP (`core/network_info.py` — соблюдение Sibling Isolation):**
   - По закону **Sibling Isolation** (`GEMINI.md`) `modules/duck_happ` **не импортирует** `modules/telemetry`.
   - Низкоуровневый сервис определения внешнего (публичного) и локального IP размещается в слое **`core/network_info.py`** (неблокирующий фоновый запрос с кэшем, таймаутом `2.5 сек` и цепочкой fallback-эндпоинтов: `https://api.ipify.org`, `https://icanhazip.com`, `https://ifconfig.me/ip`).
   - `TelemetryWorker` обновляет `public_ip` раз в `60 сек` и выводит его в `NetworkCard`.
   - `DuckHappService` подписывается на `bus.network_info_updated` и принудительно инициирует внеочередной опрос `NetworkInfoService` через `1.5 сек` после смены состояния туннеля (`Up <-> Down`), чтобы новый IP отображался мгновенно в `DuckHapp`, `Telemetry` и `DeckInteractivePanel`.
2. **Управление туннелем и подписками (`HappBridge`):**
   - **Статус туннеля (100% надёжно):** мониторинг `happ-default-tun` (`psutil.net_if_stats()`) + процесс `xray.exe` (`create_time()` для точного таймера сессии `HH:MM:SS`) + чтение `lastServerName` / `lastSubscription` из реестра.
   - **Вкл / Выкл туннеля:** UIA / Win32 Bridge к окну/трею `Happ.exe` с сохранением фокуса через `FocusGuardian`.
   - **Пинг (нативный, без окна Happ):** асинхронный замер TCP/HTTP-задержки до `lastServerHost:lastServerPort` или контрольного узла через локальный SOCKS5-порт `127.0.0.1:10808` (при активном туннеле) / прямой пинг (при отключённом).
   - **Обновление подписки:** так как `subs.db` зашифрована, кнопка вызывает действие обновления подписки через `HappBridge` (UIA-клик по кнопке обновления в окне `Happ.exe`; при недоступности UIA — открытие `Happ.exe` на основном экране).
   - **Открытие Happ на основном экране:** поиск HWND `Happ.exe` (или активация из трея), отвязка от 2-го монитора, перенос на `QGuiApplication.primaryScreen()`, `SW_RESTORE` + `SetForegroundWindow` через `core.window_manager.WindowManager`.

---

## 2. Визуализация интерфейса

### 2.1. Экран модуля `DuckHappView` (920×600 px, `TouchModuleView`)

```text
+------------------------------------------------------------------------------------------+
|  [DuckHappView 920x600]                                        Фон: #11131a -> #181b26   |
|                                                                                          |
|   +-----------------------------------------+   +-------------------------------------+  |
|   |  🌐 Подписка / Сервер                   |   |  🖥  Открыть Happ на основном       |  |
|   |  [ Einthel.space — Steal          ▼ ]   |   +-------------------------------------+  |
|   +-----------------------------------------+                                            |
|                                                                                          |
|                                    . - ~ ~ ~ - .                                         |
|                                . '   (внешнее    ' .                                     |
|                              /     фиолетовое        \                                   |
|                             |      кольцо glow)       |                                  |
|                             |    . - - - - - - - .    |                                  |
|                             |   /       (⏻)       \   |    <- Вкл (рис. 1):              |
|                             |  |     ПОДКЛЮЧЁН     |  |       Кольцо #7c6cff + glow      |
|                             |   \     00:20:55    /   |       Круг #23273a               |
|                             |    ' - - - - - - - '    |       Иконка #818cf8             |
|                              \                       /                                   |
|                                ' .               . '       <- Выкл (рис. 2):             |
|                                    ' - . _ . - '              Кольцо тусклое #2f3347     |
|                                                               Круг #1c1f2b               |
|                                                               Иконка #4b5563 + ОТКЛЮЧЁН  |
|                                                                                          |
|                        [ 🌐 Steal  •  IP: 185.x.x.x  •  285 ms ]                         |
|                                                                                          |
|              +------------------------+      +------------------------------+            |
|              |   ⚡ Тест пинга        |      |   🔄 Обновить подписку       |            |
|              +------------------------+      +------------------------------+            |
|                                                                                          |
|   +----------------------------------------------------------------------------------+   |
|   |  ● TUN: happ-default-tun (Up)   |   Xray: 10808/10809   |   Сессия: 00:20:55     |   |
|   +----------------------------------------------------------------------------------+   |
+------------------------------------------------------------------------------------------+
```

### 2.2. Карточка сети в `Telemetry` (`NetworkCard`)

```text
+----------------------------------+
|  СЕТЬ                  18 ms     |
|  ↓ 1.2 MB/s                      |
|  ↑ 340 KB/s                      |
|  [ ~~~~ sparkline ~~~~ ]         |
|  IP: 185.x.x.x  (локальный .10)  |  <- Замена статичной заглушки на живой IP
+----------------------------------+
```

### 2.3. Левый док-бар (`CarPlayDock`, под часами)

```text
+------------------+
|   [btn_status]   |
|      00:55       |  <- lbl_clock
|   🔊  🟣 VPN     |  <- lbl_indicators: индикатор DuckHapp прямо под часами
+------------------+     (🟣 при ON, ⚪ при OFF)
|   [ MRU 1: ▶ ]   |
|   [ MRU 2: 🎛 ]   |
|   [ MRU 3: 🛡 ]   |  <- Плитка DuckHapp в MRU-стеке
|   [ MRU 4: 🔊 ]   |
|                  |
|   [ Home  ⊞  ]   |
+------------------+
```

### 2.4. Панель `DuckDeck` (`DeckGrid` + `DeckInteractivePanel`)

1. **Кнопка-тайл в сетке `DeckGrid` (Live Dynamic Tile):**
   ```text
   +-----------------------+
   |          🛡           |
   |       DuckHapp        |
   |  ● ON • 00:20:55      |  <- Живое обновление цвета рамки (#7c6cff) и таймера
   +-----------------------+
   ```
2. **Статус-бейдж в `DeckInteractivePanel` (`DeckRightSection`, 280×216 px, БЕЗ спама в тикер):**
   ```text
   +------------------------------------------+
   |  CPU: 48°C                        [ ⚙ ]  |
   |  GPU: 52°C   [ 🛡 ON • 185.x.x.x ]       |  <- Кликабельный статус-бейдж (>= 44px)
   |  [ 🎧 85% ]  [ 🖱 60% ]                  |     с текущим IP (тап = toggle туннеля)
   |  [ Тикер уведомлений (штатный)       ]   |  <- Без сообщений "Happ подключён (Steal)"
   +------------------------------------------+
   ```

---

## 3. Архитектура и контракты

```mermaid
flowchart LR
    NetInfo["core/network_info.py (Public & Local IP)"] -->|bus.network_info_updated| Bus["core.event_bus.bus"]
    Bridge["HappBridge (psutil / Registry / UIA / Win32)"] --> Service["DuckHappService"]
    Service -->|refresh_now| NetInfo
    Service -->|bus.duckhapp_state_changed| Bus
    Telemetry["TelemetryWorker"] -->|TelemetrySnapshot.public_ip| NetCard["NetworkCard"]
    Bus --> NetCard
    Bus --> View["DuckHappView (TouchModuleView)"]
    Bus --> Dock["CarPlayDock (под часами)"]
    Bus --> Home["HomeView (Live Badge)"]
    Bus --> Deck["DeckView / DeckRightSection"]
    View -->|bus.duckhapp_toggle_requested| Service
    Deck -->|bus.duckhapp_toggle_requested| Service
    View -->|bus.duckhapp_open_app_requested| WM["WindowManager (Primary Screen)"]
```

### 3.1. Модели (`core/config_schema.py`, `modules/duck_happ/models.py`)

- `DuckHappSubscriptionItem(BaseModel)`: `id: str`, `name: str`, `server_name: str = ""`, `deep_link: str = ""`.
- `DuckHappConfig(BaseModel)` (поле `duckhapp` в `AppConfig`):
  - `enabled: bool = True`
  - `exe_path: str = r"C:\Program Files\FlyFrogLLC\Happ\Happ.exe"`
  - `tun_adapter_name: str = "happ-default-tun"`
  - `socks_port: int = 10808`
  - `poll_interval_ms: int = 2000`
  - `ping_target: str = "https://www.gstatic.com/generate_204"`
  - `active_subscription_id: Optional[str] = None`
  - `subscriptions: List[DuckHappSubscriptionItem] = Field(default_factory=list)`
- `DuckHappState(BaseModel)`:
  - `is_connected: bool = False`
  - `is_transitioning: bool = False`
  - `is_pinging: bool = False`
  - `is_updating_sub: bool = False`
  - `app_running: bool = False`
  - `adapter_up: bool = False`
  - `server_name: str = ""`
  - `subscription_name: str = ""`
  - `public_ip: str = ""`
  - `ping_ms: Optional[int] = None`
  - `uptime_seconds: int = 0`
  - `last_error: Optional[str] = None`

### 3.2. Шина событий (`core/event_bus.py`)

Добавить сигналы:

- `network_info_updated = Signal(dict)` — `{"public_ip": str, "local_ip": str, "updated_at": float}`
- `duckhapp_state_changed = Signal(dict)` — сериализованный `DuckHappState.model_dump()`
- `duckhapp_toggle_requested = Signal()` — переключение туннеля (вкл/выкл)
- `duckhapp_ping_requested = Signal()` — запуск замера пинга
- `duckhapp_sub_refresh_requested = Signal()` — обновление подписки
- `duckhapp_subscription_selected = Signal(str)` — выбор подписки/профиля
- `duckhapp_open_app_requested = Signal()` — открытие/разворачивание `Happ.exe` на основном экране
- `duckhapp_config_updated = Signal(dict)` — горячее обновление `DuckHappConfig`

---

## 4. Actionable Roadmap (Детализированные шаги)

### Шаг 0: Базовый сервис IP (`core/network_info.py`) и отображение IP в `Telemetry`

1. **Создать `core/network_info.py`:**
   - Класс `NetworkInfoService(QObject)` с фоновым `QThreadPool`/`threading.Thread` запросом публичного IP (`api.ipify.org` -> `icanhazip.com` -> `ifconfig.me/ip`, таймаут `2.5 сек`) и локального IP активного интерфейса (`socket` / `psutil`).
   - Кэширование результата (TTL `60 сек`), защита от параллельных дублирующих запросов, метод `refresh_async(force: bool = False)` и `cleanup()`.
   - Публикация результата в `bus.network_info_updated`.
2. **Обновить `core/event_bus.py`:** добавить сигнал `network_info_updated = Signal(dict)`.
3. **Обновить `modules/telemetry/`:**
   - В `modules/telemetry/models.py` (`TelemetrySnapshot`): добавить поля `public_ip: str = ""` и `local_ip: str = ""`.
   - В `modules/telemetry/worker.py`: интегрировать чтение кэшированного IP из `NetworkInfoService` (опрос публичного IP не чаще 1 раза в 60 сек) и подписку на обновления.
   - В `modules/telemetry/widgets/network_card.py`: обновлять `lbl_net_sub` значением `IP: {public_ip}` (с fallback на `local_ip` или прочерк при оффлайне), обновить `retranslate_ui()`.
4. **Локализация и тесты:**
   - Добавить ключи `telemetry.labels.ip_address` в `locales/ru.json` и `locales/en.json`.
   - Написать unit-тесты `tests/core/test_network_info.py` и обновить `tests/modules/test_telemetry*.py` (с моками HTTP-ответов, без реальных сетевых запросов в тестах).

#### Запуск шага 0:

```text
@fullstack-builder реализуй шаг 0 из .md/deck/happ_module.md:
1. Создай core/network_info.py (NetworkInfoService с кэшем, fallback-провайдерами и неблокирующим refresh_async) и добавь bus.network_info_updated в core/event_bus.py.
2. Добавь public_ip и local_ip в TelemetrySnapshot (modules/telemetry/models.py), интегрируй в modules/telemetry/worker.py и выведи IP в NetworkCard (modules/telemetry/widgets/network_card.py).
3. Добавь RU/EN локализацию и тесты tests/core/test_network_info.py; проверь pytest tests/.
```

#### Pre-Flight проверка шага 0:

```text
@code-review проведи аудит шага 0:
Проверь отсутствие блокировок GUI-потока при HTTP-запросах IP, корректность отписок/cleanup(), соблюдение The Dependency Rule и прохождение тестов.
```

---

### Шаг 1: Ядро `DuckHapp` (`models.py`, `HappBridge`, `DuckHappService`)

1. **Конфигурация и шина:**
   - Добавить `DuckHappConfig` и `DuckHappSubscriptionItem` в `core/config_schema.py` (секция `duckhapp` в `AppConfig`).
   - Добавить сигналы `duckhapp_*` в `core/event_bus.py`.
2. **Платформенный мост `modules/duck_happ/platform/happ_bridge.py`:**
   - `read_tunnel_status()`: проверка адаптера `happ-default-tun` (`psutil.net_if_stats()`) + процесса `xray.exe` (`create_time()` для расчёта uptime) + чтение `HKCU\Software\Happ\OrganizationDefaults\Preferences` (`lastServerName`, `lastServerHost`, `lastServerPort`, `lastSubscription`).
   - `toggle_tunnel()`: UIA / Win32 взаимодействие с `Happ.exe` (при необходимости запуск `Happ.exe`, переключение главной кнопки питания, возврат фокуса через `FocusGuardian`).
   - `measure_ping(target_url, socks_port, is_connected)`: неблокирующий замер задержки в мс (при включённом туннеле — через локальный SOCKS5/HTTP прокси `127.0.0.1:10808`, при выключенном — прямой TCP/HTTP замер к `lastServerHost:lastServerPort` или `target_url`).
   - `trigger_subscription_update()`: UIA-клик по кнопке обновления подписки в окне `Happ.exe` (с возвратом понятного статуса/ошибки при невозможности).
   - `open_on_primary_screen(exe_path, window_manager)`: поиск/активация окна `Happ.exe`, снятие привязки ко 2-му экрану, перенос на `QGuiApplication.primaryScreen()`, `SW_RESTORE` + `SetForegroundWindow`.
3. **Сервис `modules/duck_happ/service.py`:**
   - `DuckHappService(QObject)` с `QTimer` опроса (`poll_interval_ms`), потокобезопасным выполнением `toggle`, `ping`, `sub_refresh` в фоне (без блокировки GUI).
   - Подписка на `bus.network_info_updated`, `bus.duckhapp_toggle_requested`, `bus.duckhapp_ping_requested`, `bus.duckhapp_sub_refresh_requested`, `bus.duckhapp_subscription_selected`, `bus.duckhapp_open_app_requested`, `bus.duckhapp_config_updated`.
   - При смене состояния туннеля (`is_connected` изменился) — запуск `QTimer.singleShot(1500, ...)` для принудительного обновления `NetworkInfoService.refresh_async(force=True)`.
   - Метод `cleanup()` с полной отпиской от `EventBus` и остановкой таймеров.
4. **Тесты:** `tests/modules/test_duckhapp_service.py` (моки `psutil`, `winreg`, `WindowManager`, `NetworkInfoService`).

#### Запуск шага 1:

```text
@fullstack-builder реализуй шаг 1 из .md/deck/happ_module.md:
1. Добавь DuckHappConfig в core/config_schema.py и сигналы duckhapp_* в core/event_bus.py.
2. Создай modules/duck_happ/models.py, modules/duck_happ/platform/happ_bridge.py и modules/duck_happ/service.py (статус туннеля, toggle, нативный пинг, обновление подписки, открытие на основном экране, перепрос IP).
3. Добавь unit-тесты tests/modules/test_duckhapp_service.py и проверь pytest tests/.
```

#### Pre-Flight проверка шага 1:

```text
@code-review проведи аудит шага 1:
Проверь Sibling Isolation (запрет импортов из modules/telemetry и modules/deck), потокобезопасность фоновых вызовов, корректность cleanup() и отсутствие падений без установленного Happ.exe.
```

---

### Шаг 2: Сенсорный UI `DuckHappView`, регистрация в `HomeView` и `SettingsCenter`

1. **Реестр модулей (`core/module_registry.py`):**
   - Добавить `ModuleDescriptor(module_id="duckhapp", icon="🛡", sidebar_title_key="sidebar.tabs.duckhapp", settings_title_key="settings.center.tabs.duckhapp", sidebar_index=5, settings_tab_id="duckhapp", icon_bg_gradient=("#7c6cff", "#4f46e5"), accent_color="#7c6cff", show_on_home=True)`.
   - Добавить `"duckhapp"` в `SETTINGS_TAB_ORDER`.
2. **Кастомная кнопка питания (`modules/duck_happ/widgets/power_button.py`):**
   - `HappPowerButton(QPushButton)` с `Qt.NoFocus`, `WA_AcceptTouchEvents` и `paintEvent` через `QPainter`:
     - Состояние **ON** (рис. 1): внешнее кольцо `#7c6cff` с мягким свечением, внутренний круг `#23273a` с каймой, иконка `⏻` `#818cf8`, текст `ПОДКЛЮЧЁН` / `CONNECTED` и моноширинный таймер `HH:MM:SS`.
     - Состояние **OFF** (рис. 2): приглушённое кольцо, круг `#1c1f2b`, иконка `#4b5563`, текст `ОТКЛЮЧЁН` / `DISCONNECTED`.
     - Состояние **Transitioning**: плавная анимация пульсации (`QVariantAnimation`).
3. **Представление `modules/duck_happ/view.py` (`DuckHappView(TouchModuleView)`):**
   - Шапка: выпадающий тач-селектор подписок/серверов (`>= 48 px` высотой) + кнопка `🖥 Открыть Happ на основном экране` (`>= 48 px`).
   - Центр: `HappPowerButton` (~220×220 px) + информационная строка: активный сервер, **текущий внешний IP**, последний пинг (`285 ms`).
   - Панель быстрых действий: кнопки **`⚡ Тест пинга`** и **`🔄 Обновить подписку`** (`>= 48 px`, состояние загрузки при выполнении).
   - Нижний статус-бар: состояние TUN-адаптера, порты Xray (`10808/10809`), время сессии.
   - Обязательные `Qt.NoFocus` на всех элементах, `retranslate_ui()`, `cleanup()`.
4. **Настройки (`modules/duck_happ/settings_tab.py`):**
   - `DuckHappSettingsTab(BaseSettingsTab)`: путь к `Happ.exe`, имя TUN-адаптера, целевой URL пинга, редактор списка подписок (`DuckHappSubscriptionItem`), интервал опроса; безопасное сохранение через перечитывание актуального `config.json` с диска.
5. **Интеграция в оболочку (`ui/main_window.py`, `ui/home_view.py`):**
   - Создать `DuckHappService` и `DuckHappView` (страница `5` в `workspace`), зарегистрировать `DuckHappSettingsTab` в `SettingsCenterManager`, вызывать `cleanup()` в `MainWindow._cleanup()`.
   - В `ui/home_view.py`: обновлять Live Badge на сквиркле `duckhapp` (`ON` / `OFF`) по сигналу `bus.duckhapp_state_changed`.
6. **Локализация и UI-тесты:** `locales/ru.json`, `locales/en.json`, `tests/ui/test_duckhapp_view.py`.

#### Запуск шага 2:

```text
@fullstack-builder реализуй шаг 2 из .md/deck/happ_module.md:
1. Зарегистрируй duckhapp в core/module_registry.py и подключи DuckHappView + DuckHappService + DuckHappSettingsTab в ui/main_window.py.
2. Создай modules/duck_happ/widgets/power_button.py, modules/duck_happ/view.py и modules/duck_happ/settings_tab.py (строго Qt.NoFocus, дизайн по рис. 1/2, текущий IP, кнопки пинга и обновления подписки, retranslate_ui, cleanup).
3. Добавь Live Badge для duckhapp в ui/home_view.py, переводы в locales/*.json и тесты tests/ui/test_duckhapp_view.py.
```

#### Pre-Flight проверка шага 2:

```text
@code-review проведи аудит шага 2:
Проверь TouchModuleView, Qt.NoFocus на всех виджетах, минимальные тач-зоны >= 44px, отсутствие хардкода строк и 100% паритет ключей в tests/core/test_i18n_linter.py.
```

---

### Шаг 3: Интеграция в левый док-бар (`CarPlayDock`) и панель `DuckDeck`

1. **Левый док-бар (`ui/carplay_dock.py`):**
   - Подписаться на `bus.duckhapp_state_changed` (и отписываться в `cleanup()`).
   - Отображать компактный индикатор статуса DuckHapp прямо под часами в `btn_status` (`lbl_indicators`: например, `🟣 VPN` / `🛡` при активном туннеле, приглушённый/скрытый при отключённом — с обновлением тултипа `btn_status`).
2. **Действие в `DuckDeck` (`modules/deck/models.py`, `modules/deck/executors.py`, `modules/deck/presets.py`):**
   - Добавить команду `duckhapp` (например, в `SystemActionParams` или отдельный тип `duckhapp`: `toggle_tunnel`, `ping`, `refresh_sub`, `open_app`) и пресет «DuckHapp VPN» в `ActionPresetsRegistry`.
   - Исполнение строго через `bus.duckhapp_toggle_requested.emit()` и др. — без импорта `modules.duck_happ`.
3. **Live Dynamic Tile (`modules/deck/widgets/deck_button.py`, `modules/deck/view.py`):**
   - Поддержать живое обновление тайла `DuckHapp` по `bus.duckhapp_state_changed`: статус `ON • 00:20:55` / `OFF` и фиолетовая акцентная рамка `#7c6cff` при активном туннеле.
4. **Статус-бейдж с текущим IP в `DeckInteractivePanel` (`modules/deck/widgets/right_section.py`):**
   - Добавить компактный кликабельный статус-бейдж DuckHapp (`>= 44×44 px` по высоте или ширине тап-зоны), отображающий **статус + текущий внешний IP** (например: `🛡 ON • 185.x.x.x` / `🛡 OFF • 95.x.x.x`).
   - По тапу на бейдж — `bus.duckhapp_toggle_requested.emit()`.
   - **Без спама в тикер:** не отправлять автоматические уведомления вида `"Happ подключён (Steal)"` в `NotificationTicker` при фоновой смене статуса.
5. **Финальная проверка:**
   - Обновить `locales/ru.json` и `locales/en.json`.
   - Добавить тесты для интеграции `CarPlayDock` и `DeckRightSection`.
   - Прогнать `pytest tests/`, `ruff check .` и `pytest tests/core/test_i18n_linter.py`.

#### Запуск шага 3:

```text
@fullstack-builder реализуй шаг 3 из .md/deck/happ_module.md:
1. Добавь индикатор статуса DuckHapp под часами в ui/carplay_dock.py.
2. Добавь действие и Live Dynamic Tile для DuckHapp в modules/deck/ (через EventBus, без прямых импортов modules.duck_happ).
3. В modules/deck/widgets/right_section.py добавь кликабельный статус-бейдж DuckHapp с отображением текущего IP (без отправки сообщений в тикер).
4. Обнови локализацию, добавь тесты и проверь pytest tests/, ruff check . и tests/core/test_i18n_linter.py.
```

#### Pre-Flight проверка шага 3:

```text
@code-review проведи финальный аудит шага 3:
Проверь выполнение всех инвариантов GEMINI.md (Stealth Focus, Sibling Isolation, Localization-First, cleanup) и прохождение полного набора тестов.
```
