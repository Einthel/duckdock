"""
Главное окно конфигуратора макро-панели и тачбара DuckDeck (DeckEditorWindow).
Тонкая обёртка вокруг встраиваемого виджета DeckEditorWidget для сохранения
100% обратной совместимости с автономным запуском и тестами.
"""
from __future__ import annotations

import sys
from typing import Any, Optional

from PySide6.QtGui import QCloseEvent, QGuiApplication
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QWidget

from core.i18n import t
from modules.deck.editor.styles import (
    WINDOW_DEFAULT_SIZE,
    WINDOW_MIN_SIZE,
    apply_editor_theme,
)
from modules.deck.editor.widget import DeckEditorWidget


class DeckEditorWindow(QMainWindow):
    """
    Автономное окно визуального редактора DuckDeck.
    Делегирует логику и состояние в self.editor_widget (DeckEditorWidget).
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        config_path: Optional[str] = None,
        audio_manager: Optional[Any] = None,
        audio_devices: Optional[list[tuple[str, str]]] = None,
        custom_library_path: Optional[str] = None,
    ) -> None:
        super().__init__(parent)
        self.resize(WINDOW_DEFAULT_SIZE[0], WINDOW_DEFAULT_SIZE[1])
        self.setMinimumSize(WINDOW_MIN_SIZE[0], WINDOW_MIN_SIZE[1])

        self.editor_widget = DeckEditorWidget(
            parent=self,
            config_path=config_path,
            audio_manager=audio_manager,
            audio_devices=audio_devices,
            custom_library_path=custom_library_path,
        )
        self.setCentralWidget(self.editor_widget)

        self._center_on_primary_screen()
        apply_editor_theme(self)

        self.editor_widget.title_changed.connect(self.setWindowTitle)
        self._update_window_title()

    def _center_on_primary_screen(self) -> None:
        """Центрирует окно на доступной рабочей области основного монитора."""
        screen = QGuiApplication.primaryScreen()
        if screen:
            screen_geo = screen.availableGeometry()
            geo = self.frameGeometry()
            geo.moveCenter(screen_geo.center())
            self.move(geo.topLeft())

    def closeEvent(self, event: QCloseEvent) -> None:
        """Перехват закрытия окна: проверка dirty-state и диалог сохранения."""
        if (
            getattr(self.editor_widget, "_is_dirty", False)
            and not getattr(self.editor_widget, "_skip_close_dialog", False)
        ):
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle(t("deck.editor.dialogs.unsaved_title"))
            msg_box.setText(t("deck.editor.dialogs.unsaved_message"))
            btn_save = msg_box.addButton(t("deck.editor.dialogs.save"), QMessageBox.AcceptRole)
            btn_discard = msg_box.addButton(t("deck.editor.dialogs.discard"), QMessageBox.DestructiveRole)
            btn_cancel = msg_box.addButton(t("deck.editor.dialogs.cancel"), QMessageBox.RejectRole)
            msg_box.setDefaultButton(btn_save)
            msg_box.exec()
            clicked = msg_box.clickedButton()
            if clicked == btn_save:
                if not self.save_configuration():
                    event.ignore()
                    return
            elif clicked == btn_discard:
                pass
            else:
                event.ignore()
                return

        self.editor_widget.cleanup()
        super().closeEvent(event)

    # ==========================================================================
    # Проксирование изменяемых свойств и методов к DeckEditorWidget
    # ==========================================================================

    @property
    def _is_dirty(self) -> bool:
        return self.editor_widget._is_dirty

    @_is_dirty.setter
    def _is_dirty(self, value: bool) -> None:
        self.editor_widget._is_dirty = value
        self.editor_widget._update_window_title()

    @property
    def _skip_close_dialog(self) -> bool:
        return self.editor_widget._skip_close_dialog

    @_skip_close_dialog.setter
    def _skip_close_dialog(self, value: bool) -> None:
        self.editor_widget._skip_close_dialog = value

    @property
    def autosave_enabled(self) -> bool:
        return self.editor_widget.autosave_enabled

    @autosave_enabled.setter
    def autosave_enabled(self, value: bool) -> None:
        self.editor_widget.autosave_enabled = value

    @property
    def active_page_id(self) -> str | int:
        return self.editor_widget.active_page_id

    @active_page_id.setter
    def active_page_id(self, value: str | int) -> None:
        self.editor_widget.active_page_id = value

    @property
    def config_path(self) -> str:
        return self.editor_widget.config_path

    @config_path.setter
    def config_path(self, value: str) -> None:
        self.editor_widget.config_path = value

    @property
    def _current_page_index(self) -> int:
        return self.editor_widget._current_page_index

    @_current_page_index.setter
    def _current_page_index(self, value: int) -> None:
        self.editor_widget._current_page_index = value

    @property
    def _button_slots(self) -> dict:
        return self.editor_widget._button_slots

    @_button_slots.setter
    def _button_slots(self, value: dict) -> None:
        self.editor_widget._button_slots = value

    @property
    def _touchbar_media(self):
        return self.editor_widget._touchbar_media

    @_touchbar_media.setter
    def _touchbar_media(self, value) -> None:
        self.editor_widget._touchbar_media = value

    @property
    def _touchbar_clock(self):
        return self.editor_widget._touchbar_clock

    @_touchbar_clock.setter
    def _touchbar_clock(self, value) -> None:
        self.editor_widget._touchbar_clock = value

    @property
    def _touchbar_telemetry(self):
        return self.editor_widget._touchbar_telemetry

    @_touchbar_telemetry.setter
    def _touchbar_telemetry(self, value) -> None:
        self.editor_widget._touchbar_telemetry = value

    @property
    def header_bar_widget(self) -> QWidget:
        return self.editor_widget.header_bar_widget

    @header_bar_widget.setter
    def header_bar_widget(self, widget: QWidget) -> None:
        self.editor_widget.set_header_bar(widget)

    @property
    def inspector_widget(self) -> QWidget:
        return self.editor_widget.inspector_widget

    @inspector_widget.setter
    def inspector_widget(self, widget: QWidget) -> None:
        self.editor_widget.set_inspector_widget(widget)

    def save_configuration(self) -> bool:
        return self.editor_widget.save_configuration()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.editor_widget, name)


if __name__ == "__main__":
    try:
        from core.dpi import init_dpi_awareness
        init_dpi_awareness()
    except Exception:
        pass

    app = QApplication.instance() or QApplication(sys.argv)
    window = DeckEditorWindow()
    window.show()
    sys.exit(app.exec())
