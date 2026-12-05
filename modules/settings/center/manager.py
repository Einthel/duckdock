"""
Менеджер жизненного цикла окна Единого центра настроек (SettingsCenterManager).
Реализует потокобезопасный паттерн Singleton по аналогии с DeckEditorManager:
  - Открытие окна на основном мониторе (Primary 27" 2560x1440 dGPU).
  - Центрирование окна (1160x760 px) в доступной рабочей области primaryScreen.
  - Сохранение архитектурного инварианта Stealth Focus (WS_EX_NOACTIVATE на 7" iGPU).
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, Dict, Optional

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from core.event_bus import bus
from core.module_registry import (
    get_settings_index,
    get_settings_tab_factories,
    register_settings_tab_factory,
)
from core.settings_base import BaseSettingsTab
from modules.settings.center.styles import WINDOW_DEFAULT_SIZE

logger = logging.getLogger("duckdock.settings.center.manager")


def _is_widget_valid(widget: Optional[QWidget]) -> bool:
    """Проверяет валидность C++ объекта QWidget (исключает сбои после deleteLater/close)."""
    if widget is None:
        return False
    try:
        import shiboken6

        if not shiboken6.isValid(widget):
            return False
    except Exception:
        pass
    try:
        _ = widget.windowTitle()
        return True
    except (RuntimeError, AttributeError):
        return False


class SettingsCenterManager:
    """
    Потокобезопасный синглтон-менеджер окна Единого центра настроек DuckDock.
    """

    _instance: Optional[SettingsCenterManager] = None
    _center_window: Optional[QWidget] = None
    _tab_factories: Dict[int, Callable[[], BaseSettingsTab]] = {}
    _lock: threading.RLock = threading.RLock()

    @classmethod
    def register_tab_factory(
        cls,
        tab_index: int | str,
        factory: Callable[[], BaseSettingsTab],
    ) -> None:
        """Зарегистрировать фабрику вкладки по module_id или индексу без прямого импорта модулей."""
        with cls._lock:
            register_settings_tab_factory(tab_index, factory)

    @classmethod
    def refresh_tab(
        cls,
        tab_index: int | str,
        factory: Callable[[], BaseSettingsTab],
    ) -> bool:
        """
        Обновить фабрику вкладки и, если SettingsCenterWindow сейчас открыто,
        безопасно пересоздать вкладку в нём. Возвращает True, если окно было открыто.
        """
        with cls._lock:
            register_settings_tab_factory(tab_index, factory)
            window = cls.get_instance()
            if window is not None and hasattr(window, "register_tab"):
                try:
                    window.register_tab(tab_index, factory())
                    return True
                except Exception as exc:
                    logger.warning("Failed to refresh open settings tab '%s': %s", tab_index, exc)
            return False

    def __new__(cls, *args, **kwargs) -> SettingsCenterManager:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def open_settings(
        cls,
        tab_index: Optional[int | str] = None,
        module_id: Optional[str] = None,
        context: Optional[dict] = None,
    ) -> QWidget:
        """
        Открывает или выводит на передний план окно SettingsCenterWindow.

        Инварианты:
          - Создается без родителя (parent=None, независимое top-level окно ОС).
          - Центрируется строго на доступной области основного экрана (primaryScreen).
          - DuckDock на 7" экране сохраняет свойство WS_EX_NOACTIVATE и Qt.NoFocus.
        """
        with cls._lock:
            if cls._center_window is not None and (
                not _is_widget_valid(cls._center_window)
                or getattr(cls._center_window, "_is_cleaned_up", False)
            ):
                cls._center_window = None

            if cls._center_window is None:
                from modules.settings.center.duckmain_tab import DuckMainSettingsTab
                from modules.settings.center.general_tab import GeneralSettingsTab
                from modules.settings.center.window import SettingsCenterWindow

                window = SettingsCenterWindow(parent=None)
                window.register_tab("general", GeneralSettingsTab())
                window.register_tab("duckmain", DuckMainSettingsTab())
                for key, factory in get_settings_tab_factories().items():
                    try:
                        window.register_tab(key, factory())
                    except Exception as exc:
                        logger.warning("Failed to build registered tab %s: %s", key, exc)
                window.destroyed.connect(cls._on_window_destroyed)
                cls._center_window = window
                logger.info("SettingsCenterWindow instance created.")

            window = cls._center_window

            cls._center_on_primary_screen(window)

            if window.isMinimized():
                window.showNormal()

            window.show()
            window.raise_()
            window.activateWindow()

            target = module_id if module_id is not None else tab_index
            if target is not None and hasattr(window, "set_active_tab"):
                try:
                    resolved_idx = get_settings_index(target)
                    window.set_active_tab(resolved_idx)
                    if context and "page_id" in context and context["page_id"] is not None:
                        tab_widget = window.get_tab("deck") if hasattr(window, "get_tab") else None
                        if (
                            tab_widget is not None
                            and hasattr(tab_widget, "editor_widget")
                            and hasattr(tab_widget.editor_widget, "set_page")
                        ):
                            tab_widget.editor_widget.set_page(context["page_id"])
                except Exception as exc:
                    logger.warning("Failed to set tab %s in SettingsCenterWindow: %s", target, exc)

            return window

    @classmethod
    def _on_open_settings_requested(cls, module_id: str, context: dict) -> None:
        """Слот шины EventBus для открытия SettingsCenter по module_id."""
        cls.open_settings(module_id=module_id, context=context)

    @classmethod
    def _center_on_primary_screen(cls, window: QWidget) -> None:
        """Центрирует окно (1160x760) в пределах доступной геометрии primaryScreen."""
        screen = QGuiApplication.primaryScreen()
        target_w, target_h = WINDOW_DEFAULT_SIZE

        if screen is not None:
            avail_geo = screen.availableGeometry()
            window.resize(target_w, target_h)
            x = avail_geo.x() + (avail_geo.width() - target_w) // 2
            y = avail_geo.y() + (avail_geo.height() - target_h) // 2
            window.setGeometry(x, y, target_w, target_h)
        else:
            window.resize(target_w, target_h)

    @classmethod
    def get_instance(cls) -> Optional[QWidget]:
        """Возвращает активный экземпляр SettingsCenterWindow или None, если окно закрыто."""
        with cls._lock:
            if (
                cls._center_window is not None
                and _is_widget_valid(cls._center_window)
                and not getattr(cls._center_window, "_is_cleaned_up", False)
            ):
                return cls._center_window
            return None

    @classmethod
    def get_window(cls) -> Optional[QWidget]:
        """Алиас для get_instance()."""
        return cls.get_instance()

    @classmethod
    def get_manager(cls) -> SettingsCenterManager:
        """Возвращает экземпляр синглтона SettingsCenterManager."""
        return cls()

    @classmethod
    def close_settings(cls) -> None:
        """Закрывает окно центра настроек и освобождает ссылку."""
        with cls._lock:
            if cls._center_window is not None:
                if _is_widget_valid(cls._center_window):
                    try:
                        cls._center_window.close()
                    except Exception as exc:
                        logger.warning("Error while closing SettingsCenterWindow: %s", exc)
                cls._center_window = None
                logger.info("SettingsCenterWindow closed via manager.")

    @classmethod
    def reset_instance(cls) -> None:
        """Сбросить синглтон и закрыть окно (для изоляции тестов)."""
        with cls._lock:
            if cls._center_window is not None and _is_widget_valid(cls._center_window):
                try:
                    setattr(cls._center_window, "_skip_close_dialog", True)
                    cls._center_window.close()
                except Exception:
                    pass
            cls._center_window = None
            cls._instance = None

    @classmethod
    def _on_window_destroyed(cls, _obj: Optional[QObject] = None) -> None:
        """Слот обработки разрушения C++ объекта окна."""
        with cls._lock:
            cls._center_window = None
            logger.debug("SettingsCenterWindow destroyed signal received.")


bus.open_settings_requested.connect(SettingsCenterManager._on_open_settings_requested)

__all__ = ["SettingsCenterManager"]
