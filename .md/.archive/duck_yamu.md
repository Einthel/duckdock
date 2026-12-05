# План реализации адаптивной музыкальной карточки и интеграции с Яндекс.Музыкой (`NowPlayingCard` + `yandex-music`)

> **Статус:** Согласованный архитектурный RFC и Actionable Roadmap  
> **Дата:** 2026-12-03  
> **Целевая область:** `ui/dashboard_view.py` (`NowPlayingCard`), `modules/media/`, `modules/audio/`  
> **Ограничения платформы:** Windows 10/11 x64, 7" тачскрин `1024×600` (рабочая зона `944×600`), PySide6, `Qt.NoFocus`, отсутствие `:hover`, минимальная тач-зона `44×44 px`, Sibling Isolation через `core/event_bus.py`, i18n (`locales/ru.json`, `locales/en.json`).

---

## 1. Зафиксированные требования и решения

1. **Расположение карточки:** перерабатываем только `NowPlayingCard` в `ui/dashboard_view.py` (левая колонка Dashboard, ~55% ширины ≈ `480–520 × 520–560 px`). Экран `MusicView` (`ui/music_view.py`) не изменяется.
2. **Верхняя панель карточки (компактно):**
   - **Источник:** статичный компактный бейдж, отображающий источник воспроизведения (`source_app` / `Авто`).
   - **Аудио:** кнопка быстрого переключения аудиовыхода (`toggle_device` через `bus.audio_command_requested`).
   - **Открыть плеер:** кнопка перехода в основной плеер `MusicView` (`bus.open_app_requested.emit("music")`).
3. **Слайдер громкости внизу карточки:** регулирует **только громкость музыки** (громкость аудиосессии активного плеера через PyCaw в `modules/audio/`), а не общую громкость системы (Master Volume). Иконка динамика слева переключает Mute этой сессии.
4. **Прогресс-бар и перемотка:** отображает реальную позицию и длительность трека из SMTC с поддержкой **интерактивной перемотки (`seek`)** касанием/перетаскиванием.
5. **Дизайн 1-в-1 и адаптивный фон:**
   - Адаптивный тёмный градиент фона карточки и акцентный цвет центральной кнопки `Play/Pause` вычисляются из доминантного цвета обложки.
   - Плавный переход цветов через `QVariantAnimation` (`280 ms`).
   - Ряд из 7 кнопок управления: `dislike`, `shuffle`, `prev`, `play/pause` (круглая акцентная), `next`, `repeat`, `like`.
6. **Интеграция с настольной Яндекс.Музыкой:** на базе библиотеки [`MarshalX/yandex-music-api`](https://github.com/MarshalX/yandex-music-api) (`pip install -U yandex-music`).

---

## 2. Архитектурный аудит и рассуждения

### 2.1. Аудит текущей кодовой базы

- **`ui/dashboard_view.py` (`NowPlayingCard`):** уже содержит базовые контракты (`update_media_state`, `update_playback_device`, `update_master_volume`, `open_requested`, `retranslate_ui`), но прогресс-бар сейчас фейковый (`62 if is_playing else ...`), отсутствуют кнопки `like/dislike/shuffle/repeat`, нет слайдера громкости и адаптивного цвета обложки.
- **`modules/media/models.py` (`MediaTrackState`):** хранит только `title`, `artist`, `album`, `source_app`, `source_kind`, `is_playing`, `thumbnail_b64`. Нет полей позиции, длительности, режимов `shuffle`/`repeat`, статуса лайка и флагов доступности возможностей (`capabilities`).
- **`modules/media/smtc_bridge.py` (`SmtcBridge`):**
  - `MAX_THUMBNAIL_SIZE = 128` — недостаточно для обложки `180×180 px` (будет мыло при масштабировании); необходимо поднять до `256`.
  - `VALID_ACTIONS = ("toggle_play", "next", "prev")` — не читает `get_timeline_properties()` и `get_playback_info()`, не поддерживает `seek`, `shuffle`, `repeat`.
- **`modules/audio/service.py` и `modules/audio/view.py`:** в `AudioManager` уже реализованы `get_sessions()`, `set_session_volume(pid, level)` и `toggle_session_mute(pid)`. В `AudioView._on_audio_command_requested` уже обрабатываются команды по `EventBus`, что позволяет добавить управление громкостью сессии плеера по `source_app` без нарушения **Sibling Isolation**.
- **Выявленные нюансы и сквозные риски аудита:**
  - `MediaConfig` фактически расположен в `core/config_schema.py` (а не в `modules/media/models.py`).
  - `NowPlayingCard` использует `dashboardCard="true"` в QSS (`build_dashboard_card_qss()`), что конфликтует с кастомным `paintEvent` адаптивного градиента — `#dash_now_playing_card` нужно исключить из фоновой заливки QSS.
  - `DashboardView._install_swipe_filters()` перехватывает горизонтальные жесты; интерактивные виджеты перемотки и громкости обязаны вызывать `event.accept()` во время перетаскивания.
  - Зависимость `yandex-music` отсутствует в `requirements.txt` и `pyproject.toml`; её импорт обязан быть опциональным (`HAS_YANDEX_MUSIC`) для сохранения работоспособности без пакета.

### 2.2. UI/UX-спецификация под 7" экран (бюджет высоты и тач-эргономика)

Рабочая высота карточки в `DashboardView` ограничена `~520–560 px`, скролл недопустим.

- **Распределение высоты (~476 px суммарно + отступы):**
  1. **Floating Pill Header (`44 px`):** полупрозрачные капсулы (`rgba(0, 0, 0, 0.24)`, `border-radius: 12 px`) — слева бейдж «Источник» (`max-width: 145 px`) и кнопка «Аудио» (`max-width: 165 px`), справа кнопка «Открыть плеер ›».
  2. **Обложка (`180×180 px`):** скругление `14 px` (`RADIUS_XL`), `KeepAspectRatioByExpanding` + маска `QPainterPath.addRoundedRect`.
  3. **Метаданные (`~52 px`):** название (`18 px`, bold, `#f8fafc`, 1 строка с `ElideRight` или `MarqueeLabel`), исполнитель (`13 px`, `rgba(248, 250, 252, 0.72)`).
  4. **Прогресс-бар (`28–32 px` тач-зона, `4 px` видимая линия):** при касании полоса утолщается до `8 px` и появляется круглая ручка для точной перемотки; при отсутствии поддержки `seek` или `duration_ms == 0` работает как тонкий индикатор.
  5. **Ряд из 7 кнопок (`56 px`):** `6 × 44×44 px` + центральная `56×56 px` + `6 × 6 px` отступы = `356 px` ширины (свободно помещается в `~480 px`). Неподдерживаемые текущим источником кнопки остаются в сетке с `opacity: 0.25` (как на макете), чтобы раскладка не прыгала.
  6. **Нижний блок громкости музыки (`44 px`):** кнопка динамика `44×44 px` (Mute сессии) + кастомный тач-слайдер (белый трек, ручка `16 px`, игнорирование входящих обновлений во время драга пальцем) + текст `%` фиксированной ширины (`42 px`).

- **Адаптивная палитра из обложки (без внешних зависимостей):**
  - Уменьшаем `QPixmap` до `24×24 px` в `QImage` (< 0.2 мс), переводим в HSV, отбрасываем почти чёрные (`V < 0.12`), почти белые (`V > 0.94, S < 0.12`) и серые (`S < 0.15`) пиксели, выбираем доминантный оттенок `Hue` с весом по насыщенности.
  - **Фон (`QLinearGradient`):** зажимаем `S ∈ [0.35, 0.55]` и `V ∈ [0.16, 0.24]` — тёплый/холодный тёмный тон под обложку с контрастом белого текста `> 12:1` (WCAG AAA).
  - **Акцентная кнопка `Play/Pause`:** `S ∈ [0.65, 0.85]`, `V ∈ [0.80, 0.92]`. Цвет иконки внутри кнопки выбирается по относительной яркости (`L > 0.35` → `#12141a`, иначе `#ffffff`).
  - **Fallback (нет обложки):** токены темы из `core/theme.py` (`SURFACE_2_CARD` → `SURFACE_1_PANEL`, акцент `ACCENT_BLUE`).

### 2.3. Выбор стратегии общения с настольной Яндекс.Музыкой

Рассмотрены варианты:
- **CDP (`--remote-debugging-port`) / UIA-хоткеи:** отвергнуты. CDP требует модификации способа запуска клиента, а хоткеи нарушают инвариант **Stealth Focus** (перехват фокуса с основного 27" монитора).
- **Библиотека `MarshalX/yandex-music-api` (`yandex-music`):**
  - *HTTP-клиент (`pip install yandex-music`):* минимальные зависимости, лёгкая сборка в PyInstaller. Позволяет искать трек по `title + artist` из SMTC (с кэшированием `track_id`), ставить/снимать **лайки и дизлайки** (+ авто-скип при дизлайке), проверять статус лайка, а в перспективе — получать список плейлистов пользователя (`users_playlists_list()`) и запускать их через `yandexmusic://`.
  - *Протокол `Ynison` (`pip install "yandex-music[ynison]"`):* WebSocket-синхронизация между устройствами Яндекс.Музыки. Даёт точный `track_id`, `shuffle`, `repeat`, `seek` и запуск плейлистов прямо в очередь активного десктопного клиента, но тянет `websockets`/`protobuf` и требует поддержания фоновой WebSocket-сессии.

**Принятое оптимальное решение (поэтапный гибрид без усложнения):**
1. **Базовый слой для всех плееров — Windows SMTC (`SmtcBridge`) + PyCaw (`AudioService`):** мгновенная локальная работа без сети и токенов (обложка, метаданные, Play/Pause/Next/Prev, реальный прогресс + перемотка `seek`, per-app громкость музыки, а также попытка `shuffle`/`repeat` через SMTC).
2. **Надстройка для Яндекс.Музыки — лёгкий HTTP-клиент `yandex-music`:** при наличии OAuth-токена в настройках обслуживает `like`/`dislike` (с авто-скипом на дизлайк), подсветку реального статуса лайка и фундамент под плейлисты.
3. **Резерв (`Ynison`):** подключается опционально на следующем шаге только в том случае, если десктопная Яндекс.Музыка игнорирует SMTC-команды `shuffle`/`repeat` или потребуется запуск плейлистов прямо в активную очередь без URI-схемы.

---

## 3. Матрица ответственности (RACI)

| Этап | Исполнитель | Проверка |
| :--- | :--- | :--- |
| Этап 1. Бэкенд SMTC + Per-App громкость | `@fullstack-builder` | `@code-review` |
| Этап 2. Карточка 1-в-1 в `DashboardView` + палитра + i18n | `@frontend-ui-designer` | `@code-review` |
| Этап 3. Адаптер Яндекс.Музыки (`yandex-music`) | `@fullstack-builder` | `@code-review` |
| Этап 4. Тестирование, документация и Release DoD | `@git-release-master` | `@code-review` |

---

## 4. Пошаговый план реализации (Actionable Roadmap)

### Этап 1. Расширение SMTC (timeline, seek, shuffle, repeat) и Per-App громкость музыки

**Ответственные:** Исполнитель — `@fullstack-builder` | Pre-Flight проверка — `@code-review`

- **1.1. Расширение DTO (`modules/media/models.py`):**
  - Добавить в `MediaTrackState` поля со значениями по умолчанию (обратная совместимость):
    - `position_ms: int = 0`, `duration_ms: int = 0`
    - `shuffle_active: Optional[bool] = None`
    - `repeat_mode: Literal["none", "track", "list"] = "none"`
    - `like_state: Literal["none", "like", "dislike"] = "none"`
    - `can_seek: bool = False`, `can_shuffle: bool = False`, `can_repeat: bool = False`, `can_like: bool = False`
- **1.2. Обновление SMTC-моста (`modules/media/smtc_bridge.py`):**
  - Увеличить `MAX_THUMBNAIL_SIZE = 256` и обновить описание `_encode_thumbnail`.
  - В `_build_track_state()` читать `session.get_timeline_properties()` (`start_time`, `end_time`, `position`, `last_updated_time`) и `session.get_playback_info()` (`is_shuffle_active`, `auto_repeat_mode`, `controls`: `is_playback_position_enabled`, `is_shuffle_enabled`, `is_repeat_enabled`).
  - Подписаться на `timeline_properties_changed` сессии, обновив кортеж токенов в `_session_tokens`, `_sync_session_subscriptions()` и `_remove_session_tokens()`.
  - Расширить `VALID_ACTIONS`: поддержать `seek(position_ms)`, `toggle_shuffle`, `cycle_repeat` (`try_change_playback_position_async`, `try_change_shuffle_active_async`, `try_change_auto_repeat_mode_async`).
- **1.3. Координатор и шина (`core/event_bus.py`, `modules/media/coordinator.py`):**
  - В `core/event_bus.py` добавить `media_seek_requested = Signal(int)` (`position_ms`) и `media_session_volume_changed = Signal(float, bool)` (чтобы не ломать контракт `session_volume_changed(int, float, bool)` с `pid`).
  - В `MediaCoordinator` обновить `diff_key` и `payload` (передача `position_ms`, `duration_ms`, `shuffle_active`, `repeat_mode`, `like_state`, `can_*`), пробросить `media_seek_requested` в `SmtcBridge.seek()`.
- **1.4. Per-App громкость музыки (`modules/audio/view.py`, `modules/audio/service.py`):**
  - В `AudioView._on_audio_command_requested` добавить `target == "media_session"`: сопоставление `source_app` / `app_id` с `AudioSessionInfo.name` / `process_name` через `audio_manager.get_sessions()`.
  - Поддержать команды `set_volume` (`level: float`), `toggle_mute`, `get_volume` и публикацию `bus.media_session_volume_changed` с фоллбеком на `master`, если сессия не найдена.
- **1.5. Тестирование Этапа 1:**
  - Написать unit-тесты в `tests/modules/media/` и `tests/modules/audio/` (с моками WinRT и `AudioManager`), убедиться в прохождении существующих тестов.

**Возможные проблемы и нюансы:**
- WinRT `TimeSpan` может приходить как `datetime.timedelta` или объект с `.duration` в 100-нс тиках; при активном воспроизведении позицию нужно экстраполировать по `last_updated_time` + `is_playing`.
- Обновление `position_ms` в `diff_key` не должно вызывать передекодирование/перерисовку обложки в UI.
- Имена процессов в SMTC и PyCaw могут различаться (`"Яндекс Музыка"` vs `"Yandex Music.exe"`), требуется нормализация (lowercase, удаление `.exe`, пробелов, проверка подстроки и `APP_FRIENDLY_NAMES`).
- Вызовы `AudioManager` (STA COM) должны выполняться строго в GUI-потоке через `EventBus`.

#### Запуск шагов 1.1–1.5:
```text
@fullstack-builder реализуй Этап 1 из .md/duck_yamu.md:
1. Расширь MediaTrackState в modules/media/models.py (position_ms, duration_ms, shuffle_active, repeat_mode, like_state, can_*).
2. Обнови modules/media/smtc_bridge.py: MAX_THUMBNAIL_SIZE=256, чтение timeline_properties и playback_info (shuffle/repeat/controls), подписка на timeline_properties_changed, команды seek/toggle_shuffle/cycle_repeat.
3. Обнови core/event_bus.py (media_seek_requested, media_session_volume_changed) и modules/media/coordinator.py (маршрутизация seek и новых полей в media_state_changed).
4. В modules/audio/view.py (_on_audio_command_requested) добавь target="media_session" (set_volume, toggle_mute, get_volume с нечетким матчингом по source_app и фоллбеком на master).
5. Напиши unit-тесты в tests/modules/media/ и tests/modules/audio/ и убедись, что существующие тесты проходят.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит Этапа 1 из .md/duck_yamu.md:
Проверь потокобезопасность WinRT-подписок и корректную отписку timeline_properties_changed в cleanup(), отсутствие прямых импортов между modules/media и modules/audio (Sibling Isolation), обратную совместимость MediaTrackState и отсутствие спама в EventBus.
```

---

### Этап 2. Адаптивная палитра и редизайн `NowPlayingCard` в `DashboardView`

**Ответственные:** Исполнитель — `@frontend-ui-designer` | Pre-Flight проверка — `@code-review`

- **2.0. Доработка матчинга десктопной Яндекс.Музыки (`modules/audio/view.py`):**
  - Добавить `"ruyandexdesktopmusic": ("yandexmusic", "яндексмузыка")` в `_MEDIA_APP_ALIASES` (так как SMTC возвращает `source_app="ru.yandex.desktop.music"`, а процесс PyCaw называется `Yandex Music.exe` / `Яндекс Музыка.exe`), чтобы слайдер громкости карточки попадал в аудиосессию плеера, а не уходил в `master`.
  - Покрыть кейс `source_app="ru.yandex.desktop.music"` в `tests/modules/audio/test_audio_view.py`.
- **2.1. Утилита адаптивного цвета (`core/color_utils.py`):**
  - Реализовать `extract_cover_palette(pixmap: QPixmap)` на `QImage 24×24` в HSV: отсеивание почти чёрных/белых/серых пикселей, выбор доминантного `Hue` с весом по насыщенности, вычисление градиента (`S ∈ [0.35, 0.55]`, `V ∈ [0.16, 0.24]`), акцентной кнопки (`S ∈ [0.65, 0.85]`, `V ∈ [0.80, 0.92]`) и контрастного цвета иконки (`#12141a` или `#ffffff`).
  - При `pixmap.isNull()` — fallback на токены темы из `core/theme.py`.
- **2.2. Анимация фона и шапка `NowPlayingCard` (`ui/dashboard_view.py`):**
  - В `paintEvent` рисовать скруглённый адаптивный `QLinearGradient` с плавным переходом через `QVariantAnimation` (`280 ms`, `QEasingCurve.OutCubic`). Исключить конфликт с QSS-заливкой `dashboardCard` для `#dash_now_playing_card`.
  - Верхняя панель (`44 px`): статичный бейдж «Источник: ...» (`max-width: 145 px`), кнопка «Аудио: ...» (`max-width: 165 px`, `toggle_device`), кнопка «Открыть плеер ›» (`open_requested`).
  - Обложка `180×180 px` со скруглением `14 px` (`QPainterPath.addRoundedRect`), название (`18 px`, bold) и исполнитель (`13 px`).
- **2.3. Интерактивный прогресс-бар, 7 кнопок и слайдер громкости музыки:**
  - Кастомный виджет прогресс-бара (`32 px` тач-зона, `4 px` линия / `8 px` при драге + ручка) с локальным 1-сек `QTimer` интерполяции при `is_playing=True` и отправкой `bus.media_seek_requested` при отпускании пальца.
  - Ряд из 7 кнопок (`dislike`, `shuffle`, `prev`, круглая акцентная `56×56 px` `play/pause`, `next`, `repeat`, `like`) с тач-зонами `>= 44×44 px`, `Qt.NoFocus`, без `:hover`, `opacity: 0.25` для недоступных действий.
  - Нижний блок (`44 px`): кнопка Mute сессии (`target="media_session"`) + тач-слайдер громкости музыки (с флагом `_is_dragging` для защиты от джиттера) + `%` (`42 px`).
- **2.4. Локализация и очистка ресурсов (`locales/ru.json`, `locales/en.json`):**
  - Вынести все новые строки и тултипы (`like`, `dislike`, `shuffle`, `repeat`, `mute`, `source`, `audio`, `open_player`), обновить `retranslate_ui()`.
  - Реализовать `NowPlayingCard.cleanup()` для остановки `QTimer` и `QVariantAnimation`, вызывать его из `DashboardView.cleanup()`. Обновить `tests/ui/test_dashboard_view.py`.

**Возможные проблемы и нюансы:**
- Жёсткий бюджет высоты (`520–560 px` без скролла): при обложке `180 px`, хедере `44 px`, прогрессе `32 px`, кнопках `56 px`, громкости `44 px` и метаданных `~52 px` важно удерживать `margins <= 16 px` и `spacing <= 10 px`.
- `DashboardView.eventFilter` перехватывает горизонтальные свайпы; слайдер громкости и прогресс-бар обязаны вызывать `event.accept()` при касании/перетаскивании.
- Сохранить совместимость с существующими тестами `tests/ui/test_dashboard_view.py` (или синхронно обновить проверки).

#### Запуск шагов 2.0–2.4:
```text
@frontend-ui-designer реализуй Этап 2 из .md/duck_yamu.md:
0. Добавь `"ruyandexdesktopmusic": ("yandexmusic", "яндексмузыка")` в `_MEDIA_APP_ALIASES` (`modules/audio/view.py`) и тест для `source_app="ru.yandex.desktop.music"` в `tests/modules/audio/test_audio_view.py`.
1. Создай core/color_utils.py с extract_cover_palette(pixmap) на QImage 24x24 (HSV, fallback на core/theme.py).
2. Переверстай NowPlayingCard в ui/dashboard_view.py 1-в-1 по макету: QVariantAnimation градиента в paintEvent (без конфликта с QSS dashboardCard), верхние капсулы Источник/Аудио/Открыть плеер, обложка 180x180 (QPainterPath), интерактивный прогресс-бар с 1-сек таймером и seek, 7 кнопок (>=44x44px, opacity 0.25), нижний слайдер громкости media_session с защитой от джиттера.
3. Вынеси все текстовые метки и тултипы в locales/ru.json и locales/en.json, обнови retranslate_ui() и добавь cleanup() для таймеров и анимаций.
4. Учти Qt.NoFocus, отсутствие :hover, защиту от перехвата свайпов DashboardView (event.accept()) и обнови tests/ui/test_dashboard_view.py.
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит Этапа 2 из .md/duck_yamu.md:
Проверь отсутствие хардкода строк в ui/dashboard_view.py, прохождение tests/core/test_i18n_linter.py, отсутствие sticky :hover, соблюдение Qt.NoFocus, тач-зон >= 44x44 px и отсутствие утечек сигналов/таймеров/анимаций в cleanup().
```

---

### Этап 3. Адаптер настольной Яндекс.Музыки (`yandex-music`)

**Ответственные:** Исполнитель — `@fullstack-builder` | Pre-Flight проверка — `@code-review`

- **3.1. Зависимости и конфигурация:**
  - Добавить `yandex-music` в `requirements.txt` и `pyproject.toml` (опциональный импорт `HAS_YANDEX_MUSIC` с graceful degradation при отсутствии пакета/токена).
  - Добавить поле `yandex_music_token: str = ""` в `MediaConfig` (`core/config_schema.py`).
  - Добавить поле ввода токена (`QLineEdit.EchoMode.Password` + переключатель видимости) в `modules/media/settings_tab.py` с соблюдением правил anti lost-update `config.json` (перечитывание `load_config()` перед `save_config()`, проверка возвращаемого значения) и локализацией в `locales/*.json`.
- **3.2. Сервис `modules/media/yandex_service.py`:**
  - Фоновый клиент на базе `QThreadPool` / `QRunnable`, не блокирующий GUI-поток; сигналы `track_like_resolved`, `action_completed`.
  - Определение активности Яндекс.Музыки по `source_app` / `app_id` из SMTC.
  - Поиск `track_id` по `(title, artist)` с `OrderedDict` LRU-кэшем, кэширование и проверка статуса лайка (`users_likes_tracks()`).
  - Обработка действий `like` (добавление/снятие), `dislike` (дизлайк + автоматический `next` через `MediaCoordinator`/SMTC) и задел под получение плейлистов (`users_playlists_list()`).
- **3.3. Интеграция с `MediaCoordinator` (`modules/media/coordinator.py`):**
  - Обогащение `MediaTrackState` полями `like_state` и `can_like=True`, когда активна Яндекс.Музыка и клиент инициализирован.
  - Маршрутизация `"like"` и `"dislike"` в `_on_media_action_requested`, реакция на `bus.media_config_updated` для горячего обновления токена и очистка в `cleanup()`.
- **3.4. Тестирование Этапа 3:**
  - Написать unit-тесты в `tests/modules/media/test_yandex_service.py` с моками `yandex_music.Client` (отсутствие токена/пакета, сетевые ошибки, LRU-кэш, авто-скип при дизлайке) и проверить сохранение `yandex_music_token` без потери остальных секций `config.json`.

**Возможные проблемы и нюансы:**
- OAuth-токен никогда не должен попадать в логи (`logs/duckdock.log`), включая сообщения об ошибках HTTP-клиента.
- При быстром перелистывании треков нужен debounce (`~300 мс`) перед поиском `track_id` и кэширование списка лайкнутых треков в `set[str]`, чтобы не ловить rate-limit API.
- Тесты и приложение обязаны работать без установленного пакета `yandex-music`.

#### Запуск шагов 3.1–3.4:
```text
@fullstack-builder реализуй Этап 3 из .md/duck_yamu.md:
1. Добавь yandex-music в requirements.txt и pyproject.toml; добавь yandex_music_token в MediaConfig (core/config_schema.py) и UI-поле с EchoMode.Password в modules/media/settings_tab.py (с перечитыванием config.json перед сохранением и локализацией).
2. Создай modules/media/yandex_service.py с опциональным импортом yandex_music, LRU-кэшем track_id, кэшем лайкнутых ID, фоновыми задачами через QThreadPool, debounce и авто-скипом при dislike.
3. Подключи YandexMusicService к MediaCoordinator (modules/media/coordinator.py), добавь маршрутизацию like/dislike, реакцию на bus.media_config_updated и очистку в cleanup().
4. Напиши unit-тесты с моками yandex_music.Client (отсутствие токена/пакета, сетевые ошибки, кэш, anti lost-update настроек).
```

#### Pre-Flight проверка:
```text
@code-review проведи аудит Этапа 3 из .md/duck_yamu.md:
Проверь отсутствие блокировок GUI-потока при сетевых запросах, безопасное хранение/логирование токена (токен не должен попадать в логи), сохранность остальных секций config.json при сохранении настроек и graceful degradation без пакета yandex-music.
```

---

### Этап 4. Тестирование, документация и Release DoD

**Ответственные:** Исполнитель — `@git-release-master` | Финальная проверка — `@code-review`

- **4.1. Полный прогон проверок:**
  - `pytest tests/` (100% PASS)
  - `pytest tests/core/test_i18n_linter.py` (100% паритет RU/EN, 0 хардкода строк)
  - `ruff check .` (0 ошибок)
- **4.2. Синхронизация проектной документации:**
  - `.md/backend.md` (контракты `MediaTrackState`, `SmtcBridge`, `YandexMusicService`, `core/color_utils.py`, сигналы `EventBus`)
  - `.md/changelog.md` и версия в `pyproject.toml`
- **4.3. Синхронизация памяти проекта:**
  - MCP Serena (`architecture`)
  - MCP Memory Bank (`activeContext.md`, `progress.md`)
- **4.4. Подготовка коммита (Conventional Commits).**

#### Запуск Этапа 4 (Документация и Release DoD):
```text
@git-release-master выполни Этап 4 из .md/duck_yamu.md:
1. Запусти pytest tests/, pytest tests/core/test_i18n_linter.py и ruff check . — убедись в 100% прохождении.
2. Обнови .md/backend.md, .md/changelog.md и версию в pyproject.toml.
3. Актуализируй слепок архитектуры в Serena и файлы activeContext.md / progress.md в Memory Bank, подготовь коммит.
```
