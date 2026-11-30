"""
Сенсорный тайл кнопки макро-панели DuckDeck.
"""
import os
import time
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, QTimer, Signal, QPointF, QEvent
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from modules.deck.models import DeckButtonConfig
from modules.deck.widgets.swipe_detector import _extract_point_pos


def compute_deck_grid_metrics(
    workspace_width: int = 920,
    rows: int = 2,
    cols: int = 5,
) -> tuple[int, int, int, int]:
    """Вычислить (tile_width, tile_height, margin, spacing) адаптивно под workspace_width."""
    w = max(100, int(workspace_width))
    safe_cols = max(1, int(cols))
    margin = 10 if w <= 920 else 12
    spacing = margin
    avail = max(100, w - 2 * margin - (safe_cols - 1) * spacing)
    if safe_cols == 6 or rows == 4:
        tile_width = min(143, avail // safe_cols)
        tile_height = 123
    else:
        max_w = 170 if w <= 920 else 174
        tile_width = min(max_w, avail // safe_cols)
        tile_height = 168
    return tile_width, tile_height, margin, spacing


class DeckButtonWidget(QFrame):
    """
    Базовый сенсорный тайл макро-панели DuckDeck.
    Инварианты:
      - Qt.NoFocus и Qt.WA_AcceptTouchEvents.
      - Адаптивные габариты: 170x168 px при workspace_width=920 (2x5) или 141x123 px (4x6).
      - Визуальная тактильность без залипающего :hover (через свойство [state="..."]).
      - Сдвиг содержимого _content_offset (вдавливание и шейк) без поломки внешнего QGridLayout.
    """
    triggered = Signal(object)  # DeckButtonConfig

    def __init__(
        self,
        button_config: DeckButtonConfig,
        rows: int = 2,
        cols: int = 5,
        parent: Optional[QWidget] = None,
        workspace_width: int = 920,
    ):
        super().__init__(parent)
        self.button_config = button_config
        self.rows = rows
        self.cols = cols
        self._workspace_width = max(100, int(workspace_width))

        # Инварианты фокуса и сенсорного ввода
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setObjectName("DeckButtonWidget")
        self.setProperty("class", "deck-button")

        # Геометрия тайла под сетку
        self.tile_width, self.tile_height, _, _ = compute_deck_grid_metrics(
            self._workspace_width, self.rows, self.cols
        )
        if self.cols == 6 or self.rows == 4:
            self.corner_radius = 10
            self.icon_font_size = 42
            self.title_font_size = 11
            self.status_font_size = 9
        else:
            self.corner_radius = 14
            self.icon_font_size = 52
            self.title_font_size = 13
            self.status_font_size = 10

        self.setFixedSize(self.tile_width, self.tile_height)

        # Состояния и тактильный сдвиг содержимого
        self._state: str = "idle"
        self._is_pressed: bool = False
        self._swipe_consumed: bool = False
        self._press_start_pos: Optional[QPointF] = None
        self._press_start_time: float = 0.0
        self._swipe_threshold_dx: float = 20.0
        self._content_offset_x: int = 0
        self._content_offset_y: int = 0

        # Таймеры анимаций
        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.timeout.connect(self._on_reset_timeout)

        self._shake_timer = QTimer(self)
        self._shake_timer.setInterval(35)
        self._shake_timer.timeout.connect(self._on_shake_tick)
        self._shake_sequence: List[int] = []
        self._shake_step: int = 0

        # Построение разметки
        self._setup_ui()
        self.set_state("idle")

    def _setup_ui(self) -> None:
        """Инициализация внутренней компоновки и элементов тайла."""
        self._content_layout = QVBoxLayout(self)
        self._content_layout.setSpacing(4)
        self._apply_content_offset()

        # Иконка тайла
        self.lbl_icon = QLabel("", self)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setFocusPolicy(Qt.NoFocus)
        self.lbl_icon.setStyleSheet(
            f"font-size: {self.icon_font_size}px; color: {self.button_config.color_accent};"
        )
        self._render_icon()
        self._content_layout.addWidget(self.lbl_icon, 1)

        # Заголовок тайла
        self.lbl_title = QLabel(self.button_config.title, self)
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        self.lbl_title.setProperty("class", "deck-btn-title")

        font_size = self.button_config.font_size or self.title_font_size
        font_color = self.button_config.font_color or ""
        font_style = f"font-size: {font_size}px;"
        if font_color:
            font_style += f" color: {font_color};"
        self.lbl_title.setStyleSheet(font_style)
        self.lbl_title.setVisible(not self.button_config.hide_title)
        self._content_layout.addWidget(self.lbl_title)

        # Метка статуса (Live Dynamic Tiles)
        self.lbl_status = QLabel("", self)
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setFocusPolicy(Qt.NoFocus)
        self.lbl_status.setProperty("class", "deck-btn-status")
        self.lbl_status.setStyleSheet(f"font-size: {self.status_font_size}px;")
        self.lbl_status.setVisible(False)
        self._content_layout.addWidget(self.lbl_status)

        # Выравнивание текста
        if self.button_config.text_alignment == "top":
            self._content_layout.removeWidget(self.lbl_title)
            self._content_layout.removeWidget(self.lbl_icon)
            self._content_layout.removeWidget(self.lbl_status)
            self._content_layout.addWidget(self.lbl_title)
            self._content_layout.addWidget(self.lbl_icon)
            self._content_layout.addWidget(self.lbl_status)

        # Применение скругления через локальный стиль
        self._update_border_style()

    def _update_border_style(self) -> None:
        """Синхронизирует радиус скругления с геометрией сетки."""
        self.setStyleSheet(
            f"QFrame.deck-button {{ border-radius: {self.corner_radius}px; }}"
        )

    @property
    def state(self) -> str:
        """Текущее состояние тайла."""
        return self._state

    @property
    def is_pressed(self) -> bool:
        """Флаг активного нажатия кнопки."""
        return self._is_pressed

    @property
    def swipe_consumed(self) -> bool:
        """Флаг поглощения жестом (подавление клика при отпускании)."""
        return self._swipe_consumed

    def cancel_press(self) -> None:
        """Принудительный сброс состояния нажатия при распознанном жесте или свайпе."""
        self._is_pressed = False
        self._swipe_consumed = True
        self.set_state("idle")

    @property
    def content_offset(self) -> Tuple[int, int]:
        """Текущий вектор тактильного сдвига содержимого (dx, dy)."""
        return (self._content_offset_x, self._content_offset_y)

    def set_content_offset(self, dx: int, dy: int) -> None:
        """Устанавливает смещение содержимого без изменения внешней геометрии в QGridLayout."""
        self._content_offset_x = dx
        self._content_offset_y = dy
        self._apply_content_offset()

    def _apply_content_offset(self) -> None:
        """Применяет смещение содержимого через внутренние поля макета."""
        base_margin = 8
        left = max(0, base_margin + self._content_offset_x)
        top = max(0, base_margin + self._content_offset_y)
        right = max(0, base_margin - self._content_offset_x)
        bottom = max(0, base_margin - self._content_offset_y)
        self._content_layout.setContentsMargins(left, top, right, bottom)

    def set_state(self, state: str) -> None:
        """
        Переключение визуального состояния тайла:
        - 'idle': базовое фоновое состояние.
        - 'pressed': тактильное вдавливание (+2 px вниз) и затемнение.
        - 'executing': индикация исполнения (акцентная рамка).
        - 'success': кратковременная изумрудная рамка (600 мс).
        - 'error': рубиновая рамка (800 мс) и шейк содержимого _content_offset.
        """
        self._state = state
        self.setProperty("state", state)

        # Остановка таймеров
        self._reset_timer.stop()
        if state != "error" and self._shake_timer.isActive():
            self._shake_timer.stop()

        if state == "idle":
            self.set_content_offset(0, 0)

        elif state == "pressed":
            # Тактильное вдавливание содержимого на 2 px вниз
            self.set_content_offset(0, 2)
            # Защитный таймаут от залипания тач-касания (3 сек)
            self._reset_timer.start(3000)

        elif state == "executing":
            self.set_content_offset(0, 0)
            # Сторожевой таймер (Watchdog): авто-сброс подсветки через 4 сек при задержке/зависании
            self._reset_timer.start(4000)

        elif state == "success":
            self.set_content_offset(0, 0)
            self._reset_timer.start(600)

        elif state == "error":
            # Запуск шейк-анимации содержимого
            self._start_shake()
            self._reset_timer.start(800)

        # Обновление стилей Qt
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def _start_shake(self) -> None:
        """Инициализация последовательности тактильного шейка."""
        self._shake_sequence = [-6, 6, -4, 4, -2, 2, 0]
        self._shake_step = 0
        self._shake_timer.start()

    def _on_shake_tick(self) -> None:
        """Шаг тактильного колебания содержимого тайла."""
        if self._shake_step < len(self._shake_sequence):
            dx = self._shake_sequence[self._shake_step]
            self.set_content_offset(dx, 0)
            self._shake_step += 1
        else:
            self._shake_timer.stop()
            self.set_content_offset(0, 0)

    def _on_reset_timeout(self) -> None:
        """Автоматический возврат в состояние idle."""
        self.set_state("idle")

    def _resolve_icon_file(self, candidate: Optional[str]) -> Optional[str]:
        """Ищет файл иконки по абсолютному пути, относительно cwd или каталога resources/."""
        if not candidate or not isinstance(candidate, str):
            return None
        clean = candidate.strip()
        if not clean:
            return None

        search_paths = [
            clean,
            os.path.join("resources", clean),
            os.path.join("resources", "deck", clean),
            os.path.join("resources", "deck", "icons", "deck", clean),
        ]
        for path in search_paths:
            if os.path.isfile(path):
                return path
        return None

    def _render_icon(self, icon_str_or_path: Optional[str] = None) -> None:
        """
        Полиморфный рендеринг иконки тайла:
        если передан существующий графический файл (PNG/SVG/ICO), отрисовывает QPixmap
        в заданном icon_size с Qt.KeepAspectRatio; иначе — отображает Unicode/эмодзи.
        """
        candidates: List[Optional[str]] = (
            [icon_str_or_path]
            if icon_str_or_path is not None
            else [self.button_config.icon_path, self.button_config.icon]
        )
        resolved_file: Optional[str] = None
        for cand in candidates:
            resolved_file = self._resolve_icon_file(cand)
            if resolved_file is not None:
                break

        if resolved_file is not None:
            pixmap = QPixmap(resolved_file)
            if not pixmap.isNull():
                reserve_h = 0 if self.button_config.hide_title else (self.title_font_size + 14)
                max_w = max(48, self.tile_width - 24)
                max_h = max(48, self.tile_height - 20 - reserve_h)
                scaled = pixmap.scaled(
                    max_w,
                    max_h,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                self.lbl_icon.setText("")
                self.lbl_icon.setPixmap(scaled)
                return

        self.lbl_icon.setPixmap(QPixmap())
        fallback_text = (
            icon_str_or_path
            if icon_str_or_path is not None
            else (self.button_config.icon or "")
        )
        self.lbl_icon.setText(fallback_text)

    def update_status(
        self,
        status_text: Optional[str] = None,
        icon: Optional[str] = None,
        title: Optional[str] = None,
        badge_color: Optional[str] = None,
    ) -> None:
        """Централизованное обновление динамического содержимого живого тайла."""
        if icon is not None:
            self._render_icon(icon)
        if title is not None:
            self.lbl_title.setText(title)
        if status_text is not None:
            clean_status = status_text.strip()
            if clean_status:
                self.lbl_status.setText(clean_status)
                self.lbl_status.setVisible(True)
                if badge_color:
                    self.lbl_status.setStyleSheet(
                        f"font-size: {self.status_font_size}px; color: {badge_color}; "
                        f"border: 1px solid {badge_color}; border-radius: 4px; padding: 1px 4px;"
                    )
                else:
                    self.lbl_status.setStyleSheet(f"font-size: {self.status_font_size}px;")
            else:
                self.lbl_status.setText("")
                self.lbl_status.setVisible(False)

    def apply_peripherals_snapshot(self, items: list) -> None:
        """Обновляет живой тайл батареи по status_source='battery:...'."""
        src = getattr(self.button_config, "status_source", None) or ""
        if not src.startswith("battery:"):
            return

        selector = src[len("battery:"):].strip()
        active = [d for d in (items or []) if isinstance(d, dict) and d.get("is_connected", True)]
        target = None

        if selector == "lowest":
            with_pct = [d for d in active if d.get("battery_percent") is not None]
            if with_pct:
                target = min(with_pct, key=lambda d: int(d["battery_percent"]))
        elif selector.startswith("category:"):
            cat = selector[len("category:"):].strip()
            for d in active:
                if d.get("category") == cat:
                    target = d
                    break
        else:
            for d in (items or []):
                if isinstance(d, dict) and d.get("device_id") == selector:
                    target = d
                    break

        if target is None or not target.get("is_connected", True):
            self.update_status(status_text="--%", badge_color="#64748b")
            return

        pct = target.get("battery_percent")
        is_charging = bool(target.get("is_charging", False))
        cat_icons = {"mouse": "🖱", "keyboard": "⌨", "headset": "🎧", "gamepad": "🎮"}
        icon = cat_icons.get(str(target.get("category", "")), "🔋")
        if pct is None:
            self.update_status(status_text="--%", icon=icon, badge_color="#94a3b8")
            return

        pct_val = int(pct)
        if is_charging:
            color = "#38bdf8"
            text = f"⚡ {pct_val}%"
        elif pct_val > 40:
            color = "#4ade80"
            text = f"{pct_val}%"
        elif pct_val > 15:
            color = "#fbbf24"
            text = f"{pct_val}%"
        else:
            color = "#f87171"
            text = f"{pct_val}%"
        self.update_status(status_text=text, icon=icon, badge_color=color)

    def update_config(self, button_config: DeckButtonConfig) -> None:
        """Обновляет конфигурацию кнопки in-place без пересоздания виджета."""
        self.button_config = button_config
        color = button_config.color_accent or "#38bdf8"
        self.lbl_icon.setStyleSheet(
            f"font-size: {self.icon_font_size}px; color: {color};"
        )
        self._render_icon()
        self.lbl_title.setText(button_config.title or "")

        font_size = button_config.font_size or self.title_font_size
        font_color = button_config.font_color or ""
        font_style = f"font-size: {font_size}px;"
        if font_color:
            font_style += f" color: {font_color};"
        self.lbl_title.setStyleSheet(font_style)
        self.lbl_title.setVisible(not button_config.hide_title)

        if button_config.text_alignment == "top":
            self._content_layout.removeWidget(self.lbl_title)
            self._content_layout.removeWidget(self.lbl_icon)
            self._content_layout.removeWidget(self.lbl_status)
            self._content_layout.addWidget(self.lbl_title)
            self._content_layout.addWidget(self.lbl_icon)
            self._content_layout.addWidget(self.lbl_status)
        else:
            self._content_layout.removeWidget(self.lbl_title)
            self._content_layout.removeWidget(self.lbl_icon)
            self._content_layout.removeWidget(self.lbl_status)
            self._content_layout.addWidget(self.lbl_icon)
            self._content_layout.addWidget(self.lbl_title)
            self._content_layout.addWidget(self.lbl_status)

        if button_config.status_source:
            self.lbl_status.setVisible(True)
        else:
            self.lbl_status.setVisible(False)
            self.lbl_status.setText("")

    # ---------------------------------------------------------
    # Сенсорные и мышиные события (Stealth / Anti-Sticky Hover)
    # ---------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._is_pressed = True
            self._swipe_consumed = False
            pos = event.position() if hasattr(event, "position") else event.pos()
            self._press_start_pos = QPointF(pos.x(), pos.y())
            self._press_start_time = time.monotonic()
            self.set_state("pressed")
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_pressed and self._press_start_pos is not None:
            pos = event.position() if hasattr(event, "position") else event.pos()
            dx = pos.x() - self._press_start_pos.x()
            if abs(dx) >= self._swipe_threshold_dx:
                self.cancel_press()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            # Если жест был распознан как свайп или превысил порог смещения, клик подавляется
            if self._swipe_consumed:
                self._swipe_consumed = False
                self._is_pressed = False
                self.set_state("idle")
                event.accept()
                return

            if self._is_pressed:
                self._is_pressed = False
                # Проверяем, отпущена ли точка внутри геометрии кнопки
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                if self.rect().contains(pos):
                    self.set_state("executing")
                    self.triggered.emit(self.button_config)
                else:
                    self.set_state("idle")
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        if self._is_pressed:
            self._is_pressed = False
            self.set_state("idle")
        super().leaveEvent(event)

    def event(self, event: QEvent) -> bool:
        """
        Перехват тач-событий (QTouchEvent) для кинематического сброса и
        бесконфликтной изоляции от двухпальцевого фильтра TouchCursorFilter.
        """
        etype = event.type()
        if etype in (
            QEvent.Type.TouchBegin,
            QEvent.Type.TouchUpdate,
            QEvent.Type.TouchEnd,
            QEvent.Type.TouchCancel,
        ):
            points = []
            if hasattr(event, "points"):
                points = event.points()
            elif hasattr(event, "touchPoints"):
                points = event.touchPoints()

            # 2 пальца и более -> жест переключения вкладок TouchCursorFilter
            # Кнопка сбрасывается в idle и не блокирует событие
            if len(points) > 1:
                if self._is_pressed:
                    self.cancel_press()
                else:
                    self._swipe_consumed = True
                return False

            if etype == QEvent.Type.TouchBegin and len(points) == 1:
                pt_pos = _extract_point_pos(points[0])
                self._press_start_pos = pt_pos
                self._press_start_time = time.monotonic()
                self._swipe_consumed = False

            elif etype == QEvent.Type.TouchUpdate and len(points) == 1:
                if self._is_pressed and self._press_start_pos is not None:
                    curr = _extract_point_pos(points[0])
                    dx = curr.x() - self._press_start_pos.x()
                    if abs(dx) >= self._swipe_threshold_dx:
                        self.cancel_press()

            elif etype in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
                if self._swipe_consumed:
                    self._is_pressed = False
                    self.set_state("idle")

        return super().event(event)

    def cleanup(self) -> None:
        """Остановка всех активных таймеров виджета."""
        if self._reset_timer.isActive():
            self._reset_timer.stop()
        if self._shake_timer.isActive():
            self._shake_timer.stop()


__all__ = ["DeckButtonWidget"]
