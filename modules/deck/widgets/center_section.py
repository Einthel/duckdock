"""
Центральная секция DeckInteractivePanel (DeckCenterSection, 360x216 px).
Включает часы HH:mm, локализованную дату, DotPagingWidget и детектор 1-пальцевого свайпа.
Инвариант: Qt.NoFocus.
"""
from typing import Any, Optional

from PySide6.QtCore import QDate, QEasingCurve, QLocale, Qt, QTime, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from core.i18n import I18nManager, t
from core.theme import ACCENT_CYAN, FONT_FAMILY_UI, TEXT_MUTED_SUBTLE
from modules.deck.widgets.dot_paging import DotPagingWidget
from modules.deck.widgets.swipe_detector import DeckSwipeDetector


class DeckCenterSection(QFrame):
    """
    Центральная секция DeckInteractivePanel (360x216 px).
    Включает:
      - Часы HH:mm (34 px Bold #38bdf8) и дату (11 px #64748b).
      - Виджет пагинации DotPagingWidget (● ○ ○).
      - Сенсорную зону 1-пальцевого горизонтального свайпа.
    Инвариант: Qt.NoFocus.
    """

    swipe_detected = Signal(str)  # "left" | "right"
    swipe_left = Signal()
    swipe_right = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DeckCenterSection")
        self.setFixedSize(360, 216)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        # Световая волна при свайпе
        self._swipe_glow_opacity: float = 0.0
        self._swipe_glow_dir: str = "left"

        self._swipe_anim = QVariantAnimation(self)
        self._swipe_anim.setDuration(350)
        self._swipe_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._swipe_anim.valueChanged.connect(self._on_swipe_glow_step)

        # Детектор свайпа
        self.swipe_detector = DeckSwipeDetector(self)
        self.swipe_detector.swipe_detected.connect(self.swipe_detected)
        self.swipe_detector.swipe_left.connect(self.swipe_left)
        self.swipe_detector.swipe_right.connect(self.swipe_right)

        # Синхронная визуальная реакция на жесты свайпа
        self.swipe_detector.swipe_left.connect(lambda: self.trigger_swipe_feedback("left"))
        self.swipe_detector.swipe_right.connect(lambda: self.trigger_swipe_feedback("right"))

        # Перехват событий на секции и дочерних элементах
        self.installEventFilter(self.swipe_detector)

        self._init_ui()
        self._init_clock()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 16)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignCenter)

        # 1. Часы HH:mm
        self.lbl_clock = QLabel("00:00", self)
        self.lbl_clock.setObjectName("DeckClockLabel")
        self.lbl_clock.setAlignment(Qt.AlignCenter)
        self.lbl_clock.setFocusPolicy(Qt.NoFocus)
        self.lbl_clock.setStyleSheet(
            f"color: {ACCENT_CYAN}; font-size: 34px; font-weight: bold; font-family: {FONT_FAMILY_UI};"
        )
        self.lbl_clock.installEventFilter(self.swipe_detector)
        layout.addWidget(self.lbl_clock)

        # 2. Дата
        self.lbl_date = QLabel("", self)
        self.lbl_date.setObjectName("DeckDateLabel")
        self.lbl_date.setAlignment(Qt.AlignCenter)
        self.lbl_date.setFocusPolicy(Qt.NoFocus)
        self.lbl_date.setStyleSheet(f"color: {TEXT_MUTED_SUBTLE}; font-size: 11px;")
        self.lbl_date.installEventFilter(self.swipe_detector)
        layout.addWidget(self.lbl_date)

        # Распорка перед пагинацией
        layout.addSpacing(6)

        # 3. Виджет пагинации
        self.dots = DotPagingWidget(page_count=3, current_page=0, parent=self)
        self.dots.setObjectName("DeckDotPaging")
        layout.addWidget(self.dots, 0, Qt.AlignHCenter)

    def _init_clock(self) -> None:
        self._update_time()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._update_time)
        self._timer.start()

    def _update_time(self) -> None:
        now = QTime.currentTime()
        self.lbl_clock.setText(now.toString("HH:mm"))
        today = QDate.currentDate()
        months = t("common.calendar.months")
        days = t("common.calendar.days")
        if isinstance(months, list) and isinstance(days, list):
            m_idx = today.month() - 1
            d_idx = today.dayOfWeek() - 1
            month_str = months[m_idx] if 0 <= m_idx < len(months) else ""
            day_str = days[d_idx] if 0 <= d_idx < len(days) else ""
            self.lbl_date.setText(f"{today.day()} {month_str}, {day_str}")
        else:
            lang = I18nManager().get_language()
            qloc = QLocale(QLocale.Language.Russian if lang == "ru" else QLocale.Language.English)
            self.lbl_date.setText(qloc.toString(today, "d MMM, ddd"))

    def retranslate_ui(self) -> None:
        """Обновление даты при смене языка."""
        self._update_time()

    def _on_swipe_glow_step(self, val: Any) -> None:
        self._swipe_glow_opacity = float(val)
        self.update()

    def trigger_swipe_feedback(self, direction: str) -> None:
        """Запуск визуальной волны свайпа и вспышки шеврона пагинации."""
        self._swipe_glow_dir = direction
        self.dots.flash_chevron(direction)
        if self._swipe_anim.state() == QVariantAnimation.State.Running:
            self._swipe_anim.stop()
        self._swipe_anim.setStartValue(1.0)
        self._swipe_anim.setEndValue(0.0)
        self._swipe_anim.start()

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        if self._swipe_glow_opacity > 0.01:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            w = self.width()
            h = self.height()
            if self._swipe_glow_dir == "left":
                grad = QLinearGradient(w, 0, 0, 0)
            else:
                grad = QLinearGradient(0, 0, w, 0)
            alpha = int(35 * self._swipe_glow_opacity)
            grad.setColorAt(0.0, QColor(56, 189, 248, alpha))
            grad.setColorAt(0.5, QColor(56, 189, 248, int(alpha * 0.3)))
            grad.setColorAt(1.0, QColor(56, 189, 248, 0))
            painter.fillRect(0, 0, w, h, QBrush(grad))
            painter.end()

    def set_page_count(self, count: int) -> None:
        self.dots.set_page_count(count)

    def set_page_ids(self, page_ids: list[str]) -> None:
        self.dots.set_page_ids(page_ids)

    def set_current_page(self, index: int, animated: bool = True) -> None:
        self.dots.set_current_page(index, animated=animated)

    def get_current_page(self) -> int:
        return self.dots.current_page()

    def get_current_page_id(self) -> Optional[str]:
        """Возвращает строковый ID активной страницы из виджета пагинации."""
        if hasattr(self, "dots") and hasattr(self.dots, "get_current_page_id"):
            return self.dots.get_current_page_id()
        return None

    def cleanup(self) -> None:
        """Остановка таймеров секции и анимаций."""
        if hasattr(self, "_timer") and self._timer.isActive():
            self._timer.stop()
        if hasattr(self, "_swipe_anim") and self._swipe_anim.state() == QVariantAnimation.State.Running:
            self._swipe_anim.stop()
        if hasattr(self, "dots") and hasattr(self.dots, "cleanup"):
            self.dots.cleanup()
