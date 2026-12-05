"""
Контейнер жизненного цикла модулей DuckDock (ModuleContext, ModulePlugin, ModuleHost).
Изолирован в слое core/: не импортирует ui/ и modules/.
"""
from __future__ import annotations

import importlib
import logging
import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStackedWidget, QWidget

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
    reload_package: Optional[str] = None


ModuleFactorySpec = ModulePlugin


def _is_reloadable_module_name(mod_name: str, package_prefix: str) -> bool:
    """
    Проверяет, можно ли безопасно удалить модуль из sys.modules при hot-reload.
    Жёстко защищает core.*, ui.*, EventBus и modules.bootstrap.
    """
    if not package_prefix or not package_prefix.startswith("modules."):
        return False
    if mod_name == "core" or mod_name.startswith("core."):
        return False
    if mod_name == "ui" or mod_name.startswith("ui."):
        return False
    if mod_name == "modules.bootstrap":
        return False
    return mod_name == package_prefix or mod_name.startswith(f"{package_prefix}.")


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
        self._bootstrap_fn: Optional[Callable[["ModuleHost"], Any]] = None
        self._settings_tab_updater: Optional[
            Callable[[str | int, Callable[[], BaseSettingsTab]], Any]
        ] = None

    def set_bootstrap_fn(self, bootstrap_fn: Optional[Callable[["ModuleHost"], Any]]) -> None:
        """Задать функцию повторной регистрации плагинов для hot-reload."""
        self._bootstrap_fn = bootstrap_fn

    def set_settings_tab_updater(
        self,
        updater: Optional[Callable[[str | int, Callable[[], BaseSettingsTab]], Any]],
    ) -> None:
        """Задать коллбэк обновления/инвалидации вкладки настроек при hot-reload."""
        self._settings_tab_updater = updater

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

    def _resolve_reload_package(self, module_id: str, plugin: ModulePlugin) -> Optional[str]:
        """Определяет префикс пакета modules.<pkg> для очистки sys.modules."""
        if plugin.reload_package:
            return plugin.reload_package
        candidate_pkg = f"modules.{module_id}"
        if candidate_pkg in sys.modules:
            return candidate_pkg
        for factory in (plugin.view_factory, plugin.service_factory, plugin.settings_tab_factory):
            if factory is None:
                continue
            mod_name = getattr(factory, "__module__", "") or ""
            if mod_name.startswith("modules.") and mod_name != "modules.bootstrap":
                parts = mod_name.split(".")
                if len(parts) >= 2:
                    return ".".join(parts[:2])
        return None

    def reload_module(
        self,
        module_id: str,
        *,
        stack_widget: Optional[QStackedWidget] = None,
        bootstrap_fn: Optional[Callable[["ModuleHost"], Any]] = None,
        settings_tab_updater: Optional[
            Callable[[str | int, Callable[[], BaseSettingsTab]], Any]
        ] = None,
    ) -> tuple[bool, str]:
        """
        Управляемая горячая перезагрузка pure-Python модуля:
        1. Проверка plugin.supports_hot_reload.
        2. Синхронный cleanup() старого view (и собственного сервиса при наличии), удаление из stack_widget.
        3. Очистка кэша sys.modules только для modules.<pkg>.* (с защитой core.*, ui.*, EventBus).
        4. Повторная регистрация фабрик (bootstrap_fn), обновление вкладки настроек, монтирование с Qt.NoFocus,
           вызов retranslate_ui() и apply_theme() (если поддерживаются).
        Возвращает (success, message).
        """
        plugin = self._plugins.get(module_id)
        if plugin is None:
            return False, f"Module '{module_id}' is not registered"
        if not plugin.supports_hot_reload:
            return False, f"Module '{module_id}' has supports_hot_reload=False"

        old_view = self._views.get(module_id)
        old_index = -1
        was_current = False
        if stack_widget is not None and old_view is not None:
            old_index = stack_widget.indexOf(old_view)
            was_current = stack_widget.currentWidget() is old_view

        bus_obj = self.context.bus
        sub_before: dict[str, int] | None = None
        if hasattr(bus_obj, "snapshot_subscriptions") and callable(bus_obj.snapshot_subscriptions):
            try:
                sub_before = bus_obj.snapshot_subscriptions()
            except Exception:
                sub_before = None

        # 1. Размонтирование и синхронный cleanup() view
        self.unmount(module_id)
        if old_view is not None:
            if stack_widget is not None and old_index >= 0:
                stack_widget.removeWidget(old_view)
            old_view.deleteLater()

        # 2. Освобождение собственного сервиса модуля (если он создавался этим module_id)
        if module_id in self._services:
            old_svc = self._services.pop(module_id, None)
            _safe_cleanup_target(old_svc, f"module service '{module_id}'")
            if (
                plugin.service_name
                and self.context.get_service(plugin.service_name) is old_svc
            ):
                self.context._services.pop(plugin.service_name, None)

        # 3. Очистка sys.modules только для пакета модуля (строго modules.<pkg>.*)
        reload_pkg = self._resolve_reload_package(module_id, plugin)
        purged_count = 0
        if reload_pkg:
            to_purge = [
                name
                for name in list(sys.modules.keys())
                if _is_reloadable_module_name(name, reload_pkg)
            ]
            for name in to_purge:
                sys.modules.pop(name, None)
                purged_count += 1
            importlib.invalidate_caches()

        # 4. Повторный импорт / обновление фабрик плагина
        active_bootstrap = bootstrap_fn if bootstrap_fn is not None else self._bootstrap_fn
        if active_bootstrap is not None:
            fn_mod_name = getattr(active_bootstrap, "__module__", "")
            fn_name = getattr(active_bootstrap, "__name__", "")
            if fn_mod_name == "modules.bootstrap" and fn_mod_name in sys.modules:
                reloaded_bs = importlib.reload(sys.modules[fn_mod_name])
                active_bootstrap = getattr(reloaded_bs, fn_name, active_bootstrap)
            try:
                active_bootstrap(self)
            except Exception as exc:
                logger.exception("Hot-reload bootstrap failed for '%s': %s", module_id, exc)
                return False, f"Bootstrap failed: {exc}"
        elif reload_pkg:
            try:
                importlib.import_module(reload_pkg)
            except Exception as exc:
                logger.exception("Hot-reload import failed for '%s': %s", reload_pkg, exc)
                return False, f"Import failed: {exc}"

        new_plugin = self._plugins.get(module_id)
        if new_plugin is None:
            return False, f"Module '{module_id}' missing after reload"

        # 5. Инвалидация/обновление связанной вкладки настроек (если окно открыто / менеджер доступен)
        updater = (
            settings_tab_updater
            if settings_tab_updater is not None
            else self._settings_tab_updater
        )
        if updater is not None and new_plugin.settings_tab_factory is not None:
            tab_id = self.resolve_settings_tab_id(module_id)
            if tab_id:
                try:
                    factory = new_plugin.settings_tab_factory
                    updater(tab_id, lambda f=factory, ctx=self.context: f(ctx))
                except Exception as exc:
                    logger.warning("Failed to refresh settings tab '%s': %s", tab_id, exc)

        # 6. Повторное монтирование view (если модуль имеет view_factory)
        if new_plugin.view_factory is not None:
            try:
                new_view = self.mount_view(module_id, respect_lazy=False)
            except Exception as exc:
                logger.exception("Hot-reload mount_view failed for '%s': %s", module_id, exc)
                return False, f"Mount failed: {exc}"

            if new_view is not None:
                if new_view.focusPolicy() != Qt.NoFocus:
                    new_view.setFocusPolicy(Qt.NoFocus)
                if hasattr(new_view, "retranslate_ui") and callable(new_view.retranslate_ui):
                    try:
                        new_view.retranslate_ui()
                    except Exception as exc:
                        logger.warning("retranslate_ui failed on '%s': %s", module_id, exc)
                if hasattr(new_view, "apply_theme") and callable(new_view.apply_theme):
                    try:
                        new_view.apply_theme(self.context.config.ui_theme)
                    except Exception as exc:
                        logger.warning("apply_theme failed on '%s': %s", module_id, exc)
                if stack_widget is not None:
                    if 0 <= old_index <= stack_widget.count():
                        stack_widget.insertWidget(old_index, new_view)
                    else:
                        stack_widget.addWidget(new_view)
                    if was_current:
                        stack_widget.setCurrentWidget(new_view)

        if (
            sub_before is not None
            and hasattr(bus_obj, "diff_subscriptions")
            and callable(bus_obj.diff_subscriptions)
        ):
            try:
                leaks = bus_obj.diff_subscriptions(sub_before)
                if leaks:
                    logger.warning(
                        "Potential EventBus subscription growth after reload '%s': %s",
                        module_id,
                        leaks,
                    )
            except Exception:
                pass

        logger.info(
            "Hot-reloaded module '%s' (purged %d sys.modules entries).",
            module_id,
            purged_count,
        )
        return True, f"Reloaded '{module_id}' ({purged_count} modules purged)"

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
