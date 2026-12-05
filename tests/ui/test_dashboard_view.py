"""
Тесты для DuckMain Dashboard Split View (ui/dashboard_view.py) и интеграции в MainWindow:
- инварианты Qt.NoFocus, TOUCH_MIN_SIZE >= 44, отсутствие :hover, Dual-Theme и retranslate_ui()
- NowPlayingCard (media_state_changed, playback_device_changed, master_volume_changed, транспорт и аудиовыход)
- QuickDeckCard (2x2 макросы, deck_page_changed, EventBus/ModuleContext без прямого импорта modules.deck.*)
- TelemetryPeripheralsCard (sensors_updated, peripherals_updated)
- горизонтальный свайп влево -> bus.home_requested
- отсутствие утечек сигналов после cleanup()
- переключение HomeView <-> DashboardView в MainWindow
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPixmap
from PySide6.QtWidgets import QGraphicsOpacityEffect, QPushButton

from core.color_utils import default_cover_palette, extract_cover_palette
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

        assert "Авто" in view.now_playing_card.lbl_source.toolTip()

        view.apply_theme("obsidian")
        assert view._theme_name == "obsidian"
        assert ":hover" not in view.dashboard_root.styleSheet()

        I18nManager().set_language("en")
        assert "Auto" in view.now_playing_card.lbl_source.toolTip()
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
        assert view.now_playing_card.btn_play_pause._is_playing is True

        assert view.now_playing_card.lbl_source._source_kind == "spotify"

        bus.playback_device_changed.emit("Headphones", "dev-1")
        bus.media_session_volume_changed.emit(0.75, False)
        assert view.now_playing_card.btn_audio_output._is_headphones is True
        assert "Headphones" in view.now_playing_card.btn_audio_output.toolTip()
        assert view.now_playing_card.lbl_vol_percent.text() == "75%"

        bus.playback_device_changed.emit("Realtek Speakers", "dev-2")
        assert view.now_playing_card.btn_audio_output._is_headphones is False

        view.now_playing_card.btn_prev.click()
        view.now_playing_card.btn_play_pause.click()
        view.now_playing_card.btn_next.click()
        assert media_actions == ["prev", "toggle_play", "next"]

        view.now_playing_card.btn_audio_output.click()
        assert any(
            c["target"] == "media_session" and c["command"] == "get_volume" and c["source_app"] == "Spotify"
            for c in audio_cmds
        )
        assert audio_cmds[-1]["target"] == "device"
        assert audio_cmds[-1]["command"] == "toggle_device"

        # Тап по обложке / карточке открывает плеер
        tap_p = QMouseEvent(QEvent.MouseButtonPress, QPointF(150, 150), QPointF(150, 150), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        tap_r = QMouseEvent(QEvent.MouseButtonRelease, QPointF(150, 150), QPointF(150, 150), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
        view.now_playing_card.mousePressEvent(tap_p)
        view.now_playing_card.mouseReleaseEvent(tap_r)
        assert open_apps == ["music"]
    finally:
        bus.media_action_requested.disconnect(on_media)
        bus.audio_command_requested.disconnect(on_audio)
        bus.open_app_requested.disconnect(on_open)
        view.cleanup()


@pytest.mark.unit
def test_dashboard_quick_deck_and_telemetry_widgets(qapp):
    snapshot = _make_deck_config().model_dump()
    view = DashboardView(deck_provider=lambda: snapshot)

    open_apps = []
    deck_actions = []
    on_open = lambda app_id: open_apps.append(app_id)  # noqa: E731
    on_deck_action = lambda payload: deck_actions.append(payload)  # noqa: E731
    bus.open_app_requested.connect(on_open)
    bus.deck_action_requested.connect(on_deck_action)
    try:
        assert "Macro 1" in view.quick_deck_card._slot_buttons[0].text()
        assert "Macro 4" in view.quick_deck_card._slot_buttons[3].text()

        view.quick_deck_card._slot_buttons[0].click()
        assert len(deck_actions) == 1
        assert deck_actions[0]["button_id"] == "btn_0"
        assert deck_actions[0]["page_id"] == "default"
        assert deck_actions[0]["slot_index"] == 0

        # Индикация выполнения и завершения через EventBus
        bus.deck_action_started.emit("btn_0")
        assert view.quick_deck_card._slot_buttons[0].property("state") == "executing"
        bus.deck_action_finished.emit("btn_0", True, "OK")
        assert view.quick_deck_card._slot_buttons[0].property("state") == "success"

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
        bus.deck_action_requested.disconnect(on_deck_action)
        view.cleanup()


@pytest.mark.unit
def test_dashboard_no_direct_modules_deck_imports():
    """ui/dashboard_view.py и ui/dashboard/*.py не должны импортировать modules.* напрямую."""
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    targets = [root / "ui" / "dashboard_view.py", *sorted((root / "ui" / "dashboard").glob("*.py"))]
    forbidden = []
    for path in targets:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("modules."):
                        forbidden.append(f"{path.name}: {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod.startswith("modules."):
                    forbidden.append(f"{path.name}: {mod}")
    assert forbidden == [], f"Запрещённые импорты modules.* в Dashboard: {forbidden}"


@pytest.mark.unit
def test_quick_deck_card_and_deck_view_eventbus_integration(qapp, tmp_path):
    """Интеграция QuickDeckCard <-> DeckView через EventBus без прямых импортов."""
    from PySide6.QtCore import QObject, Signal
    from modules.deck.view import DeckView

    class _StubDispatcher(QObject):
        action_started = Signal(str)
        action_finished = Signal(str, bool, str)

        def __init__(self):
            super().__init__()
            self.simulation_mode = True
            self.calls = []

        def dispatch(self, button_id, action, button_title=""):
            self.calls.append((button_id, button_title))
            self.action_started.emit(button_id)
            self.action_finished.emit(button_id, True, "Done")
            return True

    cfg_path = tmp_path / "deck_config.json"
    cfg_path.write_text(_make_deck_config().model_dump_json(), encoding="utf-8")

    stub_dispatcher = _StubDispatcher()
    deck_view = DeckView(config_path=str(cfg_path), dispatcher=stub_dispatcher)
    dash_view = DashboardView(deck_config_path="")
    try:
        # Снимок получен через bus.deck_snapshot_requested -> DeckView -> bus.deck_snapshot_updated
        assert "Macro 1" in dash_view.quick_deck_card._slot_buttons[0].text()

        # Клик в QuickDeckCard -> bus.deck_action_requested -> DeckView._on_deck_action_requested -> dispatcher
        dash_view.quick_deck_card._slot_buttons[0].click()
        assert stub_dispatcher.calls == [("btn_0", "Macro 1")]
        assert dash_view.quick_deck_card._slot_buttons[0].property("state") == "success"
    finally:
        dash_view.cleanup()
        deck_view.cleanup()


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
        bus.deck_snapshot_updated.emit({
            "active_profile": "default",
            "pages": [{"id": "default", "name": "New", "buttons": [{"id": "x", "slot_index": 0, "title": "Leaked"}]}],
        })
        bus.deck_action_started.emit("btn_0")
        bus.deck_action_finished.emit("btn_0", True, "OK")
        view.quick_deck_card._reset_slot_state(view.quick_deck_card._slot_buttons[0])
        assert view.now_playing_card.lbl_title.text() != "After Cleanup"
        assert view.telemetry_card.lbl_cpu_val.text() != "99°C"
        assert "Leaked" not in view.quick_deck_card._slot_buttons[0].text()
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
        patch("modules.peripherals.service.PeripheralsService.start"),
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


@pytest.mark.unit
def test_extract_cover_palette_hsv_and_fallback(qapp):
    # Null pixmap -> fallback
    null_pal = extract_cover_palette(QPixmap())
    assert null_pal.is_fallback is True
    assert null_pal == default_cover_palette()

    # Pure grayscale -> fallback
    gray_img = QImage(32, 32, QImage.Format_ARGB32)
    gray_img.fill(QColor(120, 120, 120))
    gray_pal = extract_cover_palette(QPixmap.fromImage(gray_img))
    assert gray_pal.is_fallback is True

    # Vivid orange/coral cover -> chromatic palette with dark contrast icon
    vivid_img = QImage(48, 48, QImage.Format_ARGB32)
    vivid_img.fill(QColor(255, 190, 40))
    pal = extract_cover_palette(QPixmap.fromImage(vivid_img))
    assert pal.is_fallback is False
    _, s_bg, v_bg, _ = pal.bg_start.getHsvF()
    assert 0.34 <= s_bg <= 0.56
    assert 0.15 <= v_bg <= 0.25
    _, s_acc, v_acc, _ = pal.accent.getHsvF()
    assert 0.64 <= s_acc <= 0.86
    assert 0.79 <= v_acc <= 0.93
    assert pal.accent_icon.name().lower() == "#12141a"


@pytest.mark.unit
def test_now_playing_card_5_buttons_seek_volume_and_cleanup(qapp):
    import base64

    # Создаём PNG-обложку в base64
    img = QImage(64, 64, QImage.Format_ARGB32)
    img.fill(QColor(30, 120, 240))
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    thumb_b64 = base64.b64encode(bytes(ba)).decode("ascii")

    view = DashboardView()
    card = view.now_playing_card
    seeks = []
    audio_cmds = []
    media_acts = []
    on_seek = lambda pos: seeks.append(pos)  # noqa: E731
    on_audio = lambda cmd: audio_cmds.append(cmd)  # noqa: E731
    on_media = lambda act: media_acts.append(act)  # noqa: E731

    bus.media_seek_requested.connect(on_seek)
    bus.audio_command_requested.connect(on_audio)
    bus.media_action_requested.connect(on_media)
    try:
        assert card.lbl_cover.size() == QSize(300, 300)
        assert card.btn_play_pause.size() == QSize(88, 76)
        assert card.btn_prev.size() == QSize(92, 76)
        assert card.btn_next.size() == QSize(92, 76)
        assert card.lbl_source.height() == 36
        assert card.btn_audio_output.height() == 36
        assert card.progress_bar.focusPolicy() == Qt.NoFocus
        assert card.volume_slider.focusPolicy() == Qt.NoFocus

        assert not hasattr(card, "btn_shuffle")
        assert not hasattr(card, "btn_repeat")
        assert card.btn_prev.width() >= 88 and card.btn_prev.height() >= 76
        assert card.btn_play_pause.width() >= 88 and card.btn_play_pause.height() >= 76
        assert card.btn_next.width() >= 88 and card.btn_next.height() >= 76

        # Проверяем 5 кнопок: при can_like=False -> opacity 0.25
        bus.media_state_changed.emit({
            "title": "Blue Horizon",
            "artist": "Artist",
            "source_app": "ru.yandex.desktop.music",
            "is_playing": True,
            "thumbnail_b64": thumb_b64,
            "position_ms": 30000,
            "duration_ms": 120000,
            "can_seek": True,
            "can_like": False,
        })
        assert not card.lbl_cover.pixmap().isNull()
        assert card._progress_timer.isActive()
        for b in (card.btn_dislike, card.btn_like):
            eff = b.graphicsEffect()
            assert isinstance(eff, QGraphicsOpacityEffect)
            assert eff.opacity() == pytest.approx(0.25)
            assert not b.isEnabled()

        # Включаем like/dislike capabilities
        bus.media_state_changed.emit({
            "title": "Blue Horizon",
            "artist": "Artist",
            "source_app": "ru.yandex.desktop.music",
            "is_playing": True,
            "thumbnail_b64": thumb_b64,
            "position_ms": 30000,
            "duration_ms": 120000,
            "can_seek": True,
            "can_like": True,
            "like_state": "like",
        })
        for b in (card.btn_dislike, card.btn_like):
            assert b.graphicsEffect().opacity() == pytest.approx(1.0)
            assert b.isEnabled()
        assert card.btn_like._active is True

        card.btn_dislike.click()
        card.btn_prev.click()
        card.btn_play_pause.click()
        card.btn_next.click()
        card.btn_like.click()
        assert media_acts == ["dislike", "prev", "toggle_play", "next", "like"]

        # Интерактивный seek на progress_bar + event.accept()
        card.progress_bar.resize(300, 30)
        p_ev = QMouseEvent(QEvent.MouseButtonPress, QPointF(150, 15), QPointF(150, 15), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        card.progress_bar.mousePressEvent(p_ev)
        assert p_ev.isAccepted()
        r_ev = QMouseEvent(QEvent.MouseButtonRelease, QPointF(150, 15), QPointF(150, 15), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
        card.progress_bar.mouseReleaseEvent(r_ev)
        assert r_ev.isAccepted()
        assert len(seeks) == 1
        assert 55000 <= seeks[0] <= 65000

        # Нижний слайдер громкости: защита от джиттера при драге + media_session команды
        card.volume_slider.resize(220, 44)
        vp = QMouseEvent(QEvent.MouseButtonPress, QPointF(110, 22), QPointF(110, 22), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        card.volume_slider.mousePressEvent(vp)
        assert vp.isAccepted()
        assert card.volume_slider._is_dragging is True

        # Входящее обновление во время драга должно игнорироваться
        prev_level = card.volume_slider._level
        bus.media_session_volume_changed.emit(0.10, True)
        assert card.volume_slider._level == pytest.approx(prev_level)

        vr = QMouseEvent(QEvent.MouseButtonRelease, QPointF(110, 22), QPointF(110, 22), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
        card.volume_slider.mouseReleaseEvent(vr)
        assert vr.isAccepted()
        assert card.volume_slider._is_dragging is False

        card.btn_vol_mute.click()
        assert any(
            c.get("target") == "media_session" and c.get("command") == "toggle_mute"
            for c in audio_cmds
        )
        assert any(
            c.get("target") == "media_session" and c.get("command") == "set_volume"
            for c in audio_cmds
        )

        # cleanup останавливает таймер и анимацию
        view.cleanup()
        assert not card._progress_timer.isActive()
    finally:
        bus.media_seek_requested.disconnect(on_seek)
        bus.audio_command_requested.disconnect(on_audio)
        bus.media_action_requested.disconnect(on_media)
        view.cleanup()
