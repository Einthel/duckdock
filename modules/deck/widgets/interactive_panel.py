"""
Интерактивная сенсорная панель DuckDeck (DeckInteractivePanel).
Габариты: 920x216 px (Нижняя строка DuckDeck v0.4.0).
Архитектурные инварианты:
  - Наследование от TouchModuleView (Qt.NoFocus на всех элементах).
  - 3 горизонтальные секции: Левая (280x216), Центральная (360x216), Правая (280x216).
  - Центральная зона: сенсорный трек 1-пальцевого горизонтального свайпа.
  - Бесконфликтная изоляция от глобального 2-пальцевого фильтра TouchCursorFilter.
"""
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from core.ui_base import TouchModuleView
from modules.deck.widgets.center_section import DeckCenterSection
from modules.deck.widgets.dot_paging import DotPagingWidget
from modules.deck.widgets.left_section import DeckLeftSection
from modules.deck.widgets.right_section import DeckRightSection
from modules.deck.widgets.swipe_detector import DeckSwipeDetector


class DeckInteractivePanel(TouchModuleView):
    """
    Интерактивная сенсорная панель DuckDeck (920x216 px).
    Архитектурный инвариант:
      - TouchModuleView (Qt.NoFocus).
      - Объединяет 3 секции: Левая (280 px), Центральная (360 px), Правая (280 px).
      - Проксирует сигналы свайпа из центральной зоны.
    """

    swipe_detected = Signal(str)  # "left" | "right"
    swipe_left = Signal()
    swipe_right = Signal()

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        battery_strip: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DeckInteractivePanel")
        self.setFixedSize(920, 216)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_StyledBackground, True)

        self._battery_strip = battery_strip
        self._init_layout()
        self._connect_signals()

    def _init_layout(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 1. Левая секция: Медиа (280 px)
        self.left_section = DeckLeftSection(self)
        layout.addWidget(self.left_section)

        # 2. Центральная секция: Время, пагинация и свайп (360 px)
        self.center_section = DeckCenterSection(self)
        layout.addWidget(self.center_section)

        # 3. Правая секция: Телеметрия, батареи и настройки (280 px)
        self.right_section = DeckRightSection(self, battery_strip=self._battery_strip)
        layout.addWidget(self.right_section)

    def _connect_signals(self) -> None:
        self.center_section.swipe_detected.connect(self.swipe_detected)
        self.center_section.swipe_left.connect(self.swipe_left)
        self.center_section.swipe_right.connect(self.swipe_right)

    def trigger_swipe_feedback(self, direction: str) -> None:
        """Визуальный отклик свайпа в центральной секции."""
        self.center_section.trigger_swipe_feedback(direction)

    def set_page_count(self, count: int) -> None:
        self.center_section.set_page_count(count)

    def set_page_ids(self, page_ids: list[str]) -> None:
        self.center_section.set_page_ids(page_ids)

    def set_current_page(self, index: int, animated: bool = True) -> None:
        self.center_section.set_current_page(index, animated=animated)

    def get_current_page(self) -> int:
        return self.center_section.get_current_page()

    def get_current_page_id(self) -> Optional[str]:
        """Возвращает строковый ID активной страницы DuckDeck."""
        if hasattr(self, "center_section") and hasattr(self.center_section, "get_current_page_id"):
            return self.center_section.get_current_page_id()
        return None

    def set_status(self, message: str) -> None:
        """Трансляция статуса/уведомления в бегущую строку/тикер правой секции."""
        if hasattr(self, "right_section") and hasattr(self.right_section, "show_notification"):
            self.right_section.show_notification(message)

    def show_notification(self, message: str) -> None:
        """Алиас для set_status."""
        self.set_status(message)

    def retranslate_ui(self) -> None:
        """Каскадная ретрансляция всех трех секций."""
        if hasattr(self, "left_section"):
            self.left_section.retranslate_ui()
        if hasattr(self, "center_section"):
            self.center_section.retranslate_ui()
        if hasattr(self, "right_section"):
            self.right_section.retranslate_ui()

    def cleanup(self) -> None:
        """Каскадная очистка всех секций интерактивной панели."""
        self.left_section.cleanup()
        self.center_section.cleanup()
        self.right_section.cleanup()


__all__ = [
    "DeckSwipeDetector",
    "DotPagingWidget",
    "DeckCenterSection",
    "DeckLeftSection",
    "DeckRightSection",
    "DeckInteractivePanel",
]
