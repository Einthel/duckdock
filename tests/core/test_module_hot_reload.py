"""
Тесты управляемого Dev Hot-Reload (ModuleHost.reload_module) и изолированного раннера --module <id>.
"""
from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStackedWidget, QWidget

import core.event_bus
from core.config_schema import AppConfig
from core.event_bus import bus
from core.module_host import ModuleContext, ModuleHost, ModulePlugin
from modules.bootstrap import bootstrap_builtin_modules
from modules.settings.center.manager import SettingsCenterManager
from ui.dev_module_runner import DevModuleRunnerWindow, create_dev_module_runner
from ui.showcase_view import ShowcaseView


@pytest.mark.unit
def test_reload_module_blocks_when_supports_hot_reload_false(qapp):
    cfg = AppConfig()
    host = ModuleHost(config=cfg)

    cleaned = []

    class _NoReloadView(QWidget):
        def cleanup(self) -> None:
            cleaned.append(True)

    host.register_plugin(
        ModulePlugin(
            module_id="native_mod",
            view_factory=lambda ctx: _NoReloadView(),
            supports_hot_reload=False,
            reload_package="modules.telemetry",
        )
    )
    view = host.mount_view("native_mod")
    assert view is not None

    ok, msg = host.reload_module("native_mod")
    assert ok is False
    assert "supports_hot_reload=False" in msg
    assert host.get_view("native_mod") is view
    assert cleaned == []
    host.cleanup_all()


@pytest.mark.unit
def test_bootstrap_sets_supports_hot_reload_flags(qapp):
    cfg = AppConfig()
    host = ModuleHost(config=cfg)
    bootstrap_builtin_modules(host, init_services=False)

    for non_reloadable in ("media", "youtube", "youtube_music", "twitch", "telemetry"):
        plugin = host.get_plugin(non_reloadable)
        assert plugin is not None
        assert plugin.supports_hot_reload is False

    for reloadable in ("audio", "deck", "peripherals", "duckmain"):
        plugin = host.get_plugin(reloadable)
        assert plugin is not None
        assert plugin.supports_hot_reload is True


@pytest.mark.unit
def test_reload_module_purges_sys_modules_preserves_core_and_no_duplicate_bus_signals(qapp):
    cfg = AppConfig()
    host = ModuleHost(config=cfg)
    stack = QStackedWidget()

    other_before = QWidget()
    other_after = QWidget()
    stack.addWidget(other_before)

    fake_pkg_name = "modules._test_hot_pkg"
    fake_sub_name = "modules._test_hot_pkg.view"
    signal_hits: list[int] = []
    cleanup_calls: list[int] = []
    retranslate_calls: list[int] = []
    theme_calls: list[str] = []
    generation = {"n": 0}

    def _install_fake_modules() -> None:
        pkg_mod = types.ModuleType(fake_pkg_name)
        sub_mod = types.ModuleType(fake_sub_name)
        sys.modules[fake_pkg_name] = pkg_mod
        sys.modules[fake_sub_name] = sub_mod

    class _ReloadableView(QWidget):
        def __init__(self, gen: int) -> None:
            super().__init__()
            self.gen = gen
            self.setFocusPolicy(Qt.StrongFocus)
            self._cleaned = False
            bus.deck_config_updated.connect(self._on_signal)

        def _on_signal(self) -> None:
            signal_hits.append(self.gen)

        def retranslate_ui(self) -> None:
            retranslate_calls.append(self.gen)

        def apply_theme(self, theme_name: str) -> None:
            theme_calls.append(f"{self.gen}:{theme_name}")

        def cleanup(self) -> None:
            if self._cleaned:
                return
            self._cleaned = True
            cleanup_calls.append(self.gen)
            try:
                bus.deck_config_updated.disconnect(self._on_signal)
            except Exception:
                pass

    def _bootstrap_fake(target_host: ModuleHost) -> None:
        generation["n"] += 1
        gen = generation["n"]
        _install_fake_modules()
        target_host.register_plugin(
            ModulePlugin(
                module_id="test_hot",
                view_factory=lambda ctx, g=gen: _ReloadableView(g),
                supports_hot_reload=True,
                reload_package=fake_pkg_name,
            ),
            replace=True,
        )

    try:
        _bootstrap_fake(host)
        view1 = host.mount_view("test_hot")
        assert view1 is not None
        assert view1.focusPolicy() == Qt.NoFocus
        stack.addWidget(view1)
        stack.addWidget(other_after)
        stack.setCurrentWidget(view1)
        assert stack.indexOf(view1) == 1

        # Запоминаем ссылки на ядро и EventBus
        core_bus_mod = sys.modules["core.event_bus"]
        core_host_mod = sys.modules["core.module_host"]

        refreshed_tabs: list[str] = []
        ok, msg = host.reload_module(
            "test_hot",
            stack_widget=stack,
            bootstrap_fn=_bootstrap_fake,
            settings_tab_updater=lambda tid, _f: refreshed_tabs.append(str(tid)),
        )
        assert ok is True, msg
        view2 = host.get_view("test_hot")
        assert view2 is not None
        assert view2 is not view1
        assert view2.focusPolicy() == Qt.NoFocus
        assert stack.indexOf(view2) == 1
        assert stack.indexOf(view1) == -1
        assert stack.currentWidget() is view2
        assert cleanup_calls == [1]
        assert retranslate_calls == [2]
        assert theme_calls == [f"2:{cfg.ui_theme}"]

        # Ядро и EventBus не были выгружены из sys.modules
        assert sys.modules["core.event_bus"] is core_bus_mod
        assert sys.modules["core.module_host"] is core_host_mod
        assert core.event_bus.bus is bus

        # Сигнал EventBus должен сработать ровно 1 раз и только на новом view (gen=2)
        bus.deck_config_updated.emit()
        assert signal_hits == [2]

        # Повторный reload -> сигнал всё ещё срабатывает ровно 1 раз (gen=3)
        ok2, _ = host.reload_module("test_hot", stack_widget=stack, bootstrap_fn=_bootstrap_fake)
        assert ok2 is True
        signal_hits.clear()
        bus.deck_config_updated.emit()
        assert signal_hits == [3]
        assert cleanup_calls == [1, 2]
    finally:
        host.cleanup_all()
        sys.modules.pop(fake_sub_name, None)
        sys.modules.pop(fake_pkg_name, None)


@pytest.mark.unit
def test_settings_center_refresh_tab_safe_when_closed(qapp):
    SettingsCenterManager.reset_instance()
    factory = MagicMock()
    with patch("modules.settings.center.manager.register_settings_tab_factory"):
        assert SettingsCenterManager.refresh_tab("deck", factory) is False
    factory.assert_not_called()


@pytest.mark.unit
def test_showcase_view_dev_reload_controls(qapp):
    view = ShowcaseView(config=AppConfig())
    try:
        assert view.cmb_reload_module.focusPolicy() == Qt.NoFocus
        assert view.btn_reload_module.focusPolicy() == Qt.NoFocus
        assert view.cmb_reload_module.count() > 0

        received: list[str] = []

        def _on_req(mod_id: str) -> None:
            received.append(mod_id)

        bus.module_reload_requested.connect(_on_req)
        try:
            idx = view.cmb_reload_module.findData("deck")
            assert idx >= 0
            view.cmb_reload_module.setCurrentIndex(idx)
            view.btn_reload_module.click()
            assert received == ["deck"]
        finally:
            bus.module_reload_requested.disconnect(_on_req)

        bus.module_reload_finished.emit("deck", True, "Reloaded")
        assert "deck" in view.lbl_reload_status.text()

        bus.module_reload_finished.emit("youtube", False, "supports_hot_reload=False")
        assert "youtube" in view.lbl_reload_status.text()
    finally:
        view.cleanup()


@pytest.mark.unit
def test_dev_module_runner_mounts_and_reloads_module(qapp):
    cfg = AppConfig()
    runner = create_dev_module_runner("deck", config=cfg)
    try:
        assert isinstance(runner, DevModuleRunnerWindow)
        assert runner.focusPolicy() == Qt.NoFocus
        assert runner.btn_reload.focusPolicy() == Qt.NoFocus
        assert runner.workspace.focusPolicy() == Qt.NoFocus
        assert runner.module_host.is_mounted("deck") is True
        assert runner.workspace.count() == 1

        old_view = runner.module_host.get_view("deck")
        with patch.object(runner.module_host, "_resolve_reload_package", return_value=None):
            ok, msg = runner.reload_current_module()
        assert ok is True, msg
        new_view = runner.module_host.get_view("deck")
        assert new_view is not None
        assert new_view is not old_view
        assert new_view.focusPolicy() == Qt.NoFocus
        assert runner.workspace.count() == 1
        assert runner.workspace.currentWidget() is new_view
    finally:
        runner.cleanup()
        runner.close()


@pytest.mark.unit
def test_cli_module_arg_and_unknown_module_handling(qapp, capsys):
    import main as app_main

    parsed = app_main.parse_args(["--module", "deck"])
    assert parsed.module_id == "deck"

    with pytest.raises(ValueError, match="Unknown or viewless module_id"):
        create_dev_module_runner("nonexistent_module_xyz", config=AppConfig())

    with patch("modules.deck.actions.screen_capture.ClipboardHelper.get_instance"):
        rc = app_main.main(["--module", "nonexistent_module_xyz"])
    assert rc == 2
    out = capsys.readouterr().out
    assert "Available modules:" in out
