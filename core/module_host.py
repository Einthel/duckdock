"""
Контейнер жизненного цикла модулей DuckDock (ModuleContext, ModulePlugin, ModuleHost).
Изолирован в слое core/: не импортирует ui/ и modules/.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from core.config_schema import AppConfig
from core.event_bus import bus as default_bus
from core.module_registry import MODULES_BY_ID
from core.settings_base import BaseSettingsTab

logger = logging.getLogger("duckdock.core.module_host")


def _safe_cleanup_target(target: Any, label: str) -> None:
    """Безопасно вызывает cleanup() или stop() у объекта, подавляя исключения."""
    if target is None:
        return
    try:
        if hasattr(target, "cleanup") and callable(target.cleanup):
            target.cleanup()
        elif hasattr(target, "stop") and callable(target.stop):
            target.stop()
        elif hasattr(target, "poll_timer") and getattr(target.poll_timer, "isActive", lambda: False)():
            target.poll_timer.stop()
    except Exception as exc:
        logger.warning("Failed to cleanup %s: %s", label, exc)


class ModuleContext:
    """
    Контекст исполнения модулей уровня оболочки.
    Предоставляет доступ к конфигурации, шине событий и реестру сервисов/провайдеров.
    """

    def __init__(self, config: AppConfig, bus: Any = None) -> None:
        self.config: AppConfig = config
        self.bus: Any = bus if bus is not None else default_bus
        self._services: Dict[str, Any] = {}

    def register_service(self, name: str, service: Any, *, replace: bool = False) -> None:
        """Зарегистрировать сервис или провайдер в контексте."""
        if not name:
            raise ValueError("Service name must be non-empty.")
        if name in self._services and not replace:
            raise ValueError(f"Service '{name}' is already registered in ModuleContext.")
        self._services[name] = service

    def get_service(self, name: str, default: Any = None) -> Any:
        """Получить зарегистрированный сервис или вернуть default."""
        return self._services.get(name, default)

    def has_service(self, name: str) -> bool:
        """Проверить наличие сервиса в контексте."""
        return name in self._services

    def service_names(self) -> tuple[str, ...]:
        """Вернуть имена всех зарегистрированных сервисов."""
        return tuple(self._services.keys())

    def cleanup_services(self, *, cleaned_ids: Optional[set[int]] = None) -> None:
        """Освободить все зарегистрированные сервисы (идемпотентно)."""
        seen = cleaned_ids if cleaned_ids is not None else set()
        for name in reversed(list(self._services.keys())):
            svc = self._services[name]
            svc_id = id(svc)
            if svc_id in seen:
                continue
            seen.add(svc_id)
            _safe_cleanup_target(svc, f"context service '{name}'")


@dataclass(frozen=True)
class ModulePlugin:
    """Декларативная спецификация подключаемого модуля DuckDock."""

    module_id: str
    view_factory: Optional[Callable[[ModuleContext], QWidget]] = None
    settings_tab_factory: Optional[Callable[[ModuleContext], BaseSettingsTab]] = None
    service_factory: Optional[Callable[[ModuleContext], Any]] = None
    service_name: Optional[str] = None
    supports_hot_reload: bool = True
    lazy_mount: bool = False
    settings_tab_id: Optional[str] = None


ModuleFactorySpec = ModulePlugin


class ModuleHost:
    """
    Единый контейнер жизненного цикла модулей:
    регистрация плагинов, инстанцирование сервисов, монтирование view с Qt.NoFocus,
    регистрация вкладок настроек и централизованный cleanup_all().
    """

    def __init__(
        self,
        context: Optional[ModuleContext] = None,
        *,
        config: Optional[AppConfig] = None,
        bus: Any = None,
    ) -> None:
        if context is None:
            if config is None:
                raise ValueError("Either 'context' or 'config' must be provided to ModuleHost.")
            context = ModuleContext(config=config, bus=bus)
        self.context: ModuleContext = context
        self._plugins: Dict[str, ModulePlugin] = {}
        self._views: Dict[str, QWidget] = {}
        self._mount_order: List[str] = []
        self._services: Dict[str, Any] = {}

    def register_plugin(self, plugin: ModulePlugin, *, replace: bool = False) -> None:
        """Зарегистрировать плагин модуля по module_id (с защитой от дублей)."""
        if not plugin.module_id:
            raise ValueError("ModulePlugin.module_id must be non-empty.")
        if plugin.module_id in self._plugins and not replace:
            raise ValueError(f"Module plugin '{plugin.module_id}' is already registered.")
        self._plugins[plugin.module_id] = plugin

    def has_plugin(self, module_id: str) -> bool:
        """Проверить, зарегистрирован ли плагин module_id."""
        return module_id in self._plugins

    def get_plugin(self, module_id: str) -> Optional[ModulePlugin]:
        """Вернуть спецификацию плагина по module_id."""
        return self._plugins.get(module_id)

    def registered_module_ids(self) -> tuple[str, ...]:
        """Вернуть кортеж зарегистрированных module_id в порядке регистрации."""
        return tuple(self._plugins.keys())

    def ensure_service(self, module_id: str) -> Any:
        """Создать (если ещё не создан) и вернуть сервис модуля."""
        if module_id in self._services:
            return self._services[module_id]
        plugin = self._plugins.get(module_id)
        if plugin is None:
            raise KeyError(f"Module plugin '{module_id}' is not registered.")
        if plugin.service_factory is None:
            return None
        service = plugin.service_factory(self.context)
        self._services[module_id] = service
        if plugin.service_name:
            self.context.register_service(plugin.service_name, service, replace=True)
        return service

    def get_service(self, module_id: str) -> Any:
        """Вернуть созданный сервис модуля (или None)."""
        return self._services.get(module_id)

    def ensure_all_services(self) -> None:
        """Инициализировать сервисы для всех зарегистрированных плагинов с service_factory."""
        for module_id, plugin in self._plugins.items():
            if plugin.service_factory is not None:
                self.ensure_service(module_id)

    def mount_view(self, module_id: str, *, respect_lazy: bool = False) -> Optional[QWidget]:
        """
        Смонтировать view модуля.
        Гарантирует инвариант Stealth Focus (Qt.NoFocus) на корневом виджете.
        Если respect_lazy=True и plugin.lazy_mount=True, откладывает монтирование (возвращает None).
        """
        if module_id in self._views:
            return self._views[module_id]
        plugin = self._plugins.get(module_id)
        if plugin is None:
            raise KeyError(f"Module plugin '{module_id}' is not registered.")
        if respect_lazy and plugin.lazy_mount:
            return None
        if plugin.view_factory is None:
            return None

        if plugin.service_factory is not None and module_id not in self._services:
            self.ensure_service(module_id)

        view = plugin.view_factory(self.context)
        if view is None:
            return None
        if view.focusPolicy() != Qt.NoFocus:
            view.setFocusPolicy(Qt.NoFocus)

        self._views[module_id] = view
        if module_id not in self._mount_order:
            self._mount_order.append(module_id)
        return view

    def mount_eager_views(self, module_ids: Iterable[str]) -> Dict[str, QWidget]:
        """Смонтировать все eager-модули (lazy_mount=False) из переданного списка."""
        mounted: Dict[str, QWidget] = {}
        for module_id in module_ids:
            if not self.has_plugin(module_id):
                continue
            view = self.mount_view(module_id, respect_lazy=True)
            if view is not None:
                mounted[module_id] = view
        return mounted

    def get_view(self, module_id: str) -> Optional[QWidget]:
        """Вернуть смонтированный view модуля или None."""
        return self._views.get(module_id)

    def is_mounted(self, module_id: str) -> bool:
        """Проверить, смонтирован ли view модуля."""
        return module_id in self._views

    def resolve_settings_tab_id(self, module_id: str) -> Optional[str]:
        """Разрешить целевой settings_tab_id из плагина или ModuleDescriptor."""
        plugin = self._plugins.get(module_id)
        if plugin is not None and plugin.settings_tab_id:
            return plugin.settings_tab_id
        desc = MODULES_BY_ID.get(module_id)
        if desc is not None and desc.settings_tab_id:
            return desc.settings_tab_id
        return module_id

    def register_settings_tabs(
        self,
        register_fn: Callable[[int | str, Callable[[], BaseSettingsTab]], None],
    ) -> list[str]:
        """Зарегистрировать фабрики вкладок настроек для всех плагинов с settings_tab_factory."""
        registered: list[str] = []
        seen_tabs: set[str] = set()
        for module_id, plugin in self._plugins.items():
            if plugin.settings_tab_factory is None:
                continue
            tab_id = self.resolve_settings_tab_id(module_id)
            if not tab_id or tab_id in seen_tabs:
                continue
            seen_tabs.add(tab_id)
            factory = plugin.settings_tab_factory
            register_fn(tab_id, lambda f=factory, ctx=self.context: f(ctx))
            registered.append(tab_id)
        return registered

    def unmount(self, module_id: str) -> bool:
        """Размонтировать view модуля и вызвать его cleanup()."""
        view = self._views.pop(module_id, None)
        if module_id in self._mount_order:
            self._mount_order.remove(module_id)
        if view is None:
            return False
        _safe_cleanup_target(view, f"module view '{module_id}'")
        return True

    def cleanup_all(self) -> None:
        """Централизованное освобождение всех смонтированных view и сервисов."""
        for module_id in list(reversed(self._mount_order)):
            self.unmount(module_id)
        cleaned_ids: set[int] = set()
        for module_id in list(reversed(list(self._services.keys()))):
            svc = self._services.pop(module_id, None)
            if svc is None:
                continue
            svc_id = id(svc)
            if svc_id in cleaned_ids:
                continue
            cleaned_ids.add(svc_id)
            _safe_cleanup_target(svc, f"module service '{module_id}'")
        self.context.cleanup_services(cleaned_ids=cleaned_ids)


__all__ = [
    "ModuleContext",
    "ModulePlugin",
    "ModuleFactorySpec",
    "ModuleHost",
]
