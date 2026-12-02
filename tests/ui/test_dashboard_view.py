"""
Тесты для DuckMain Dashboard Split View (ui/dashboard_view.py) и интеграции в MainWindow:
- инварианты Qt.NoFocus, TOUCH_MIN_SIZE >= 44, отсутствие :hover, Dual-Theme и retranslate_ui()
- NowPlayingCard (media_state_changed, playback_device_changed, master_volume_changed, транспорт и аудиовыход)
- QuickDeckCard (2x2 макросы, deck_page_changed, DeckActionDispatcher)
- TelemetryPeripheralsCard (sensors_updated, peripherals_updated)
- горизонтальный свайп влево -> bus.home_requested
- отсутствие утечек сигналов после cleanup()
- переключение HomeView <-> DashboardView в MainWindow
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QPushButton

from core.config import AppConfig
from core.event_bus import bus
from core.i18n import I18nManager
from core.theme import TOUCH_MIN_SIZE
from modules.deck.models import DeckActionConfig, DeckButtonConfig, DeckPageConfig, DeckRootConfig
from ui.dashboard_view import DashboardView
from ui.main_window import MainWindow


def _make_deck_config() -> DeckRootConfig:
    buttons = [
        DeckButtonConfig(
            id=f"btn_{i}",
            slot_index=i,
            name=f"Macro {i + 1}",
            title=f"Macro {i + 1}",
            icon="⚡",
            action=DeckActionConfig(action_type="hotkey", params={"keys": "ctrl+c"}),
        )
        for i in range(4)
    ]
    page1 = DeckPageConfig(id="default", name="Main", buttons=buttons)
    page2 = DeckPageConfig(
        id="stream",
        name="Stream",
        buttons=[
            DeckButtonConfig(
                id="btn_stream_1",
                slot_index=0,
                name="Scene 1",
                title="Scene 1",
                icon="🎥",
                action=DeckActionConfig(action_type="hotkey", params={"keys": "f13"}),
            )
        ],
    )
    return DeckRootConfig(active_profile="default", pages=[page1, page2])


@pytest.mark.unit
def test_dashboard_view_invariants_theme_and_retranslate(qapp):
    I18nManager().set_language("ru")
    view = DashboardView(config=AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain"))
    try:
        assert view.focusPolicy() == Qt.NoFocus
        qss = view.dashboard_root.styleSheet()
        assert ":hover" not in qss

        buttons = view.findChildren(QPushButton)
        assert len(buttons) >= 9  # 3 transport + audio + 3 header + 4 quick deck
        for btn in buttons:
            assert btn.focusPolicy() == Qt.NoFocus
            assert btn.minimumSizeHint().width() >= TOUCH_MIN_SIZE or btn.width() >= TOUCH_MIN_SIZE

        assert "Сейчас играет" in view.now_playing_card.lbl_card_title.text()

        view.apply_theme("obsidian")
        assert view._theme_name == "obsidian"
        assert ":hover" not in view.dashboard_root.styleSheet()

        I18nManager().set_language("en")
        assert "Now Playing" in view.now_playing_card.lbl_card_title.text()
        assert "System & Peripherals" in view.telemetry_card.lbl_title.text()
    finally:
        view.cleanup()
        I18nManager().set_language("ru")


@pytest.mark.unit
def test_dashboard_now_playing_signals_and_actions(qapp):
    view = DashboardView()
    media_actions = []
    audio_cmds = []
    open_apps = []

    on_media = lambda act: media_actions.append(act)  # noqa: E731
    on_audio = lambda cmd: audio_cmds.append(cmd)  # noqa: E731
    on_open = lambda app_id: open_apps.append(app_id)  # noqa: E731

    bus.media_action_requested.connect(on_media)
    bus.audio_command_requested.connect(on_audio)
    bus.open_app_requested.connect(on_open)
    try:
        bus.media_state_changed.emit({
            "title": "Synthwave Night",
            "artist": "FM-84",
            "is_playing": True,
            "source_app": "Spotify",
        })
        assert view.now_playing_card.lbl_title.text() == "Synthwave Night"
        assert view.now_playing_card.lbl_artist.text() == "FM-84"
        assert view.now_playing_card.btn_play_pause.text() == "⏸"

        bus.playback_device_changed.emit("Headphones", "dev-1")
        bus.master_volume_changed.emit(0.75, False)
        assert "Headphones" in view.now_playing_card.btn_audio_output.text()
        assert "75%" in view.now_playing_card.btn_audio_output.text()

        view.now_playing_card.btn_prev.click()
        view.now_playing_card.btn_play_pause.click()
        view.now_playing_card.btn_next.click()
        assert media_actions == ["prev", "toggle_play", "next"]

        view.now_playing_card.btn_audio_output.click()
        assert len(audio_cmds) == 1
        assert audio_cmds[0]["target"] == "device"
        assert audio_cmds[0]["command"] == "toggle_device"

        view.now_playing_card.btn_open_media.click()
        assert open_apps == ["music"]
    finally:
        bus.media_action_requested.disconnect(on_media)
        bus.audio_command_requested.disconnect(on_audio)
        bus.open_app_requested.disconnect(on_open)
        view.cleanup()


@pytest.mark.unit
def test_dashboard_quick_deck_and_telemetry_widgets(qapp):
    mock_dispatcher = MagicMock()
    mock_dispatcher.action_started = MagicMock()
    mock_dispatcher.action_finished = MagicMock()
    mock_dispatcher.dispatch.return_value = True

    with patch("ui.dashboard_view.DeckConfigLoader.load_from_file", return_value=_make_deck_config()):
        view = DashboardView(dispatcher=mock_dispatcher)

    open_apps = []
    on_open = lambda app_id: open_apps.append(app_id)  # noqa: E731
    bus.open_app_requested.connect(on_open)
    try:
        assert "Macro 1" in view.quick_deck_card._slot_buttons[0].text()
        assert "Macro 4" in view.quick_deck_card._slot_buttons[3].text()

        view.quick_deck_card._slot_buttons[0].click()
        mock_dispatcher.dispatch.assert_called_once()

        # Переключение страницы DuckDeck по EventBus
        bus.deck_page_changed.emit("stream")
        assert "Scene 1" in view.quick_deck_card._slot_buttons[0].text()
        assert not view.quick_deck_card._slot_buttons[1].isEnabled()

        # Телеметрия и периферия
        bus.sensors_updated.emit({"cpu_temp": 82.4, "gpu_temp": 69.0})
        assert view.telemetry_card.lbl_cpu_val.text() == "82°C"
        assert view.telemetry_card.lbl_cpu_val.property("state") == "error"
        assert view.telemetry_card.lbl_gpu_val.text() == "69°C"
        assert view.telemetry_card.lbl_gpu_val.property("state") == "warn"

        bus.peripherals_updated.emit([
            {"name": "Logitech G Pro", "category": "mouse", "battery_percent": 12, "is_charging": False, "is_connected": True},
            {"name": "AirPods", "category": "headset", "battery_percent": 88, "is_charging": True, "is_connected": True},
        ])
        assert "12%" in view.telemetry_card._periph_labels[0].text()
        assert view.telemetry_card._periph_labels[0].property("low") == "true"
        assert "⚡" in view.telemetry_card._periph_labels[1].text()

        view.quick_deck_card.btn_open_deck.click()
        view.telemetry_card.btn_open_sensors.click()
        assert open_apps == ["deck", "telemetry"]
    finally:
        bus.open_app_requested.disconnect(on_open)
        view.cleanup()


@pytest.mark.unit
def test_dashboard_swipe_left_and_cleanup_no_leaks(qapp):
    view = DashboardView()
    home_calls = []
    on_home = lambda: home_calls.append(True)  # noqa: E731
    bus.home_requested.connect(on_home)
    try:
        press = QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(400, 200),
            QPointF(400, 200),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        view.eventFilter(view.dashboard_root, press)
        release = QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(260, 205),
            QPointF(260, 205),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        assert view.eventFilter(view.dashboard_root, release) is True
        assert len(home_calls) == 1

        # Проверка cleanup() и отсутствия реакции на сигналы после очистки
        view.cleanup()
        view.cleanup()  # идемпотентность

        bus.media_state_changed.emit({"title": "After Cleanup", "is_playing": True})
        bus.sensors_updated.emit({"cpu_temp": 99.0})
        bus.theme_changed.emit("duckmain")
        assert view.now_playing_card.lbl_title.text() != "After Cleanup"
        assert view.telemetry_card.lbl_cpu_val.text() != "99°C"
    finally:
        bus.home_requested.disconnect(on_home)
        view.cleanup()


@pytest.mark.unit
def test_main_window_dashboard_toggle_and_cleanup(qapp):
    cfg = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
    with (
        patch("ui.main_window.FocusGuardian.start_hook"),
        patch("ui.main_window.FocusGuardian.enable_stealth_window_style"),
        patch("ui.main_window.MouseBarrier.enable"),
        patch("ui.main_window.ProcessWatcher.start"),
        patch("ui.main_window.PeripheralsService.start"),
    ):
        win = MainWindow(cfg)
        try:
            assert win.workspace_host.currentWidget() is win.page_home
            bus.dashboard_toggle_requested.emit()
            assert win.workspace_host.currentWidget() is win.page_dashboard
            assert win.duckmain_dock._workspace_mode == "dashboard"

            bus.dashboard_toggle_requested.emit()
            assert win.workspace_host.currentWidget() is win.page_home
            assert win.duckmain_dock._workspace_mode == "home"
        finally:
            win.close()
            assert win.page_dashboard._is_cleaned_up is True
