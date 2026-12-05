"""
Изолированный dev-раннер для запуска и горячей перезагрузки одного модуля DuckDock:
python main.py --module <module_id>
"""
from __future__ import annotations

import importlib
import sys
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import AppConfig, load_config
from core.event_bus import bus
from core.i18n import I18nManager, t
from core.module_host import ModuleContext, ModuleHost, ModulePlugin
from core.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_LIGHT,
    BORDER_SURFACE_2,
    RADIUS_MD,
    STATUS_INFO,
    STATUS_WARNING,
    SURFACE_0_CANVAS,
    SURFACE_1_PANEL,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
)
from modules.bootstrap import bootstrap_builtin_modules
from ui.showcase_view import ShowcaseView

DEV_RUNNER_QSS = f"""
QMainWindow#dev_module_runner_window {{
    background-color: {SURFACE_0_CANVAS};
}}
QFrame#dev_runner_toolbar {{
    background-color: {SURFACE_1_PANEL};
    border-bottom: 1px solid {BORDER_SURFACE_2};
}}
QLabel#dev_runner_badge {{
    color: {STATUS_INFO};
    font-weight: bold;
    font-size: 12px;
    background: transparent;
}}
QLabel#dev_runner_status {{
    color: {TEXT_SECONDARY_MED};
    font-size: 12px;
    background: transparent;
}}
QLabel#dev_runner_status[error="true"] {{
    color: {STATUS_WARNING};
}}
QPushButton#dev_runner_reload_btn {{
    background-color: {ACCENT_BLUE};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {ACCENT_BLUE_LIGHT};
    border-radius: {RADIUS_MD}px;
    padding: 4px 12px;
    font-weight: bold;
    font-size: 12px;
}}
"""


def get_available_dev_module_ids(config: Optional[AppConfig] = None) -> tuple[str, ...]:
    """Возвращает список доступных module_id с view_factory для --module <id>."""
    cfg = config if config is not None else load_config()
    host = ModuleHost(ModuleContext(config=cfg, bus=bus))
    bootstrap_builtin_modules(host, init_services=False)
    ids = [
        mod_id
        for mod_id in host.registered_module_ids()
        if (plugin := host.get_plugin(mod_id)) is not None and plugin.view_factory is not None
    ]
    ids.append("showcase")
    return tuple(ids)


class DevModuleRunnerWindow(QMainWindow):
    """Облегчённое dev-окно для изолированной отладки одного модуля (944x600)."""

    def __init__(self, module_id: str, config: Optional[AppConfig] = None) -> None:
        super().__init__()
        self.module_id = module_id
        self.config = config if config is not None else load_config()
        I18nManager().set_language(self.config.language, emit_signal=False)
        self._cleaned_up = False
        self._last_reload: Optional[tuple[bool, str]] = None

        self.setObjectName("dev_module_runner_window")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet(DEV_RUNNER_QSS)

        width = getattr(self.config.layout, "workspace_width", 944)
        height = getattr(self.config.display, "height", 600)
        self.resize(width, height)

        self.module_host = ModuleHost(ModuleContext(config=self.config, bus=bus))
        self.module_host.set_bootstrap_fn(self._bootstrap_host)
        self._bootstrap_host(self.module_host)

        plugin = self.module_host.get_plugin(self.module_id)
        if plugin is None or plugin.view_factory is None:
            available = ", ".join(get_available_dev_module_ids(self.config))
            raise ValueError(
                f"Unknown or viewless module_id '{self.module_id}'. Available: {available}"
            )

        self._init_ui()
        self.mount_target_module()
        self.retranslate_ui()
        bus.language_changed.connect(self._on_language_changed)

    def _bootstrap_host(self, host: ModuleHost) -> ModuleHost:
        if "modules.bootstrap" in sys.modules:
            reloaded_bs = importlib.reload(sys.modules["modules.bootstrap"])
            bs_fn = getattr(reloaded_bs, "bootstrap_builtin_modules", bootstrap_builtin_modules)
        else:
            bs_fn = bootstrap_builtin_modules
        bs_fn(host, parent=self, init_services=False)
        host.register_plugin(
            ModulePlugin(
                module_id="showcase",
                view_factory=lambda ctx: ShowcaseView(ctx.config, self),
                supports_hot_reload=True,
                settings_tab_id="general",
            ),
            replace=True,
        )
        return host

    def _init_ui(self) -> None:
        central = QWidget(self)
        central.setFocusPolicy(Qt.NoFocus)
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        toolbar = QFrame(central)
        toolbar.setObjectName("dev_runner_toolbar")
        toolbar.setFixedHeight(40)
        toolbar.setFocusPolicy(Qt.NoFocus)
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(12, 4, 12, 4)
        tb_layout.setSpacing(10)

        self.lbl_badge = QLabel(toolbar)
        self.lbl_badge.setObjectName("dev_runner_badge")
        self.lbl_badge.setFocusPolicy(Qt.NoFocus)
        tb_layout.addWidget(self.lbl_badge)

        self.lbl_status = QLabel(toolbar)
        self.lbl_status.setObjectName("dev_runner_status")
        self.lbl_status.setFocusPolicy(Qt.NoFocus)
        tb_layout.addWidget(self.lbl_status, 1)

        self.btn_reload = QPushButton(toolbar)
        self.btn_reload.setObjectName("dev_runner_reload_btn")
        self.btn_reload.setFocusPolicy(Qt.NoFocus)
        self.btn_reload.clicked.connect(self.reload_current_module)
        tb_layout.addWidget(self.btn_reload)

        root.addWidget(toolbar)

        self.workspace = QStackedWidget(central)
        self.workspace.setObjectName("dev_runner_workspace")
        self.workspace.setFocusPolicy(Qt.NoFocus)
        root.addWidget(self.workspace, 1)

    def mount_target_module(self) -> Optional[QWidget]:
        """Монтирует целевой модуль в workspace."""
        view = self.module_host.mount_view(self.module_id, respect_lazy=False)
        if view is not None:
            if view.focusPolicy() != Qt.NoFocus:
                view.setFocusPolicy(Qt.NoFocus)
            self.workspace.addWidget(view)
            self.workspace.setCurrentWidget(view)
        return view

    def reload_current_module(self) -> tuple[bool, str]:
        """Горячая перезагрузка целевого модуля в dev-окне."""
        ok, message = self.module_host.reload_module(
            self.module_id,
            stack_widget=self.workspace,
            bootstrap_fn=self._bootstrap_host,
        )
        self._last_reload = (ok, message)
        self._update_status_label()
        return ok, message

    def _update_status_label(self) -> None:
        if self._last_reload is None:
            self.lbl_status.setText(t("showcase.dev_runner.status_ready", module_id=self.module_id))
            self.lbl_status.setProperty("error", "false")
        else:
            ok, msg = self._last_reload
            if ok:
                self.lbl_status.setText(
                    t("showcase.dev_runner.status_reloaded", module_id=self.module_id)
                )
                self.lbl_status.setProperty("error", "false")
            else:
                self.lbl_status.setText(t("showcase.dev_runner.status_denied", reason=msg))
                self.lbl_status.setProperty("error", "true")
        if self.lbl_status.style():
            self.lbl_status.style().unpolish(self.lbl_status)
            self.lbl_status.style().polish(self.lbl_status)

    def retranslate_ui(self) -> None:
        self.setWindowTitle(t("showcase.dev_runner.title", module_id=self.module_id))
        self.lbl_badge.setText(t("showcase.dev_runner.badge", module_id=self.module_id))
        self.btn_reload.setText(t("showcase.dev_runner.reload_btn"))
        self._update_status_label()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def center_on_primary_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + (geo.height() - self.height()) // 2
        self.move(x, y)

    def cleanup(self) -> None:
        if self._cleaned_up:
            return
        self._cleaned_up = True
        try:
            bus.language_changed.disconnect(self._on_language_changed)
        except Exception:
            pass
        if hasattr(self, "module_host"):
            self.module_host.cleanup_all()

    def closeEvent(self, event) -> None:
        self.cleanup()
        super().closeEvent(event)


def create_dev_module_runner(
    module_id: str,
    config: Optional[AppConfig] = None,
) -> DevModuleRunnerWindow:
    """Фабрика создания изолированного dev-окна для module_id."""
    return DevModuleRunnerWindow(module_id=module_id, config=config)
