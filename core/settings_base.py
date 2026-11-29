"""
Базовые контракты вкладок Единого центра настроек DuckDock (SettingsCenter).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QAbstractSpinBox,
    QComboBox,
    QFrame,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.i18n import t


class NoWheelEventFilter(QObject):
    """
    Фильтр событий, отключающий изменение значений колёсиком мыши
    и пробрасывающий прокрутку родительскому QScrollArea.
    """

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Wheel:
            event.ignore()
            if isinstance(watched, QWidget):
                parent = watched.parentWidget()
                while parent is not None:
                    if isinstance(parent, QAbstractScrollArea):
                        QCoreApplication.sendEvent(parent.viewport(), event)
                        break
                    parent = parent.parentWidget()
            return True
        return super().eventFilter(watched, event)


def disable_wheel_on_inputs(root: QWidget) -> NoWheelEventFilter:
    """Отключить изменение значений колёсиком мыши на всех полях ввода внутри root."""
    flt = NoWheelEventFilter(root)
    for widget_cls in (QAbstractSpinBox, QComboBox, QSlider):
        for widget in root.findChildren(widget_cls):
            widget.installEventFilter(flt)
    return flt


class BaseSettingsTab(QWidget):
    """
    Базовый класс вкладки SettingsCenterWindow.
    Определяет единый контракт жизненного цикла:
      - retranslate_ui()
      - is_dirty() / dirty_changed
      - apply_changes()
      - discard_changes()
      - cleanup()
    """

    dirty_changed = Signal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

    def retranslate_ui(self) -> None:
        """Обновить текстовые метки вкладки при смене языка."""

    def is_dirty(self) -> bool:
        """Возвращает True, если на вкладке есть несохранённые изменения."""
        return False

    def apply_changes(self) -> bool:
        """Применить и сохранить изменения вкладки. Возвращает True при успехе."""
        return True

    def discard_changes(self) -> None:
        """Сбросить несохранённые изменения к последнему сохранённому состоянию."""

    def cleanup(self) -> None:
        """Освободить ресурсы и отписаться от сигналов при закрытии окна."""


class PlaceholderSettingsTab(BaseSettingsTab):
    """
    Временная вкладка-заглушка для поэтапного подключения разделов SettingsCenter.
    """

    def __init__(
        self,
        title_key: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._title_key = title_key
        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(12)

        card = QFrame(self)
        card.setObjectName("settings_placeholder_card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(8)
        card_layout.setAlignment(Qt.AlignCenter)

        self.lbl_title = QLabel(card)
        self.lbl_title.setObjectName("settings_placeholder_title")
        self.lbl_title.setAlignment(Qt.AlignCenter)

        self.lbl_hint = QLabel(card)
        self.lbl_hint.setObjectName("settings_placeholder_hint")
        self.lbl_hint.setAlignment(Qt.AlignCenter)
        self.lbl_hint.setWordWrap(True)

        card_layout.addWidget(self.lbl_title)
        card_layout.addWidget(self.lbl_hint)

        root.addWidget(card, 1)

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t(self._title_key))
        self.lbl_hint.setText(t("settings.center.placeholder.wip_hint"))


__all__ = [
    "BaseSettingsTab",
    "PlaceholderSettingsTab",
    "NoWheelEventFilter",
    "disable_wheel_on_inputs",
]
