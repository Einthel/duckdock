"""
Стрип выбора акцентного цвета кнопки (ColorAccentPicker).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from modules.deck.editor.styles import BORDER_SURFACE_2
from modules.deck.editor.widgets.property_subforms.constants import ACCENT_COLORS


class ColorAccentPicker(QWidget):
    """Горизонтальный стрип выбора акцентного цвета кнопки из 5 круглых свотчей."""

    color_selected = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("colorAccentPicker")
        self.setFixedSize(82, 22)

        self._current_color: str = ACCENT_COLORS[0]
        self._buttons: list[QPushButton] = []

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(3)
        layout.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        for col in ACCENT_COLORS:
            btn = QPushButton(self)
            btn.setProperty("class", "ColorAccentSwatch")
            btn.setFixedSize(14, 14)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setStyleSheet(
                f"background-color: {col}; border-radius: 7px; border: 1px solid {BORDER_SURFACE_2};"
            )
            btn.clicked.connect(lambda checked=False, c=col: self._on_color_clicked(c))
            layout.addWidget(btn)
            self._buttons.append(btn)

        self.set_color(self._current_color)

    def get_color(self) -> str:
        return self._current_color

    def set_color(self, hex_color: str) -> None:
        target = hex_color.lower().strip() if hex_color else ACCENT_COLORS[0]
        self._current_color = hex_color or ACCENT_COLORS[0]
        matched = False
        for btn, col in zip(self._buttons, ACCENT_COLORS):
            is_active = col.lower() == target
            if is_active:
                matched = True
                self._current_color = col
                btn.setProperty("selected", "true")
                btn.setStyleSheet(f"background-color: {col}; border-radius: 7px; border: 2px solid #ffffff;")
            else:
                btn.setProperty("selected", "false")
                btn.setStyleSheet(
                    f"background-color: {col}; border-radius: 7px; border: 1px solid {BORDER_SURFACE_2};"
                )
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if not matched and self._buttons:
            self._current_color = hex_color or ACCENT_COLORS[0]

    def _on_color_clicked(self, hex_color: str) -> None:
        self.set_color(hex_color)
        self.color_selected.emit(self._current_color)
