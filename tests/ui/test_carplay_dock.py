"""
Тесты для CarPlayDock, ControlPopover и горячего переключения Classic <-> CarPlay в MainWindow.
"""
from unittest.mock import patch

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QPushButton

from core.config import AppConfig
from core.event_bus import bus
from core.theme import TOUCH_MIN_SIZE
from ui.carplay_dock import MAX_MRU_SLOTS, CarPlayDock
from ui.control_popover import ControlPopover
from ui.main_window import MainWindow


@pytest.mark.unit
def test_carplay_dock_invariants_and_mru(qapp):
    dock = CarPlayDock(theme_name="obsidian")
    assert dock.width() == 80
    assert dock.focusPolicy() == Qt.NoFocus

    for btn in dock.findChildren(QPushButton):
        assert btn.focusPolicy() == Qt.NoFocus
        assert btn.minimumWidth() >= TOUCH_MIN_SIZE or btn.width() >= TOUCH_MIN_SIZE
        assert btn.minimumHeight() >= TOUCH_MIN_SIZE or btn.height() >= TOUCH_MIN_SIZE

    opened = []
    def _on_open(app_id: str) -> None:
        opened.append(app_id)

    bus.open_app_requested.connect(_on_open)
    try:
        dock.push_mru("app:spotify.exe", title="Spotify")
        dock.set_active_app("app:spotify.exe")
        assert dock._slot_app_ids[0] == "app:spotify.exe"
        assert dock._slot_buttons[0].property("active") == "true"
        assert len(dock._mru_apps) <= MAX_MRU_SLOTS

        dock._slot_buttons[0].click()
        assert opened == ["app:spotify.exe"]
    finally:
        bus.open_app_requested.disconnect(_on_open)
        dock.cleanup()


@pytest.mark.unit
def test_carplay_dock_status_indicators_and_home_toggle(qapp):
    dock = CarPlayDock(theme_name="carplay")
    home_events = []
    dash_events = []
    bus.home_requested.connect(lambda: home_events.append(True))
    bus.dashboard_toggle_requested.connect(lambda: dash_events.append(True))

    try:
        bus.master_volume_changed.emit(0.5, True)
        bus.peripherals_updated.emit([{"device_id": "m1", "battery_percent": 10, "is_low_battery": True}])
        bus.input_lock_toggled.emit(True)

        ind_text = dock.lbl_indicators.text()
        assert "🔇" in ind_text
        assert "🪫" in ind_text
        assert "🔒" in ind_text

        dock.set_workspace_mode("home")
        assert dock.btn_home.text() == "◫"
        dock.btn_home.click()
        assert len(dash_events) == 1

        dock.set_workspace_mode("app")
        assert dock.btn_home.text() == "⊞"
        dock.btn_home.click()
        assert len(home_events) == 1

        dock.apply_theme("obsidian")
        dock.retranslate_ui()
    finally:
        dock.cleanup()


@pytest.mark.unit
def test_control_popover_actions_and_autoclose(qapp):
    from PySide6.QtWidgets import QWidget

    host = QWidget()
    host.resize(1024, 600)
    popover = ControlPopover(theme_name="obsidian", parent=host)

    assert popover.focusPolicy() == Qt.NoFocus
    for btn in (popover.btn_dimmer, popover.btn_input_lock, popover.btn_settings):
        assert btn.focusPolicy() == Qt.NoFocus
        assert btn.minimumHeight() >= 48

    dimmer_hits = []
    lock_hits = []
    settings_hits = []
    bus.dimmer_toggle_requested.connect(lambda: dimmer_hits.append(True))
    bus.input_lock_toggled.connect(lock_hits.append)
    bus.open_settings_requested.connect(lambda mid, ctx: settings_hits.append((mid, ctx)))

    try:
        popover.show_popover()
        assert popover.pos().x() == 88
        assert popover.pos().y() == 12
        assert not popover.isHidden()

        popover.btn_dimmer.click()
        assert len(dimmer_hits) == 1
        assert popover.isHidden()

        popover.show_popover()
        popover.btn_input_lock.click()
        assert lock_hits[-1] is True
        assert popover.isHidden()

        popover.show_popover()
        popover.btn_settings.click()
        assert settings_hits == [("general", {})]
        assert popover.isHidden()

        # Внешний клик по host закрывает поповер
        popover.show_popover()
        assert not popover.isHidden()
        evt = QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(500, 300),
            QPointF(500, 300),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        qapp.sendEvent(host, evt)
        assert popover.isHidden()

        popover.apply_theme("carplay")
        popover.retranslate_ui()
    finally:
        popover.cleanup()
        host.deleteLater()


@pytest.mark.unit
def test_main_window_shell_mode_hot_switching(qapp):
    config = AppConfig(ui_shell_mode="classic", ui_theme="obsidian")
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)

    try:
        assert win.testAttribute(Qt.WA_ShowWithoutActivating)
        assert win.left_dock_stack.currentWidget() is win.sidebar
        assert win.control_popover.isHidden()

        # Горячее переключение Classic -> CarPlay
        bus.shell_mode_changed.emit("carplay")
        assert win.config.ui_shell_mode == "carplay"
        assert win.left_dock_stack.currentWidget() is win.carplay_dock

        # Открытие ControlPopover по клику на статус-бар
        win.carplay_dock.btn_status.click()
        assert not win.control_popover.isHidden()

        # Переключение темы
        bus.theme_changed.emit("carplay")
        assert win.config.ui_theme == "carplay"

        # Переключение обратно в Classic скрывает ControlPopover
        bus.shell_mode_changed.emit("classic")
        assert win.left_dock_stack.currentWidget() is win.sidebar
        assert win.control_popover.isHidden()
    finally:
        win.close()
