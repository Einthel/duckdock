"""
Всплывающая шторка быстрых действий ControlPopover для CarPlay Shell.
Размещается внутри MainWindow рядом с верхней зоной CarPlayDock (x=88, y=12),
поверх workspace и под DimmerOverlay, без перехвата фокуса (Qt.NoFocus).
"""
from __future__ import annotations

import warnings

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from core.event_bus import bus
from core.i18n import t
from core.theme import TOUCH_MIN_SIZE, build_popover_qss

__all__ = ["ControlPopover"]


class ControlPopover(QFrame):
    """Компактная шторка быстрых действий (Диммер / Input Lock / Настройки)."""

    def __init__(self, theme_name: str = "obsidian", parent=None):
        super().__init__(parent)
        self.setObjectName("control_popover")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setFixedWidth(248)

        self._theme_name: str = theme_name
        self._dimmer_active: bool = False
        self._input_locked: bool = False
        self._filter_installed: bool = False
        self._is_cleaned_up: bool = False

        self._init_ui()
        self.apply_theme(self._theme_name)
        self.retranslate_ui()
        self.move(88, 12)
        self.hide()

        bus.dimmer_opacity_changed.connect(self._on_dimmer_opacity_changed)
        bus.input_lock_toggled.connect(self._on_input_lock_toggled)
        bus.language_changed.connect(self._on_language_changed)
        bus.theme_changed.connect(self._on_theme_changed)
        self.destroyed.connect(self._on_destroyed)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.lbl_title = QLabel(self)
        self.lbl_title.setObjectName("popover_title")
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        self.lbl_title.setStyleSheet("font-size: 12px; font-weight: 700; padding-left: 4px; background: transparent;")
        layout.addWidget(self.lbl_title)

        self.btn_dimmer = self._make_action_button("popover_dimmer_btn", self._on_dimmer_clicked)
        self.btn_input_lock = self._make_action_button("popover_lock_btn", self._on_input_lock_clicked)
        self.btn_settings = self._make_action_button("popover_settings_btn", self._on_settings_clicked)

        layout.addWidget(self.btn_dimmer)
        layout.addWidget(self.btn_input_lock)
        layout.addWidget(self.btn_settings)
        self.adjustSize()

    def _make_action_button(self, obj_name: str, callback) -> QPushButton:
        btn = QPushButton(self)
        btn.setObjectName(obj_name)
        btn.setProperty("popoverAction", "true")
        btn.setProperty("active", "false")
        btn.setMinimumHeight(48)
        btn.setMinimumWidth(TOUCH_MIN_SIZE)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.clicked.connect(callback)
        return btn

    def _on_destroyed(self, *args) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        """Безопасная отписка от EventBus и снятие фильтра событий."""
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True
        self._remove_outside_filter()

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.dimmer_opacity_changed, self._on_dimmer_opacity_changed),
                (bus.input_lock_toggled, self._on_input_lock_toggled),
                (bus.language_changed, self._on_language_changed),
                (bus.theme_changed, self._on_theme_changed),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

    def _on_language_changed(self, _lang_code: str) -> None:
        self.retranslate_ui()

    def _on_theme_changed(self, theme_name: str) -> None:
        self.apply_theme(theme_name)

    def apply_theme(self, theme_name: str) -> None:
        """Применить QSS выбранной темы ('obsidian' | 'carplay')."""
        self._theme_name = theme_name
        self.setStyleSheet(build_popover_qss(theme_name))
        self._sync_button_states()

    def retranslate_ui(self) -> None:
        """Обновить локализованные надписи шторки."""
        self.lbl_title.setText(t("carplay.popover.title"))
        dimmer_key = "carplay.popover.dimmer_active" if self._dimmer_active else "carplay.popover.dimmer"
        lock_key = "carplay.popover.input_lock_active" if self._input_locked else "carplay.popover.input_lock"
        self.btn_dimmer.setText(f"🌙  {t(dimmer_key)}")
        self.btn_input_lock.setText(f"🔒  {t(lock_key)}")
        self.btn_settings.setText(f"⚙  {t('carplay.popover.settings')}")
        self.adjustSize()

    def _sync_button_states(self) -> None:
        for btn, is_active in (
            (self.btn_dimmer, self._dimmer_active),
            (self.btn_input_lock, self._input_locked),
        ):
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_dimmer_opacity_changed(self, opacity: float) -> None:
        active = opacity > 0.05
        if self._dimmer_active != active:
            self._dimmer_active = active
            self._sync_button_states()
            self.retranslate_ui()

    def _on_input_lock_toggled(self, locked: bool) -> None:
        locked_bool = bool(locked)
        if self._input_locked != locked_bool:
            self._input_locked = locked_bool
            self._sync_button_states()
            self.retranslate_ui()

    def _on_dimmer_clicked(self) -> None:
        bus.dimmer_toggle_requested.emit()
        self.hide_popover()

    def _on_input_lock_clicked(self) -> None:
        bus.input_lock_toggled.emit(not self._input_locked)
        self.hide_popover()

    def _on_settings_clicked(self) -> None:
        bus.open_settings_requested.emit("general", {})
        self.hide_popover()

    def show_popover(self) -> None:
        """Показать шторку и установить автозакрытие по тапу вне её области."""
        self.move(88, 12)
        self.show()
        self.raise_()
        self._install_outside_filter()

    def hide_popover(self) -> None:
        """Скрыть шторку и снять глобальный фильтр событий."""
        self._remove_outside_filter()
        self.hide()

    def toggle_popover(self) -> None:
        """Переключить видимость шторки."""
        if not self.isHidden():
            self.hide_popover()
        else:
            self.show_popover()

    def _install_outside_filter(self) -> None:
        if self._filter_installed:
            return
        qapp = QApplication.instance()
        if qapp is not None:
            qapp.installEventFilter(self)
            self._filter_installed = True

    def _remove_outside_filter(self) -> None:
        if not self._filter_installed:
            return
        qapp = QApplication.instance()
        if qapp is not None:
            try:
                qapp.removeEventFilter(self)
            except Exception:
                pass
        self._filter_installed = False

    def eventFilter(self, obj, event) -> bool:
        if not self.isHidden() and event.type() in (QEvent.MouseButtonPress, QEvent.TouchBegin):
            if isinstance(obj, QWidget):
                if obj is self or self.isAncestorOf(obj) or obj.objectName() == "dock_status_btn":
                    return False
            self.hide_popover()
        return super().eventFilter(obj, event)
