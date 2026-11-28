# План реализации: Менеджер буфера обмена и быстрых сниппетов (`modules.clipboard`)

> **Этап 1 — Шаг 2**  
> **Статус:** Проектирование  
> **Затрагиваемые модули:** `modules/clipboard/` (новый), `core/event_bus.py`, `ui/sidebar.py`, `ui/main_window.py`, `locales/*.json`

---

## 1. Цель и ценность

Дать пользователю на 7" тачскрине быструю историю буфера обмена и панель постоянных сниппетов (команды терминала, пути, шаблоны ответов, email) с возможностью **вставить любой элемент прямо в активное окно на 27" экране в 1 тап** без `Alt+Tab`.

---

## 2. Архитектура и контракты

### 2.1. Сервис мониторинга и хранения (`modules/clipboard/service.py`)
- Подписка на `QApplication.clipboard().dataChanged` (или Win32 `AddClipboardFormatListener` на скрытом message-window) с фильтрацией дублей подряд.
- Защита от зацикливания: флаг `_ignore_next_change` при программной подстановке текста перед вставкой.
- Ограничения памяти: кольцевой буфер истории (по умолчанию 25 записей), лимит длины превью, фильтрация чувствительных флагов (`ExcludeClipboardContentFromMonitorProcessing` от менеджеров паролей вроде Bitwarden/KeePass).
- Хранилище закреплённых сниппетов (`config/clipboard_snippets.json`) с атомарной записью (`.tmp` + `os.replace`).

### 2.2. Вставка без потери фокуса (`modules/clipboard/injector.py`)
- Не использовать прямой импорт из `modules.deck`: локальный хелпер или общий платформенный примитив в `core/` для отправки `Ctrl+V` через `SendInput` (`KEYEVENTF_SCANCODE`) после записи выбранного текста в системный буфер.
- Гарантия: окно DuckDock имеет `WS_EX_NOACTIVATE`, поэтому фокус на 27" экране остаётся в IDE/браузере/игре — вставка происходит мгновенно в текущий курсор ввода.

### 2.3. Модели (`modules/clipboard/models.py`)
- `ClipboardEntry`: `id: str`, `text: str`, `preview: str`, `created_at: datetime`, `is_pinned: bool = False`, `char_count: int`.
- `SnippetItem`: `id: str`, `title: str`, `content: str`, `category: str = "general"`.

### 2.4. UI (`modules/clipboard/view.py`)
- Наследуется от `TouchModuleView` (`944×600`, `Qt.NoFocus`).
- Две зоны/вкладки внутри экрана:
  - **История буфера** (крупные тач-карточки `>= 64px` высотой, кнопка «Закрепить 📌», кнопка «Очистить историю»);
  - **Сниппеты** (быстрые заготовки, фильтр по категориям).
- Поиск/фильтр и быстрая вставка по тапу с визуальным фидбеком и уведомлением в `bus.deck_notification`.

---

## 3. Actionable Roadmap

### Шаг 2.1: Модели, сервис истории буфера и атомарное хранилище сниппетов
1. Создать `modules/clipboard/models.py` (Pydantic v2).
2. Создать `modules/clipboard/service.py`: отслеживание изменений буфера обмена, дедупликация, игнорирование парольных менеджеров, сохранение сниппетов в `config/clipboard_snippets.json`.
3. Реализовать `modules/clipboard/injector.py` для безопасной записи в буфер и отправки `Ctrl+V` через `SendInput`.
4. Написать unit-тесты в `tests/modules/test_clipboard_service.py`.

#### Запуск шага 2.1:
```text
@fullstack-builder реализуй шаг 2.1 из .md/plans/02_touch_clipboard.md:
1. Создай modules/clipboard/models.py, service.py и injector.py.
2. Обеспечь защиту от циклических срабатываний и фильтрацию скрытых данных парольных менеджеров.
3. Добавь тесты tests/modules/test_clipboard_service.py и проверь pytest tests/.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 2.1:
Проверь отсутствие прямых импортов из других modules/* (Sibling Isolation), корректность атомарной записи и безопасность SendInput.
```

---

### Шаг 2.2: Сенсорный UI `ClipboardView` и интеграция в Shell
1. Реализовать `modules/clipboard/view.py` (`TouchModuleView`, `Qt.NoFocus`, `retranslate_ui()`, `cleanup()`).
2. Добавить вкладку в `ui/sidebar.py` и `ui/main_window.py` (с обновлением `EventBus` при необходимости).
3. Добавить все строки в `locales/ru.json` и `locales/en.json`.
4. Написать UI-тесты в `tests/ui/test_clipboard_view.py`.

#### Запуск шага 2.2:
```text
@fullstack-builder реализуй шаг 2.2 из .md/plans/02_touch_clipboard.md:
1. Создай modules/clipboard/view.py в стиле Dark Obsidian с крупными тач-карточками и переключением История/Сниппеты.
2. Зарегистрируй вкладку в ui/sidebar.py и ui/main_window.py.
3. Добавь RU/EN локализацию и проверь pytest tests/ + tests/unit/test_i18n_linter.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит шага 2.2:
Проверь TouchModuleView, Qt.NoFocus на всех кнопках, отписку от сигналов в cleanup() и 100% паритет локалей.
```
