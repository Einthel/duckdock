"""
Вкладка 3 Единого центра настроек: встроенный редактор кнопок DuckDeck (DeckSettingsTab).
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from PySide6.QtWidgets import QVBoxLayout, QWidget

from modules.deck.editor.widget import DeckEditorWidget
from core.settings_base import BaseSettingsTab


class DeckSettingsTab(BaseSettingsTab):
    """
    Обёртка BaseSettingsTab вокруг DeckEditorWidget для встраивания в SettingsCenterWindow.
    """

    def __init__(
        self,
        config_path: Optional[str] = None,
        parent: Optional[QWidget] = None,
        audio_manager: Optional[Any] = None,
        audio_devices: Optional[list[tuple[str, str]]] = None,
        audio_devices_provider: Optional[Callable[[], list[tuple[str, str]]]] = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._is_cleaned_up = False
        self.editor_widget = DeckEditorWidget(
            parent=self,
            config_path=config_path,
            audio_manager=audio_manager,
            audio_devices=audio_devices,
            audio_devices_provider=audio_devices_provider,
        )
        self.editor_widget.dirty_changed.connect(self.dirty_changed.emit)
        layout.addWidget(self.editor_widget)

    def is_dirty(self) -> bool:
        return self.editor_widget.is_dirty()

    def apply_changes(self) -> bool:
        return self.editor_widget.save_configuration()

    def discard_changes(self) -> None:
        self.editor_widget.load_configuration()

    def retranslate_ui(self) -> None:
        self.editor_widget.retranslate_ui()

    def cleanup(self) -> None:
        if getattr(self, "_is_cleaned_up", False):
            return
        self._is_cleaned_up = True

        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            try:
                self.editor_widget.dirty_changed.disconnect(self.dirty_changed.emit)
            except Exception:
                pass
        self.editor_widget.cleanup()


__all__ = ["DeckSettingsTab"]
