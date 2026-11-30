"""
Контейнер сетки сенсорных кнопок DuckDeck.
"""
import logging
from typing import Dict, Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QGridLayout,
    QWidget,
)

from modules.deck.models import DeckActionConfig, DeckButtonConfig, DeckPageConfig
from modules.deck.widgets.deck_button import DeckButtonWidget, compute_deck_grid_metrics
from modules.deck.widgets.swipe_detector import DeckSwipeDetector

logger = logging.getLogger("duckdock.deck.grid")


class DeckGrid(QWidget):
    """
    Контейнер сетки сенсорных кнопок DuckDeck.
    Габариты строго 944x372 px (с отступами 12 px и промежутками 12 px).
    Матрица: 2 строки x 5 колонок = 10 кнопок на страницу.
    Кнопки фиксированного размера 174x168 px.
    Поддерживает распознавание 1-пальцевого горизонтального свайпа и сброс состояния кнопок.
    """
    button_triggered = Signal(object)  # DeckButtonConfig
    swipe_detected = Signal(str)  # "left" | "right"
    swipe_left = Signal()
    swipe_right = Signal()

    def __init__(self, parent: Optional[QWidget] = None, workspace_width: int = 920):
        super().__init__(parent)
        self.setObjectName("DeckGrid")
        self.setFocusPolicy(Qt.NoFocus)
        self._workspace_width = max(100, int(workspace_width))
        self.setFixedSize(self._workspace_width, 372)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._buttons: Dict[str, DeckButtonWidget] = {}

        # Детектор свайпа по сетке и кнопкам
        self.swipe_detector = DeckSwipeDetector(self)
        self.swipe_detector.swipe_detected.connect(self.swipe_detected)
        self.swipe_detector.swipe_left.connect(self.swipe_left)
        self.swipe_detector.swipe_right.connect(self.swipe_right)
        self.installEventFilter(self.swipe_detector)

        _, _, margin, spacing = compute_deck_grid_metrics(self._workspace_width, 2, 5)
        self.grid_layout = QGridLayout(self)
        self.grid_layout.setContentsMargins(margin, margin, margin, margin)
        self.grid_layout.setSpacing(spacing)

        # Анимация плавного проявления сетки при смене страниц (Fade-In 160 мс)
        self._opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity_effect)
        self._fade_anim = QPropertyAnimation(self._opacity_effect, b"opacity")
        self._fade_anim.setDuration(160)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_workspace_width(self, workspace_width: int) -> None:
        """Адаптировать ширину сетки, отступы и тайлы под новую ширину workspace."""
        self._workspace_width = max(100, int(workspace_width))
        self.setFixedSize(self._workspace_width, 372)
        _, _, margin, spacing = compute_deck_grid_metrics(self._workspace_width, 2, 5)
        self.grid_layout.setContentsMargins(margin, margin, margin, margin)
        self.grid_layout.setSpacing(spacing)
        for btn in self._buttons.values():
            tile_w, tile_h, _, _ = compute_deck_grid_metrics(
                self._workspace_width, btn.rows, btn.cols
            )
            btn.tile_width = tile_w
            btn.tile_height = tile_h
            btn.setFixedSize(tile_w, tile_h)

    def load_page(self, page_config: DeckPageConfig) -> None:
        """
        Загрузка страницы кнопок с очисткой предыдущих виджетов без утечек памяти.
        В DuckDeck v0.4.0 используется сетка 2x5 (10 кнопок на страницу).
        Все ячейки сетки всегда отображаются полноценными тайлами DeckButtonWidget.
        """
        # Очистка существующих элементов
        self.clear()

        # Плавный Fade-In эффект при загрузке страницы
        if hasattr(self, "_fade_anim"):
            self._fade_anim.stop()
            self._fade_anim.setStartValue(0.4)
            self._fade_anim.setEndValue(1.0)
            self._fade_anim.start()

        rows = min(page_config.grid_rows or 2, 2)
        cols = page_config.grid_cols or 5
        total_cells = rows * cols

        # Сопоставляем сконфигурированные кнопки по slot_index
        configured_by_slot: Dict[int, DeckButtonConfig] = {}
        for btn in page_config.buttons:
            if btn.slot_index is not None and 0 <= btn.slot_index < total_cells:
                configured_by_slot[btn.slot_index] = btn
            elif len(configured_by_slot) < total_cells:
                for s in range(total_cells):
                    if s not in configured_by_slot:
                        configured_by_slot[s] = btn
                        break

        for slot_idx in range(total_cells):
            row = slot_idx // cols
            col = slot_idx % cols

            if slot_idx in configured_by_slot:
                btn_cfg = configured_by_slot[slot_idx]
            else:
                btn_cfg = DeckButtonConfig(
                    id=f"btn_unconfigured_{page_config.id}_{slot_idx}",
                    slot_index=slot_idx,
                    name=f"Slot {slot_idx}",
                    title="",
                    category="system",
                    icon="",
                    color_accent="#38bdf8",
                    background_color="#161b26",
                    action=DeckActionConfig(action_type="hotkey", params={}),
                )

            btn_widget = DeckButtonWidget(
                button_config=btn_cfg,
                rows=rows,
                cols=cols,
                parent=self,
                workspace_width=self._workspace_width,
            )
            btn_widget.installEventFilter(self.swipe_detector)
            btn_widget.triggered.connect(self.button_triggered.emit)
            self.grid_layout.addWidget(btn_widget, row, col, Qt.AlignCenter)
            self._buttons[btn_cfg.id] = btn_widget

    def get_button(self, button_id: str) -> Optional[DeckButtonWidget]:
        """Получить виджет кнопки по ее ID."""
        return self._buttons.get(button_id)

    def update_page(self, page_config: DeckPageConfig) -> bool:
        """
        Обновляет кнопки текущей страницы in-place без пересоздания виджетов и мерцания.
        Возвращает True, если кнопки были успешно обновлены in-place,
        или False, если была выполнена полная перезагрузка сетки (load_page).
        """
        rows = min(page_config.grid_rows or 2, 2)
        cols = page_config.grid_cols or 5
        total_cells = rows * cols

        if not self._buttons or len(self._buttons) != total_cells:
            self.load_page(page_config)
            return False

        # Сопоставляем сконфигурированные кнопки по slot_index
        configured_by_slot: Dict[int, DeckButtonConfig] = {}
        for btn in page_config.buttons:
            if btn.slot_index is not None and 0 <= btn.slot_index < total_cells:
                configured_by_slot[btn.slot_index] = btn
            elif len(configured_by_slot) < total_cells:
                for s in range(total_cells):
                    if s not in configured_by_slot:
                        configured_by_slot[s] = btn
                        break

        # Находим существующие виджеты по слотам
        widgets_by_slot: Dict[int, DeckButtonWidget] = {}
        for w in self._buttons.values():
            s_idx = getattr(w.button_config, "slot_index", None)
            if s_idx is not None and s_idx not in widgets_by_slot:
                widgets_by_slot[s_idx] = w

        if len(widgets_by_slot) != total_cells:
            self.load_page(page_config)
            return False

        updated: Dict[str, DeckButtonWidget] = {}
        for slot_idx in range(total_cells):
            btn_widget = widgets_by_slot[slot_idx]
            if slot_idx in configured_by_slot:
                btn_cfg = configured_by_slot[slot_idx]
            else:
                btn_cfg = DeckButtonConfig(
                    id=f"btn_unconfigured_{page_config.id}_{slot_idx}",
                    slot_index=slot_idx,
                    name=f"Slot {slot_idx}",
                    title="",
                    category="system",
                    icon="",
                    color_accent="#38bdf8",
                    background_color="#161b26",
                    action=DeckActionConfig(action_type="hotkey", params={}),
                )
            btn_widget.update_config(btn_cfg)
            updated[btn_cfg.id] = btn_widget

        self._buttons = updated
        return True

    def get_buttons(self) -> Dict[str, DeckButtonWidget]:
        """Возвращает словарь всех активных кнопок сетки."""
        return self._buttons.copy()

    def clear(self) -> None:
        """Безопасная очистка сетки с удалением виджетов через deleteLater."""
        for btn in self._buttons.values():
            try:
                btn.removeEventFilter(self.swipe_detector)
            except Exception:
                pass
            btn.cleanup()
            btn.setParent(None)
            btn.deleteLater()
        self._buttons.clear()

        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def cleanup(self) -> None:
        """Освобождение ресурсов сетки."""
        if hasattr(self, "_fade_anim") and self._fade_anim.state() == QPropertyAnimation.State.Running:
            self._fade_anim.stop()
        self.clear()


__all__ = ["DeckGrid"]
