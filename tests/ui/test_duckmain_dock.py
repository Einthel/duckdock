"""
Тесты для DuckMainDock, ControlPopover и горячего переключения Classic <-> DuckMain в MainWindow.
"""
from unittest.mock import patch

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QEventPoint, QMouseEvent, QPointingDevice, QTouchEvent, QWindow
from PySide6.QtWidgets import QPushButton

from core.config import AppConfig
from core.event_bus import bus
from core.i18n import t
from core.theme import TOUCH_MIN_SIZE
from ui.control_popover import ControlPopover
from ui.duckmain_dock import MAX_MRU_SLOTS, DuckMainDock
from ui.main_window import MainWindow


@pytest.mark.unit
def test_duckmain_dock_invariants_and_mru(qapp):
    dock = DuckMainDock(theme_name="obsidian")
    assert dock.width() == 104
    assert dock.btn_status.width() == 88
    assert dock.btn_status.height() == 86
    assert dock.btn_home.width() == 76
    assert dock.btn_home.height() == 72
    assert dock._slot_buttons[0].width() >= 76
    assert dock._slot_buttons[0].height() >= 72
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
        assert not dock._slot_buttons[0].icon().isNull()
        assert dock._slot_buttons[0].text() == ""

        dock.push_mru("app:spotify.exe", title="Spotify")
        dock.set_active_app("app:spotify.exe")
        assert dock._slot_app_ids[0] == "app:spotify.exe"
        assert dock._slot_buttons[0].property("active") == "true"
        assert len(dock._mru_apps) <= MAX_MRU_SLOTS

        dock._slot_buttons[0].click()
        assert opened == ["app:spotify.exe"]

        # Проверка сброса QIcon при вытеснении/смене слота на app:<process>
        dock.set_mru_apps(["youtube", "app:spotify.exe"])
        assert not dock._slot_buttons[0].icon().isNull()
        assert dock._slot_buttons[0].text() == ""
        assert dock._slot_buttons[1].icon().isNull()
        assert dock._slot_buttons[1].text() == "SP"
        dock.set_mru_apps(["app:spotify.exe"])
        assert dock._slot_buttons[0].icon().isNull()
        assert dock._slot_buttons[0].text() == "SP"
        assert dock._slot_buttons[1].icon().isNull()
        assert dock._slot_buttons[1].text() == ""
    finally:
        bus.open_app_requested.disconnect(_on_open)
        dock.cleanup()


@pytest.mark.unit
def test_duckmain_dock_status_indicators_and_home_toggle(qapp):
    dock = DuckMainDock(theme_name="duckmain")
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
        assert not dock.btn_home.icon().isNull()
        assert dock.btn_home.text() == ""
        assert dock.btn_home.toolTip() == t("duckmain.dock.dashboard_tooltip")
        dock.btn_home.click()
        assert len(dash_events) == 1

        dock.set_workspace_mode("app")
        assert not dock.btn_home.icon().isNull()
        assert dock.btn_home.text() == ""
        assert dock.btn_home.toolTip() == t("duckmain.dock.home_tooltip")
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
    host.setAttribute(Qt.WA_AcceptTouchEvents, True)
    host.resize(1024, 600)
    popover = ControlPopover(theme_name="obsidian", parent=host)

    assert popover.focusPolicy() == Qt.NoFocus
    for btn in (popover.btn_dimmer, popover.btn_input_lock, popover.btn_settings):
        assert btn.focusPolicy() == Qt.NoFocus
        assert btn.minimumHeight() >= 48
        assert not btn.icon().isNull()
    assert not popover.btn_dimmer.text().startswith("🌙")
    assert not popover.btn_input_lock.text().startswith("🔒")
    assert not popover.btn_settings.text().startswith("⚙")

    dimmer_hits = []
    lock_hits = []
    settings_hits = []
    bus.dimmer_toggle_requested.connect(lambda: dimmer_hits.append(True))
    bus.input_lock_toggled.connect(lock_hits.append)
    bus.open_settings_requested.connect(lambda mid, ctx: settings_hits.append((mid, ctx)))

    try:
        popover.show_popover()
        assert popover.pos().x() == 112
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

        popover.apply_theme("duckmain")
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
        assert win.left_dock_stack.width() == 104
        assert win.workspace_host.width() == 920
        assert win.left_dock_stack.currentWidget() is win.sidebar
        assert win.control_popover.isHidden()

        # Горячее переключение Classic -> DuckMain
        bus.shell_mode_changed.emit("duckmain")
        assert win.config.ui_shell_mode == "duckmain"
        assert win.left_dock_stack.currentWidget() is win.duckmain_dock

        # Открытие ControlPopover по клику на статус-бар
        win.duckmain_dock.btn_status.click()
        assert not win.control_popover.isHidden()

        # Переключение темы
        bus.theme_changed.emit("duckmain")
        assert win.config.ui_theme == "duckmain"

        # Переключение обратно в Classic скрывает ControlPopover
        bus.shell_mode_changed.emit("classic")
        assert win.left_dock_stack.currentWidget() is win.sidebar
        assert win.control_popover.isHidden()
    finally:
        win.close()


@pytest.mark.unit
def test_control_popover_event_filter_ignores_qwindow_and_checks_global_coords(qapp):
    from PySide6.QtWidgets import QWidget

    host = QWidget()
    host.setAttribute(Qt.WA_AcceptTouchEvents, True)
    host.resize(1024, 600)
    dock_btn = QPushButton(host)
    dock_btn.setObjectName("dock_status_btn")
    dock_btn.setGeometry(8, 10, 64, 68)
    dock_btn.show()

    popover = ControlPopover(theme_name="obsidian", parent=host)
    qwin = QWindow()
    touch_dev = QPointingDevice(
        "test-touch",
        0,
        QPointingDevice.DeviceType.TouchScreen,
        QPointingDevice.PointerType.Finger,
        QPointingDevice.Capability.Position,
        1,
        0,
    )

    try:
        popover.show_popover()
        assert not popover.isHidden()

        # 1. Событие на не-QWidget (QWindow) игнорируется и не закрывает шторку
        qwin_evt = QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(10, 10),
            QPointF(10, 10),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        assert popover.eventFilter(qwin, qwin_evt) is False
        assert not popover.isHidden()

        # 2. Клик по глобальным координатам внутри шторки (даже если target=host) не закрывает её
        inside_popover_global = QPointF(popover.mapToGlobal(QPoint(24, 24)))
        inside_evt = QMouseEvent(
            QEvent.MouseButtonPress,
            inside_popover_global,
            inside_popover_global,
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        qapp.sendEvent(host, inside_evt)
        assert not popover.isHidden()

        # 3. Клик по глобальным координатам dock_status_btn не закрывает шторку в eventFilter
        inside_dock_global = QPointF(dock_btn.mapToGlobal(QPoint(16, 16)))
        dock_evt = QMouseEvent(
            QEvent.MouseButtonPress,
            inside_dock_global,
            inside_dock_global,
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        qapp.sendEvent(host, dock_evt)
        assert not popover.isHidden()

        # 4. TouchBegin внутри шторки не закрывает её
        pt_inside = QEventPoint(0, QEventPoint.State.Pressed, inside_popover_global, inside_popover_global)
        touch_inside = QTouchEvent(QEvent.TouchBegin, touch_dev, Qt.NoModifier, [pt_inside])
        qapp.sendEvent(host, touch_inside)
        assert not popover.isHidden()

        # 5. TouchBegin вне шторки и dock_status_btn закрывает шторку
        outside_global = QPointF(host.mapToGlobal(QPoint(600, 300)))
        pt_outside = QEventPoint(0, QEventPoint.State.Pressed, outside_global, outside_global)
        touch_outside = QTouchEvent(QEvent.TouchBegin, touch_dev, Qt.NoModifier, [pt_outside])
        qapp.sendEvent(host, touch_outside)
        assert popover.isHidden()
    finally:
        popover.cleanup()
        qwin.deleteLater()
        host.deleteLater()


@pytest.mark.unit
def test_duckmain_dock_push_mru_stable_order_and_in_place_eviction(qapp):
    dock = DuckMainDock(theme_name="obsidian")
    try:
        # Неполный стек: новое приложение добавляется в конец
        dock.set_mru_apps(["media", "deck"])
        dock.push_mru("audio")
        assert dock._mru_apps == ["media", "deck", "audio"]

        # Полный стек: переключение на уже добавленное приложение не меняет его индекс
        dock.set_mru_apps(["media", "deck", "audio", "telemetry"])
        dock.push_mru("audio")
        assert dock._mru_apps == ["media", "deck", "audio", "telemetry"]
        assert dock._active_app_id == "audio"
        assert dock._slot_buttons[2].property("active") == "true"

        dock.push_mru("media")
        assert dock._mru_apps == ["media", "deck", "audio", "telemetry"]
        assert dock._active_app_id == "media"
        assert dock._slot_buttons[0].property("active") == "true"

        # Теперь порядок LRU (от старого к новому): deck, telemetry, audio, media.
        # Новое приложение вытесняет самый старый неактивный слот ("deck" на индексе 1) на месте.
        dock.push_mru("app:spotify.exe", title="Spotify")
        assert dock._mru_apps == ["media", "app:spotify.exe", "audio", "telemetry"]
        assert dock._slot_app_ids[1] == "app:spotify.exe"

        # Закреплённый слот ("telemetry") пропускается при вытеснении; вытесняется "audio" (индекс 2)
        dock.set_pinned_apps(["telemetry"])
        dock.push_mru("app:discord.exe", title="Discord")
        assert dock._mru_apps == ["media", "app:spotify.exe", "app:discord.exe", "telemetry"]
    finally:
        dock.cleanup()
