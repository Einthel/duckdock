# План реализации: Smart Home & RGB Hub (`modules.smarthome`)

> **Этап 1 — Шаг 3**  
> **Статус:** Проектирование  
> **Затрагиваемые модули:** `modules/smarthome/` (новый), `core/event_bus.py`, `ui/sidebar.py`, `ui/main_window.py`, `locales/*.json`

---

## 1. Цель и ценность

Вынести управление умным домом и подсветкой рабочего места из отдельных кнопок DuckDeck в специализированную тач-вкладку `944×600`:
- Сетки устройств с **актуальным состоянием** (вкл/выкл, яркость, температура/цвет);
- Поддержка **Home Assistant REST API** (Long-Lived Access Token), **WLED JSON API** и **OpenRGB** / локальных HTTP-вебхуков;
- Неблокирующий опрос статусов и мгновенный отклик на тачскрине без нагрузки на основной поток GUI.

---

## 2. Архитектура и контракты

### 2.1. Конфигурация и модели (`modules/smarthome/models.py`)
Pydantic v2 схемы (хранение в `config/smarthome.json`):
- `SmartHomeProviderConfig`: `id: str`, `kind: Literal["home_assistant", "wled", "openrgb", "webhook"]`, `base_url: str`, `token_env_or_value: Optional[str] = None` (с маскированием при логировании).
- `SmartDeviceCard`: `id: str`, `title: str`, `icon: str`, `provider_id: str`, `entity_id: str`, `device_type: Literal["light", "switch", "scene", "sensor", "rgb"]`, `accent_color: str = "#38bdf8"`.
- `SmartDeviceState`: `entity_id: str`, `is_on: bool`, `brightness: Optional[int] = None` (0–100), `value_text: Optional[str] = None`, `online: bool = True`.

### 2.2. Адаптеры провайдеров (`modules/smarthome/providers/`)
- Единый интерфейс `BaseSmartProvider`: `fetch_states()`, `toggle(entity_id)`, `set_brightness(entity_id, level)`, `trigger_scene(entity_id)`.
- Реализации:
  - `ha_provider.py` (Home Assistant `/api/states`, `/api/services/...`);
  - `wled_provider.py` (WLED `/json/state`);
  - `webhook_provider.py` (произвольные локальные GET/POST запросы).
- Все сетевые вызовы выполняются асинхронно / в `QThreadPool` с таймаутом `<= 2500 мс`, чтобы не подвешивать интерфейс при недоступном устройстве.

### 2.3. Изоляция модулей
- Не импортирует `modules.deck.actions.http_client` напрямую (соблюдение **Sibling Isolation** из `GEMINI.md`); использует собственный клиент или общий транспортный хелпер в `core/`, если потребуется.
- Ошибки связи и успешные переключения транслируются через `bus.deck_notification`.

### 2.4. UI (`modules/smarthome/view.py`)
- Наследуется от `TouchModuleView` (`Qt.NoFocus`).
- Сетка тач-плиток (3×2 или 4×2) с индикацией онлайн/офлайн, крупным `TouchSlider` для яркости активной лампы/ленты и кнопками быстрых сцен («Игровой свет», «Работа», «Выключить всё»).
- Полная локализация RU/EN (`locales/ru.json`, `locales/en.json`) + `retranslate_ui()`.

---

## 3. Actionable Roadmap

### Шаг 3.1: Модели, провайдеры и менеджер состояний
1. Создать `modules/smarthome/models.py` (Pydantic v2) и загрузчик `config/smarthome.json` с безопасным дефолтом.
2. Реализовать `modules/smarthome/providers/` (`base.py`, `ha_provider.py`, `wled_provider.py`, `webhook_provider.py`).
3. Реализовать `modules/smarthome/service.py` (опрос состояний по таймеру в фоновом пуле, защита от гонок и таймаутов).
4. Написать unit-тесты с моками HTTP-ответов в `tests/modules/test_smarthome_providers.py`.

#### Запуск шага 3.1:
```text
@fullstack-builder реализуй шаг 3.1 из .md/plans/03_smart_home_rgb.md:
1. Создай modules/smarthome/models.py, service.py и провайдеры (Home Assistant, WLED, Webhook).
2. Обеспечь неблокирующее выполнение запросов в QThreadPool с таймаутами и маскированием токенов в логах.
3. Напиши тесты tests/modules/test_smarthome_providers.py и проверь pytest tests/.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 3.1:
Проверь отсутствие прямых импортов из modules.deck, утечек токенов в логах и корректность обработки сетевых таймаутов.
```

---

### Шаг 3.2: Сенсорный дашборд `SmartHomeView` и локализация
1. Реализовать `modules/smarthome/view.py` (`TouchModuleView`, карточки устройств, `TouchSlider` яркости, состояния offline/online).
2. Подключить вкладку в `ui/sidebar.py` и `ui/main_window.py`.
3. Добавить ключи `smarthome.*` в `locales/ru.json` и `locales/en.json`.
4. Написать тесты UI в `tests/ui/test_smarthome_view.py`.

#### Запуск шага 3.2:
```text
@fullstack-builder реализуй шаг 3.2 из .md/plans/03_smart_home_rgb.md:
1. Реализуй modules/smarthome/view.py в дизайне Dark Obsidian с поддержкой Qt.NoFocus и retranslate_ui().
2. Интегрируй вкладку в сайдбар и MainWindow.
3. Проверь pytest tests/ и tests/unit/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 3.2:
Проверь TouchModuleView, cleanup(), отсутствие хардкода строк и 100% паритет RU/EN.
```
