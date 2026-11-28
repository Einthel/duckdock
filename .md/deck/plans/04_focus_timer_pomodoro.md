# План реализации: Focus Timer / Pomodoro & Таймеры (`modules.timers`)

> **Этап 1 — Шаг 4**  
> **Статус:** Проектирование  
> **Затрагиваемые модули:** `modules/timers/` (новый), `core/event_bus.py`, `ui/sidebar.py`, `ui/main_window.py`, `locales/*.json`

---

## 1. Цель и ценность

Сенсорный таймер-хаб для рабочего процесса и повседневных задач на втором экране:
- **Pomodoro-режим** (фокус / короткий перерыв / длинный перерыв с настраиваемыми интервалами);
- **Быстрые таймеры** (5 / 10 / 15 / 30 мин в 1 тап + кастомный ввод тач-кнопками) и **секундомер**;
- Оповещение по завершении без всплывающих окон, отбирающих фокус у 27" экрана (звуковой сигнал + уведомление в `EventBus`).

---

## 2. Архитектура и контракты

### 2.1. Движок таймеров (`modules/timers/service.py`)
- Независимый менеджер на базе `QTimer` (тик 1000 мс или 250 мс для плавного прогресса) с поддержкой нескольких одновременных таймеров + одного активного Pomodoro-цикла.
- Использует монотонные часы (`time.monotonic()`) для расчёта оставшегося времени, чтобы исключить дрейф таймера.
- При завершении таймера:
  - Публикует событие в `EventBus` (например, `timer_finished = Signal(str, str)` и `bus.deck_notification.emit(...)`);
  - Позволяет внешним подписчикам (например, звуковому движку или сайдбару) отреагировать без прямых импортов между модулями.

### 2.2. Модели (`modules/timers/models.py`)
Pydantic v2 схемы:
- `TimerPreset`: `id: str`, `label_key: Optional[str]`, `duration_sec: int`, `kind: Literal["countdown", "pomodoro"]`.
- `ActiveTimerState`: `id: str`, `title: str`, `total_sec: int`, `remaining_sec: float`, `status: Literal["running", "paused", "finished"]`, `pomodoro_phase: Optional[Literal["work", "short_break", "long_break"]] = None`, `cycle_count: int = 0`.

### 2.3. UI (`modules/timers/view.py`)
- Наследуется от `TouchModuleView` (`944×600`, `Qt.NoFocus`).
- Крупный центральный циферблат с кольцевым/линейным прогресс-баром, кнопки `Start / Pause / Reset` (`>= 56px`), панель быстрых пресетов (`5m`, `10m`, `25m Pomodoro`) и список параллельных мини-таймеров.
- Компактный бейдж/индикатор активного таймера в сайдбаре (опционально через `EventBus`), чтобы видеть остаток времени даже на другой вкладке.
- 100% двуязычность (`locales/ru.json`, `locales/en.json`), плюрализация через `core.i18n.tp()`.

---

## 3. Actionable Roadmap

### Шаг 4.1: Модели, сервис таймеров и сигналы `EventBus`
1. Создать `modules/timers/models.py` (Pydantic v2).
2. Реализовать `modules/timers/service.py` с расчётом через `time.monotonic()`, поддержкой Pomodoro-циклов и нескольких обратных отсчётов.
3. Добавить сигналы `timer_tick` / `timer_finished` в `core/event_bus.py`.
4. Написать unit-тесты в `tests/modules/test_timers_service.py`.

#### Запуск шага 4.1:
```text
@fullstack-builder реализуй шаг 4.1 из .md/plans/04_focus_timer_pomodoro.md:
1. Создай modules/timers/models.py и service.py на базе time.monotonic().
2. Добавь сигналы в core/event_bus.py и обеспечь полную изоляцию от других modules/*.
3. Напиши тесты tests/modules/test_timers_service.py и проверь pytest tests/.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 4.1:
Проверь отсутствие дрейфа таймера, корректность state-machine Pomodoro и чистоту EventBus-контрактов.
```

---

### Шаг 4.2: Сенсорный UI `TimersView`, звук и локализация
1. Реализовать `modules/timers/view.py` (`TouchModuleView`, `Qt.NoFocus`, `retranslate_ui()`, `cleanup()`).
2. Интегрировать вкладку в `ui/sidebar.py` и `ui/main_window.py`.
3. Добавить ключи `timers.*` (включая формы плюрализации для минут/секунд) в `locales/ru.json` и `locales/en.json`.
4. Написать тесты UI в `tests/ui/test_timers_view.py`.

#### Запуск шага 4.2:
```text
@fullstack-builder реализуй шаг 4.2 из .md/plans/04_focus_timer_pomodoro.md:
1. Создай modules/timers/view.py в стиле Dark Obsidian с крупными тач-элементами и поддержкой tp() для склонений.
2. Зарегистрируй вкладку в ui/sidebar.py и ui/main_window.py.
3. Проверь pytest tests/ и tests/unit/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 4.2:
Проверь Stealth Focus (Qt.NoFocus), корректность отписки таймеров в cleanup() и 100% паритет RU/EN ключей.
```
