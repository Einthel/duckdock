"""
Сенсорный индикатор страниц (DotPagingWidget) для DuckDeck.
Точки 14 px, отступы 8 px, активная #38bdf8, неактивная #334155.
Инвариант: Qt.NoFocus.
"""
from typing import Any, Optional

from PySide6.QtCore import QEasingCurve, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget

from core.event_bus import bus
from core.theme import (
    ACCENT_CYAN,
    BORDER_HOVER,
    BORDER_SURFACE_2,
    SURFACE_2_CARD,
    TEXT_SLOT_INDEX,
    TOUCH_MIN_SIZE,
)


class DotPagingWidget(QWidget):
    """
    Сенсорный индикатор страниц (● ○ ○).
    Точки 14 px, отступы 8 px, активная #38bdf8, неактивная #334155.
    Инвариант: Qt.NoFocus.
    Поддерживает:
      - Плавную кинетическую анимацию перемещения активной точки (QVariantAnimation, 220 мс).
      - Капсульный контур (Swipe Track Pill) с направляющими шевронами ‹ и ›.
      - Неоновый световой импульс шевронов при свайпе (flash_chevron).
    """

    page_selected = Signal(int)

    def __init__(
        self,
        page_count: int = 3,
        current_page: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.NoFocus)
        self._page_count = max(1, page_count)
        self._current_page = current_page
        self._page_ids: list[str] = []
        self._dot_size = 14
        self._dot_spacing = 8
        self._anim_pos = float(current_page)
        self.setFixedHeight(TOUCH_MIN_SIZE)
        self.setMinimumWidth(max(TOUCH_MIN_SIZE, self._calculate_width()))

        # Анимация перемещения активной точки
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_step)

        # Световой отклик шевронов при свайпе (0.0 .. 1.0)
        self._left_glow: float = 0.0
        self._right_glow: float = 0.0

        self._chevron_anim_left = QVariantAnimation(self)
        self._chevron_anim_left.setDuration(300)
        self._chevron_anim_left.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._chevron_anim_left.valueChanged.connect(self._on_left_glow_step)

        self._chevron_anim_right = QVariantAnimation(self)
        self._chevron_anim_right.setDuration(300)
        self._chevron_anim_right.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._chevron_anim_right.valueChanged.connect(self._on_right_glow_step)

    def _on_anim_step(self, value: Any) -> None:
        self._anim_pos = float(value)
        self.update()

    def _on_left_glow_step(self, val: Any) -> None:
        self._left_glow = float(val)
        self.update()

    def _on_right_glow_step(self, val: Any) -> None:
        self._right_glow = float(val)
        self.update()

    def flash_chevron(self, direction: str) -> None:
        """Вспышка направляющего шеврона при свайпе."""
        if direction in ("left", "next"):
            # Свайп влево ведет на следующую страницу (правый шеврон ›)
            if self._chevron_anim_right.state() == QVariantAnimation.State.Running:
                self._chevron_anim_right.stop()
            self._chevron_anim_right.setStartValue(1.0)
            self._chevron_anim_right.setEndValue(0.0)
            self._chevron_anim_right.start()
        elif direction in ("right", "prev"):
            # Свайп вправо ведет на предыдущую страницу (левый шеврон ‹)
            if self._chevron_anim_left.state() == QVariantAnimation.State.Running:
                self._chevron_anim_left.stop()
            self._chevron_anim_left.setStartValue(1.0)
            self._chevron_anim_left.setEndValue(0.0)
            self._chevron_anim_left.start()

    def _calculate_width(self) -> int:
        total_dots = self._page_count * self._dot_size + (self._page_count - 1) * self._dot_spacing
        return total_dots + 64

    def set_page_count(self, count: int) -> None:
        self._page_count = max(1, count)
        if self._current_page >= self._page_count:
            self._current_page = self._page_count - 1
            self._anim_pos = float(self._current_page)
        self.setMinimumWidth(self._calculate_width())
        self.update()

    def set_page_ids(self, page_ids: list[str]) -> None:
        """Регистрация идентификаторов страниц профиля."""
        self._page_ids = list(page_ids)
        self.set_page_count(len(page_ids))

    def set_current_page(self, index: int, animated: bool = True) -> None:
        if 0 <= index < self._page_count:
            old_page = self._current_page
            self._current_page = index
            if animated and old_page != index:
                if self._anim.state() == QVariantAnimation.State.Running:
                    self._anim.stop()
                self._anim.setStartValue(self._anim_pos)
                self._anim.setEndValue(float(index))
                self._anim.start()
            else:
                if self._anim.state() == QVariantAnimation.State.Running:
                    self._anim.stop()
                self._anim_pos = float(index)
                self.update()

    def current_page(self) -> int:
        return self._current_page

    def get_current_page_id(self) -> Optional[str]:
        """Возвращает строковый ID текущей страницы или 'page_X'."""
        if self._page_ids and 0 <= self._current_page < len(self._page_ids):
            return self._page_ids[self._current_page]
        return f"page_{self._current_page}"

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        total_dots_width = self._page_count * self._dot_size + (self._page_count - 1) * self._dot_spacing
        start_x = (self.width() - total_dots_width) // 2
        center_y = self.height() // 2

        # 1. Фоновая капсула (Pill Container)
        pill_pad_x = 22
        pill_left = start_x - pill_pad_x
        pill_width = total_dots_width + pill_pad_x * 2
        pill_height = 24
        pill_top = center_y - pill_height // 2

        max_glow = max(self._left_glow, self._right_glow)
        if max_glow > 0.05:
            r = int(35 + (56 - 35) * max_glow)
            g = int(43 + (189 - 43) * max_glow)
            b = int(62 + (248 - 62) * max_glow)
            border_pen = QPen(QColor(r, g, b), 1)
        else:
            border_pen = QPen(QColor(BORDER_SURFACE_2), 1)

        painter.setBrush(QBrush(QColor(SURFACE_2_CARD)))
        painter.setPen(border_pen)
        painter.drawRoundedRect(pill_left, pill_top, pill_width, pill_height, 12, 12)

        # 2. Шевроны по краям капсулы (‹ и ›)
        font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        painter.setFont(font)

        # Левый шеврон ‹
        if self._left_glow > 0.05:
            lr = int(71 + (56 - 71) * self._left_glow)
            lg = int(85 + (189 - 85) * self._left_glow)
            lb = int(105 + (248 - 105) * self._left_glow)
            painter.setPen(QColor(lr, lg, lb))
        else:
            painter.setPen(QColor(TEXT_SLOT_INDEX))
        painter.drawText(pill_left + 7, center_y + 4, "‹")

        # Правый шеврон ›
        if self._right_glow > 0.05:
            rr = int(71 + (56 - 71) * self._right_glow)
            rg = int(85 + (189 - 85) * self._right_glow)
            rb = int(105 + (248 - 105) * self._right_glow)
            painter.setPen(QColor(rr, rg, rb))
        else:
            painter.setPen(QColor(TEXT_SLOT_INDEX))
        painter.drawText(pill_left + pill_width - 14, center_y + 4, "›")

        # 3. Фоновые неактивные точки (10 px, центрирование в слоте 14 px)
        inactive_color = QColor(BORDER_HOVER)
        for i in range(self._page_count):
            x = start_x + i * (self._dot_size + self._dot_spacing)
            y = center_y - self._dot_size // 2
            painter.setBrush(QBrush(inactive_color))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(x + 2, y + 2, self._dot_size - 4, self._dot_size - 4)

        # 4. Скользящая активная точка (14 px)
        active_color = QColor(ACCENT_CYAN)
        active_x = start_x + self._anim_pos * (self._dot_size + self._dot_spacing)
        active_y = center_y - self._dot_size // 2
        painter.setBrush(QBrush(active_color))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(int(round(active_x)), int(round(active_y)), self._dot_size, self._dot_size)

        painter.end()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        total_dots_width = self._page_count * self._dot_size + (self._page_count - 1) * self._dot_spacing
        start_x = (self.width() - total_dots_width) // 2
        click_x = event.position().x() if hasattr(event, "position") else event.x()

        # Клик по левому шеврону ‹ (prev)
        if click_x < start_x - 4 and self._current_page > 0:
            self.set_current_page(self._current_page - 1, animated=True)
            self.flash_chevron("right")
            self.page_selected.emit(self._current_page)
            page_id = (
                self._page_ids[self._current_page]
                if (self._page_ids and self._current_page < len(self._page_ids))
                else f"page_{self._current_page}"
            )
            bus.deck_page_changed.emit(page_id)
            return

        # Клик по правому шеврону › (next)
        if click_x > start_x + total_dots_width + 4 and self._current_page < self._page_count - 1:
            self.set_current_page(self._current_page + 1, animated=True)
            self.flash_chevron("left")
            self.page_selected.emit(self._current_page)
            page_id = (
                self._page_ids[self._current_page]
                if (self._page_ids and self._current_page < len(self._page_ids))
                else f"page_{self._current_page}"
            )
            bus.deck_page_changed.emit(page_id)
            return

        # Клик по конкретной точке
        for i in range(self._page_count):
            dot_left = start_x + i * (self._dot_size + self._dot_spacing) - 4
            dot_right = dot_left + self._dot_size + 8
            if dot_left <= click_x <= dot_right:
                self.set_current_page(i, animated=True)
                self.page_selected.emit(i)
                page_id = self._page_ids[i] if (self._page_ids and i < len(self._page_ids)) else f"page_{i}"
                bus.deck_page_changed.emit(page_id)
                break

    def cleanup(self) -> None:
        """Остановка анимаций при уничтожении виджета."""
        if hasattr(self, "_anim") and self._anim.state() == QVariantAnimation.State.Running:
            self._anim.stop()
        if hasattr(self, "_chevron_anim_left") and self._chevron_anim_left.state() == QVariantAnimation.State.Running:
            self._chevron_anim_left.stop()
        if hasattr(self, "_chevron_anim_right") and self._chevron_anim_right.state() == QVariantAnimation.State.Running:
            self._chevron_anim_right.stop()
