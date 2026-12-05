"""
Модульные тесты контейнера жизненного цикла ModuleHost, ModuleContext и modules/bootstrap.py.
"""
from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from core.config_schema import AppConfig
from core.module_host import ModuleContext, ModuleFactorySpec, ModuleHost, ModulePlugin
from core.settings_base import BaseSettingsTab
from modules.bootstrap import bootstrap_builtin_modules


class _DummyView(QWidget):
    def __init__(self, focus_policy: Qt.FocusPolicy = Qt.StrongFocus) -> None:
        super().__init__()
        self.setFocusPolicy(focus_policy)
        self.cleaned_up = False

    def cleanup(self) -> None:
        self.cleaned_up = True


class _DummyService:
    def __init__(self) -> None:
        self.cleaned_up = False

    def cleanup(self) -> None:
        self.cleaned_up = True


class _DummySettingsTab(BaseSettingsTab):
    def __init__(self, context: ModuleContext) -> None:
        super().__init__()
        self.context = context


@pytest.mark.unit
def test_module_context_services_and_duplicate_guard():
    cfg = AppConfig()
    ctx = ModuleContext(config=cfg)
    svc = _DummyService()

    ctx.register_service("demo", svc)
    assert ctx.has_service("demo") is True
    assert ctx.get_service("demo") is svc
    assert ctx.get_service("missing", "fallback") == "fallback"

    with pytest.raises(ValueError):
        ctx.register_service("demo", _DummyService())

    svc2 = _DummyService()
    ctx.register_service("demo", svc2, replace=True)
    assert ctx.get_service("demo") is svc2

    ctx.cleanup_services()
    assert svc2.cleaned_up is True


@pytest.mark.unit
def test_module_host_lifecycle_stealth_focus_and_cleanup(qapp):
    cfg = AppConfig()
    host = ModuleHost(config=cfg)
    assert ModuleFactorySpec is ModulePlugin

    svc = _DummyService()
    view_holder: list[_DummyView] = []

    def _make_view(ctx: ModuleContext) -> QWidget:
        assert ctx.get_service("demo_svc") is svc
        v = _DummyView(focus_policy=Qt.StrongFocus)
        view_holder.append(v)
        return v

    plugin = ModulePlugin(
        module_id="demo",
        service_factory=lambda ctx: svc,
        service_name="demo_svc",
        view_factory=_make_view,
    )
    host.register_plugin(plugin)

    with pytest.raises(ValueError):
        host.register_plugin(plugin)

    mounted = host.mount_view("demo")
    assert mounted is view_holder[0]
    assert mounted.focusPolicy() == Qt.NoFocus
    assert host.is_mounted("demo") is True
    assert host.mount_view("demo") is mounted

    assert host.unmount("demo") is True
    assert host.is_mounted("demo") is False
    assert view_holder[0].cleaned_up is True
    assert host.unmount("demo") is False

    # Повторное монтирование + cleanup_all()
    mounted2 = host.mount_view("demo")
    assert mounted2 is not None
    host.cleanup_all()
    assert host.is_mounted("demo") is False
    assert mounted2.cleaned_up is True
    assert svc.cleaned_up is True


@pytest.mark.unit
def test_module_host_lazy_mount_and_eager_mount(qapp):
    cfg = AppConfig()
    host = ModuleHost(config=cfg)

    host.register_plugin(
        ModulePlugin(
            module_id="eager_mod",
            view_factory=lambda ctx: _DummyView(),
            lazy_mount=False,
        )
    )
    host.register_plugin(
        ModulePlugin(
            module_id="lazy_mod",
            view_factory=lambda ctx: _DummyView(),
            lazy_mount=True,
        )
    )

    eager = host.mount_eager_views(["eager_mod", "lazy_mod"])
    assert "eager_mod" in eager
    assert "lazy_mod" not in eager
    assert host.is_mounted("eager_mod") is True
    assert host.is_mounted("lazy_mod") is False

    # Явный mount_view() без respect_lazy монтирует lazy-модуль
    lazy_view = host.mount_view("lazy_mod")
    assert lazy_view is not None
    assert lazy_view.focusPolicy() == Qt.NoFocus
    assert host.is_mounted("lazy_mod") is True

    host.cleanup_all()


@pytest.mark.unit
def test_module_host_register_settings_tabs_and_deduplication(qapp):
    cfg = AppConfig()
    host = ModuleHost(config=cfg)

    host.register_plugin(
        ModulePlugin(
            module_id="youtube",
            settings_tab_factory=lambda ctx: _DummySettingsTab(ctx),
            settings_tab_id="media",
        )
    )
    host.register_plugin(
        ModulePlugin(
            module_id="twitch",
            settings_tab_factory=lambda ctx: _DummySettingsTab(ctx),
            settings_tab_id="media",
        )
    )
    host.register_plugin(
        ModulePlugin(
            module_id="deck",
            settings_tab_factory=lambda ctx: _DummySettingsTab(ctx),
        )
    )

    registered: dict[str | int, object] = {}
    keys = host.register_settings_tabs(lambda k, f: registered.__setitem__(k, f))
    assert keys == ["media", "deck"]
    assert set(registered.keys()) == {"media", "deck"}

    tab = registered["deck"]()
    assert isinstance(tab, _DummySettingsTab)
    assert tab.context is host.context


@pytest.mark.unit
def test_bootstrap_deck_settings_gets_audio_provider_without_mounting_audio_view(qapp):
    """DeckSettingsTab получает audio_manager и audio_devices_provider через ModuleContext даже без AudioMixerView."""
    cfg = AppConfig()
    host = ModuleHost(config=cfg)
    bootstrap_builtin_modules(host, init_services=False)

    mock_dev = MagicMock()
    mock_dev.id = "dev-1"
    mock_dev.name = "Headphones"
    mock_audio_mgr = MagicMock()
    mock_audio_mgr.get_playback_devices.return_value = [mock_dev]
    host.context.register_service("audio_manager", mock_audio_mgr, replace=True)

    assert host.is_mounted("audio") is False

    provider = host.context.get_service("audio_devices_provider")
    assert callable(provider)
    assert provider() == [("dev-1", "Headphones")]

    deck_plugin = host.get_plugin("deck")
    assert deck_plugin is not None
    assert deck_plugin.settings_tab_factory is not None
    tab = deck_plugin.settings_tab_factory(host.context)
    try:
        assert tab.editor_widget._audio_manager is mock_audio_mgr
        assert tab.editor_widget._audio_devices_provider is provider
    finally:
        tab.cleanup()


@pytest.mark.unit
def test_dependency_rule_for_module_host_and_bootstrap():
    """core/module_host.py не импортирует ui/ или modules/; modules/bootstrap.py не импортирует ui/."""
    root = Path(__file__).resolve().parent.parent.parent

    def _imported_roots(file_path: Path) -> set[str]:
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    roots.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        return roots

    core_host_imports = _imported_roots(root / "core" / "module_host.py")
    assert "ui" not in core_host_imports
    assert "modules" not in core_host_imports

    bootstrap_imports = _imported_roots(root / "modules" / "bootstrap.py")
    assert "ui" not in bootstrap_imports
