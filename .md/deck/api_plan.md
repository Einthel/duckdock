# Предварительный драфт: Универсальный движок интеграций и API/HTTPS (`modules/integrations/`)

> **Статус:** Предварительный драфт (Draft RFC)  
> **Целевая среда:** Windows 10/11 x64, 27" Primary (2560×1440 dGPU) + 7" Secondary Touchscreen (1024×600 iGPU)  
> **Дизайн-система:** Dark Obsidian v2  

---

## 1. Мотивация

Встраивание нативных Win32-окон (`ProcessWatcher` + `SetWindowPos`) на 7" экран `944×600` даёт мелкий шрифт, чужой масштаб DPI, светлую тему и неудобное управление пальцем. Вместо показа «скукоженных» окон DuckDock рисует собственный сенсорный UI в стиле **Dark Obsidian v2** (`TouchModuleView`, `Qt.NoFocus`) и управляет приложениями в фоне через унифицированный движок адаптеров и транспортов.

---

## 2. Архитектура: Адаптеры и Транспорты

Движок строится по паттерну **Adapter + Transport** в изолированном модуле `modules/integrations/`:

1. **Единый контракт адаптера (`BaseAppAdapter`):**
   - `fetch_state() -> IntegrationState` — асинхронный опрос состояния (подключён/отключён, активный профиль, живые метрики: rx/tx, пинг, цвет и т.д.).
   - `get_controls() -> List[ControlSpec]` — декларативное описание элементов управления (крупная кнопка-тумблер, селектор профилей, слайдер, быстрые пресеты).
   - `execute(control_id, value) -> ActionResult` — выполнение команды без блокировки главного цикла Qt и без потери Stealth Focus.

2. **Слой транспортов (Transport Layer):**

| Транспорт | Протокол / Механизм | Целевые приложения |
| :--- | :--- | :--- |
| **`HttpTransport`** | Асинхронный REST / HTTP(S) (`httpx` / `aiohttp`), Bearer/Header auth, JSON-маппинг | **Happ** (локальный контроллер/API), Home Assistant, OBS/Streamer.bot, кастомные HTTPS-вебхуки |
| **`CliServiceTransport`** | Асинхронный subprocess / службы Windows (`sc`, CLI-утилиты) | **WireGuard** (`wireguard.exe`, `wg.exe show`), локальные демоны и скрипты |
| **`TcpSdkTransport`** | Бинарный/JSON TCP-сокет в `asyncio` | **OpenRGB** (OpenRGB SDK `127.0.0.1:6742`, переключение профилей и цвета) |

3. **Универсальный сенсорный UI (`IntegrationView`):**
   - Наследуется от `core.ui_base.TouchModuleView` (`Qt.NoFocus`, `retranslate_ui()`, Dark Obsidian v2).
   - Автоматически рендерит крупные тач-карточки, индикаторы статуса, списки профилей/туннелей и слайдеры по `ControlSpec` от любого адаптера.
   - Поддерживает привязку к отдельным вкладкам слева (`SidebarDock`) и вызов действий напрямую с кнопок `DuckDeck`.

---

## 3. Предварительный Roadmap (Draft)

- **Этап I1. Ядро движка (`modules/integrations/core/`):**
  - Модели `IntegrationState`, `ControlSpec`, `IntegrationConfig` (в `modules/settings/config.py`), базовый `BaseAppAdapter`, `HttpTransport` (универсальный HTTP/HTTPS-клиент) и `CliServiceTransport`.
  - Универсальный UI `IntegrationView` в стиле Dark Obsidian v2 + локализация RU/EN.
- **Этап I2. Первые прикладные адаптеры:**
  - `WireGuardAdapter`: список туннелей, статус handshake / rx / tx, переключение в один тап.
  - `HappAdapter`: подключение/отключение, переключение узла/профиля, индикатор задержки.
  - `OpenRgbAdapter`: переключение профилей подсветки, яркость и быстрые цветовые пресеты (TCP SDK / CLI).
- **Этап I3. Конструктор в `SettingsCenterWindow` и интеграция с `DuckDeck`:**
  - Настройка подключений (URL, токен, путь к CLI, порт SDK) в центре настроек на 27" экране и привязка команд адаптеров к плиткам `DuckDeck`.

#### Запуск драфта I1 (после утверждения):
```text
@fullstack-builder реализуй Этап I1 из .md/deck/api_plan.md:
1. Создай modules/integrations/ с базовым контрактом BaseAppAdapter, HttpTransport (HTTP/HTTPS) и CliServiceTransport.
2. Реализуй универсальный сенсорный IntegrationView (TouchModuleView, Dark Obsidian v2, Qt.NoFocus, retranslate_ui()).
3. Подключи конфигурацию интеграций в modules/settings/config.py и добавь тесты + проверку tests/core/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит Этапа I1 из .md/deck/api_plan.md:
Проверь Dependency Rule, Sibling Isolation, неблокирующий async-опрос без фризов UI и 100% паритет RU/EN локализации.
```
