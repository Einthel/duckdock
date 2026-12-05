"""
Тесты для структурированного EventBus (домены, диагностический трекер подписок)
и архитектурного инварианта The Dependency Rule (core/ не импортирует ui/ и modules/).
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from PySide6.QtCore import Signal

from core.event_bus import EventBus, SIGNAL_DOMAINS, bus, get_signal_domain


@pytest.mark.unit
def test_core_has_no_imports_from_ui_or_modules():
    """
    The Dependency Rule: ни один файл в core/ не должен импортировать ui или modules.
    """
    core_dir = Path(__file__).resolve().parents[2] / "core"
    py_files = list(core_dir.rglob("*.py"))
    assert len(py_files) > 0

    violations: list[str] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(core_dir.parent)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in ("ui", "modules"):
                        violations.append(f"{rel}:{node.lineno}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in ("ui", "modules"):
                    violations.append(f"{rel}:{node.lineno}: from {node.module} import ...")

    assert violations == [], f"Нарушение Dependency Rule в core/: {violations}"


@pytest.mark.unit
def test_event_bus_all_signals_assigned_to_domains():
    """
    Каждый Signal на классе EventBus должен быть зарегистрирован ровно в одном домене SIGNAL_DOMAINS.
    """
    class_signals = {
        name
        for name, attr in EventBus.__dict__.items()
        if isinstance(attr, Signal)
    }
    domain_signals: list[str] = []
    for sigs in SIGNAL_DOMAINS.values():
        domain_signals.extend(sigs)

    # Нет дублей между доменами
    assert len(domain_signals) == len(set(domain_signals))
    # 100% покрытие сигналов класса EventBus
    assert set(domain_signals) == class_signals

    assert get_signal_domain("media_state_changed") == "media"
    assert get_signal_domain("deck_action_requested") == "deck"
    assert get_signal_domain("nonexistent_signal_xyz") is None


@pytest.mark.unit
def test_event_bus_subscription_tracker_and_leak_diff(qapp):
    """
    Проверка диагностического трекера подписок EventBus:
    connectNotify / disconnectNotify, snapshot_subscriptions и diff_subscriptions.
    """
    bus.reset_tracker_stats()
    bus.enable_tracker(True)

    before = bus.snapshot_subscriptions()
    received: list[str] = []

    def _handler(val: str) -> None:
        received.append(val)

    bus.deck_notification.connect(_handler)
    try:
        assert bus.get_receiver_count("deck_notification") == before.get("deck_notification", 0) + 1

        after_connect = bus.snapshot_subscriptions()
        diff = bus.diff_subscriptions(before, after_connect)
        assert diff == {"deck_notification": 1}

        stats = bus.get_subscription_stats()
        assert stats["deck_notification"]["connects"] >= 1
        assert stats["deck_notification"]["active"] >= 1

        bus.deck_notification.emit("ping")
        assert received == ["ping"]
    finally:
        bus.deck_notification.disconnect(_handler)

    after_disconnect = bus.snapshot_subscriptions()
    assert bus.diff_subscriptions(before, after_disconnect) == {}
