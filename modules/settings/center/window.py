"""
Главное окно Единого центра настроек DuckDock (SettingsCenterWindow).
Открывается как независимое top-level окно на основном 27" мониторе.
"""
from __future__ import annotations

import logging
import warnings
from typing import List, Optional, Tuple

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.i18n import t
from core.module_registry import SETTINGS_MODULES, get_settings_index
from core.settings_base import BaseSettingsTab, PlaceholderSettingsTab
from modules.settings.center.styles import (
    NAV_WIDTH,
    WINDOW_DEFAULT_SIZE,
    apply_settings_center_theme,
)

logger = logging.getLogger("duckdock.settings.center.window")

TAB_DEFINITIONS: Tuple[Tuple[str, str, str], ...] = tuple(
    (desc.module_id, desc.icon, desc.settings_title_key) for desc in SETTINGS_MODULES
)


class SettingsCenterWindow(QMainWindow):
    """
    Окно Единого центра настроек DuckDock с левой навигацией на 6 вкладок,
    областью контента QStackedWidget и нижней панелью статуса/действий.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("settings_center_window")
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedSize(WINDOW_DEFAULT_SIZE[0], WINDOW_DEFAULT_SIZE[1])

        self._tabs: List[BaseSettingsTab] = []
        self._nav_buttons: List[QPushButton] = []
        self._active_tab_index: int = 0
        self._skip_close_dialog: bool = False
        self._is_cleaned_up: bool = False

        self._init_ui()
        apply_settings_center_theme(self)

        self._is_i18n_connected: bool = True
        bus.language_changed.connect(self._on_language_changed)
        self.retranslate_ui()
        self.set_active_tab(0)

    def _init_ui(self) -> None:
        root_widget = QWidget(self)
        root_widget.setObjectName("settings_center_root")
        self.setCentralWidget(root_widget)

        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Основная область: левая навигация + правый QStackedWidget
        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # 1. Левая навигационная панель (80px, иконки в стиле 7" сайдбара)
        nav_frame = QFrame(root_widget)
        nav_frame.setObjectName("settings_center_nav")
        nav_frame.setFixedWidth(NAV_WIDTH)
        nav_layout = QVBoxLayout(nav_frame)
        nav_layout.setContentsMargins(8, 12, 8, 12)
        nav_layout.setSpacing(6)

        self.stack = QStackedWidget(root_widget)
        self.stack.setObjectName("settings_center_stack")

        for idx, (_tab_id, icon, title_key) in enumerate(TAB_DEFINITIONS):
            btn = QPushButton(icon, nav_frame)
            btn.setProperty("class", "center-nav-btn")
            btn.setFixedSize(QSize(64, 60))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, i=idx: self.set_active_tab(i))
            nav_layout.addWidget(btn)
            self._nav_buttons.append(btn)

            placeholder = PlaceholderSettingsTab(title_key=title_key, parent=self.stack)
            placeholder.dirty_changed.connect(self._on_tab_dirty_changed)
            self._tabs.append(placeholder)
            self.stack.addWidget(placeholder)

        nav_layout.addStretch(1)
        body_layout.addWidget(nav_frame)
        body_layout.addWidget(self.stack, 1)
        root_layout.addLayout(body_layout, 1)

        # 2. Нижняя панель статуса и действий
        footer = QFrame(root_widget)
        footer.setObjectName("settings_center_footer")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(16, 6, 16, 6)
        footer_layout.setSpacing(10)

        self.lbl_dirty_status = QLabel(footer)
        self.lbl_dirty_status.setObjectName("settings_center_dirty_label")
        footer_layout.addWidget(self.lbl_dirty_status)
        footer_layout.addStretch(1)

        self.btn_apply = QPushButton(footer)
        self.btn_apply.setProperty("class", "center-action-btn")
        self.btn_apply.setProperty("primary", "true")
        self.btn_apply.setCursor(Qt.PointingHandCursor)
        self.btn_apply.clicked.connect(self.apply_all)
        footer_layout.addWidget(self.btn_apply)

        self.btn_close = QPushButton(footer)
        self.btn_close.setProperty("class", "center-action-btn")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.close)
        footer_layout.addWidget(self.btn_close)

        root_layout.addWidget(footer)

    def register_tab(self, index_or_id: int | str, tab: BaseSettingsTab) -> None:
        """Заменить вкладку по индексу или строковому module_id на реальную реализацию."""
        index = get_settings_index(index_or_id)
        if not (0 <= index < len(self._tabs)):
            raise IndexError(f"Tab index out of range: {index_or_id}")

        old_tab = self._tabs[index]
        if old_tab is tab:
            return

        try:
            old_tab.dirty_changed.disconnect(self._on_tab_dirty_changed)
        except Exception:
            pass
        old_tab.cleanup()

        self.stack.removeWidget(old_tab)
        old_tab.deleteLater()

        tab.setParent(self.stack)
        tab.dirty_changed.connect(self._on_tab_dirty_changed)
        self._tabs[index] = tab
        self.stack.insertWidget(index, tab)

        if self._active_tab_index == index:
            self.stack.setCurrentIndex(index)

        tab.retranslate_ui()
        self._refresh_dirty_indicator()

    def get_tab(self, index_or_id: int | str) -> Optional[BaseSettingsTab]:
        """Получить виджет вкладки по индексу или module_id."""
        index = get_settings_index(index_or_id)
        if 0 <= index < len(self._tabs):
            return self._tabs[index]
        return None

    def set_active_tab(self, index_or_id: int | str) -> None:
        """Переключить активную вкладку по индексу или строковому module_id."""
        if not self._tabs:
            return
        index = get_settings_index(index_or_id)
        clamped = max(0, min(index, len(self._tabs) - 1))
        self._active_tab_index = clamped
        self.stack.setCurrentIndex(clamped)

        for idx, btn in enumerate(self._nav_buttons):
            is_active = idx == clamped
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def active_tab_index(self) -> int:
        """Возвращает индекс текущей активной вкладки."""
        return self._active_tab_index

    def has_unsaved_changes(self) -> bool:
        """Возвращает True, если хотя бы одна вкладка имеет несохранённые изменения."""
        return any(tab.is_dirty() for tab in self._tabs)

    def apply_all(self) -> bool:
        """Применить изменения на всех изменённых вкладках."""
        all_ok = True
        for tab in self._tabs:
            if tab.is_dirty():
                try:
                    if not tab.apply_changes():
                        all_ok = False
                except Exception as exc:
                    logger.warning("Failed to apply changes in tab %s: %s", tab, exc)
                    all_ok = False
        self._refresh_dirty_indicator()
        return all_ok

    def _on_tab_dirty_changed(self, _dirty: bool) -> None:
        self._refresh_dirty_indicator()

    def _refresh_dirty_indicator(self) -> None:
        dirty = self.has_unsaved_changes()
        self.lbl_dirty_status.setProperty("dirty", "true" if dirty else "false")
        self.lbl_dirty_status.setText(
            t("settings.center.status.unsaved")
            if dirty
            else t("settings.center.status.saved")
        )
        self.lbl_dirty_status.style().unpolish(self.lbl_dirty_status)
        self.lbl_dirty_status.style().polish(self.lbl_dirty_status)
        self.btn_apply.setEnabled(dirty)

    def _on_language_changed(self, _lang_code: str) -> None:
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Обновить все текстовые метки окна и вкладок."""
        self.setWindowTitle(t("settings.center.title"))

        for btn, (_tab_id, _icon, title_key) in zip(self._nav_buttons, TAB_DEFINITIONS):
            btn.setToolTip(t(title_key))

        self.btn_apply.setText(t("settings.center.actions.apply"))
        self.btn_close.setText(t("common.actions.close"))
        self._refresh_dirty_indicator()

        for tab in self._tabs:
            tab.retranslate_ui()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Проверка несохранённых изменений перед закрытием окна."""
        if not self._skip_close_dialog and self.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                t("settings.center.dialogs.unsaved_title"),
                t("settings.center.actions.unsaved_warning"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                event.ignore()
                return

        self.cleanup()
        event.accept()

    def cleanup(self) -> None:
        """Отписка от EventBus и очистка ресурсов всех вкладок."""
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            if getattr(self, "_is_i18n_connected", False):
                self._is_i18n_connected = False
                try:
                    bus.language_changed.disconnect(self._on_language_changed)
                except Exception:
                    pass

        for tab in self._tabs:
            try:
                tab.dirty_changed.disconnect(self._on_tab_dirty_changed)
            except Exception:
                pass
            try:
                tab.cleanup()
            except Exception:
                pass


__all__ = ["SettingsCenterWindow", "TAB_DEFINITIONS"]
