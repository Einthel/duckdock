"""
Тесты для HomeView (4x2 сетка сквирклов, свайп-пейджер, Live Badges, Dual-Theme)
и интеграции запуска/скрытия tracked_apps в MainWindow.
"""
from unittest.mock import patch

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QPushButton

from core.config import AppConfig, TrackedAppConfig
from core.event_bus import bus
from core.i18n import I18nManager
from core.theme import RADIUS_SQUIRCLE, TOUCH_MIN_SIZE
from ui.home_view import PAGE_SIZE, AppSquircleTile, HomeView
from ui.main_window import MainWindow


def _make_apps(count: int) -> list[TrackedAppConfig]:
    return [
        TrackedAppConfig(
            name=f"App{idx}",
            process_name=f"app{idx}.exe",
            tab_index=5 + idx,
            auto_tile=True,
            exe_path=f"C:/Apps/app{idx}.exe",
            show_on_home=True,
        )
        for idx in range(count)
    ]


@pytest.mark.unit
def test_home_view_invariants_and_squircle_geometry(qapp):
    cfg = AppConfig(
        ui_shell_mode="duckmain",
        ui_theme="duckmain",
        tracked_apps=_make_apps(2),
    )
    view = HomeView(config=cfg, theme_name="duckmain")
    try:
        assert view.focusPolicy() == Qt.NoFocus
        buttons = view.findChildren(QPushButton)
        assert len(buttons) == 11  # 9 HOME_MODULES + 2 tracked_apps
        for btn in buttons:
            assert btn.focusPolicy() == Qt.NoFocus
            assert btn.width() == 124
            assert btn.height() == 124
            assert btn.minimumWidth() >= TOUCH_MIN_SIZE
            assert btn.minimumHeight() >= TOUCH_MIN_SIZE
            qss = btn.styleSheet()
            assert f"border-radius: {RADIUS_SQUIRCLE}px" in qss
            assert ":hover" not in qss

        # Проверка Dual-Theme и retranslate_ui
        view.apply_theme("obsidian")
        assert view._theme_name == "obsidian"
        I18nManager().set_language("en")
        assert view._tiles["audio"].lbl_title.text() == "Audio Mixer"
        I18nManager().set_language("ru")
        assert view._tiles["audio"].lbl_title.text() == "Аудиомикшер"
    finally:
        view.cleanup()


@pytest.mark.unit
def test_home_view_pagination_swipe_and_live_badges(qapp):
    apps = _make_apps(5) + [
        TrackedAppConfig(
            name="HiddenApp",
            process_name="hidden.exe",
            tab_index=10,
            auto_tile=True,
            show_on_home=False,
        )
    ]
    cfg = AppConfig(ui_shell_mode="duckmain", ui_theme="obsidian", tracked_apps=apps)
    view = HomeView(config=cfg)

    dash_hits = []
    opened = []
    bus.dashboard_toggle_requested.connect(lambda: dash_hits.append(True))
    bus.open_app_requested.connect(opened.append)

    try:
        assert "app:hidden.exe" not in view._tiles
        # 9 HOME_MODULES + 5 visible tracked_apps = 14 -> 2 pages (PAGE_SIZE = 8)
        assert PAGE_SIZE == 8
        assert view.pager.count() == 2
        assert len(view._page_dots) == 2
        assert view.pager.currentIndex() == 0

        # Горизонтальный свайп влево (dx = -120) -> страница 1
        for etype, x in (
            (QEvent.MouseButtonPress, 400),
            (QEvent.MouseMove, 280),
            (QEvent.MouseButtonRelease, 280),
        ):
            ev = QMouseEvent(
                etype,
                QPointF(x, 200),
                QPointF(x, 200),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            qapp.sendEvent(view.pager, ev)
        assert view.pager.currentIndex() == 1
        assert view._page_dots[1].property("active") == "true"

        # Свайп вправо -> страница 0
        for etype, x in (
            (QEvent.MouseButtonPress, 200),
            (QEvent.MouseMove, 330),
            (QEvent.MouseButtonRelease, 330),
        ):
            ev = QMouseEvent(
                etype,
                QPointF(x, 200),
                QPointF(x, 200),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            qapp.sendEvent(view.pager, ev)
        assert view.pager.currentIndex() == 0

        # Свайп вправо на странице 0 -> сигнал перехода в Dashboard
        for etype, x in (
            (QEvent.MouseButtonPress, 200),
            (QEvent.MouseMove, 330),
            (QEvent.MouseButtonRelease, 330),
        ):
            ev = QMouseEvent(
                etype,
                QPointF(x, 200),
                QPointF(x, 200),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            qapp.sendEvent(view.pager, ev)
        assert len(dash_hits) == 1

        # Live Badges: числовые бейджи telemetry/audio очищены, media и showcase сохранены
        bus.sensors_updated.emit({"cpu_temp": 71.4})
        assert view._tiles["telemetry"].lbl_badge.text() == ""
        assert view._tiles["telemetry"].lbl_badge.isHidden()

        bus.master_volume_changed.emit(0.45, False)
        assert view._tiles["audio"].lbl_badge.text() == ""
        assert view._tiles["audio"].lbl_badge.isHidden()

        bus.master_volume_changed.emit(0.45, True)
        assert view._tiles["audio"].lbl_badge.text() == ""
        assert view._tiles["audio"].lbl_badge.isHidden()

        bus.media_state_changed.emit({"is_playing": True, "module_id": "youtube"})
        assert view._tiles["youtube"].lbl_badge.text() == "▶"

        bus.peripherals_updated.emit([{"name": "Mouse", "is_low_battery": True}])
        assert view._tiles["showcase"].lbl_badge.text() == "🔋1"

        # После retranslate_ui() бейджи telemetry/audio не возвращаются
        I18nManager().set_language("en")
        assert view._tiles["telemetry"].lbl_badge.text() == ""
        assert view._tiles["telemetry"].lbl_badge.isHidden()
        assert view._tiles["audio"].lbl_badge.text() == ""
        assert view._tiles["audio"].lbl_badge.isHidden()
        I18nManager().set_language("ru")

        # Клик по сквирклу открывает приложение
        tile: AppSquircleTile = view._tiles["app:app0.exe"]
        tile.btn_squircle.click()
        assert opened == ["app:app0.exe"]
    finally:
        bus.dashboard_toggle_requested.disconnect()
        bus.open_app_requested.disconnect()
        view.cleanup()


@pytest.mark.unit
def test_main_window_duckmain_home_launch_and_hide_tracked_apps(qapp):
    cfg = AppConfig(
        ui_shell_mode="duckmain",
        ui_theme="duckmain",
        tracked_apps=[
            TrackedAppConfig(
                name="Spotify",
                process_name="spotify.exe",
                tab_index=5,
                auto_tile=True,
                exe_path="C:/Apps/Spotify.exe",
                show_on_home=True,
            ),
            TrackedAppConfig(
                name="Happ",
                process_name="happ.exe",
                tab_index=6,
                auto_tile=True,
                show_on_home=True,
            ),
        ],
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(cfg)

    try:
        # В режиме DuckMain стартовый экран — HomeView
        assert win.workspace_host.currentWidget() is win.page_home

        # Запуск отсутствующего процесса с exe_path -> subprocess.Popen (tab_index 5,6 мигрируют в 7,8)
        with patch("ui.main_window.subprocess.Popen") as mock_popen:
            bus.open_app_requested.emit("app:spotify.exe")
            mock_popen.assert_called_once_with(["C:/Apps/Spotify.exe"])
            assert win.workspace_host.currentWidget() is win.workspace
            assert win.workspace.currentIndex() == 7

        # Возврат на Home скрывает все активные внешние окна
        with patch.object(win, "_hide_app") as mock_hide:
            bus.home_requested.emit()
            assert win.workspace_host.currentWidget() is win.page_home
            mock_hide.assert_any_call("spotify.exe")
            mock_hide.assert_any_call("happ.exe")

        # Запуск уже открытого окна -> _tile_and_show_app
        with (
            patch.object(win.window_manager, "get_cached_hwnd", return_value=12345),
            patch.object(win.window_manager, "is_window_valid", return_value=True),
            patch.object(win, "_tile_and_show_app") as mock_tile,
        ):
            bus.open_app_requested.emit("app:happ.exe")
            mock_tile.assert_called_with("happ.exe")
            assert win.workspace_host.currentWidget() is win.workspace
            assert win.workspace.currentIndex() == 8

        # Переход на Dashboard скрывает внешние окна
        with patch.object(win, "_hide_app") as mock_hide:
            bus.dashboard_toggle_requested.emit()
            assert win.workspace_host.currentWidget() is win.page_dashboard
            mock_hide.assert_any_call("happ.exe")
    finally:
        win.close()
        assert win.page_home._is_cleaned_up is True


@pytest.mark.unit
def test_home_view_hidden_modules_and_svg_icons(qapp):
    from core.module_registry import HOME_MODULES

    cfg_default = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
    view_default = HomeView(config=cfg_default, theme_name="duckmain")
    try:
        assert "general" in view_default._tiles
        assert "music" in view_default._tiles
        for mod in HOME_MODULES:
            tile = view_default._tiles[mod.module_id]
            if mod.icon_path:
                assert not tile.btn_squircle.icon().isNull(), f"{mod.module_id} должен иметь SVG QIcon"
    finally:
        view_default.cleanup()

    cfg_hidden = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
    cfg_hidden.duckmain.hidden_home_modules = ["telemetry", "audio"]
    view_hidden = HomeView(config=cfg_hidden, theme_name="duckmain")
    try:
        assert "telemetry" not in view_hidden._tiles
        assert "audio" not in view_hidden._tiles
        assert "general" in view_hidden._tiles
        assert "music" in view_hidden._tiles
        assert "youtube" in view_hidden._tiles
    finally:
        view_hidden.cleanup()


@pytest.mark.unit
def test_home_view_wallpaper_caching_and_fallback(qapp, tmp_path):
    from PySide6.QtGui import QColor, QImage

    cfg_path = tmp_path / "config.json"
    wp_dir = tmp_path / "wallpapers"
    wp_dir.mkdir()
    valid_wp = wp_dir / "bg.png"
    img = QImage(320, 200, QImage.Format_RGB32)
    img.fill(QColor("#1e3a8a"))
    assert img.save(str(valid_wp))

    corrupt_wp = wp_dir / "corrupt.png"
    corrupt_wp.write_bytes(b"not-a-valid-png")

    cfg = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
    cfg.duckmain.wallpaper_path = "wallpapers/bg.png"

    view = HomeView(config=cfg, theme_name="duckmain", config_path=cfg_path)
    try:
        view.resize(920, 600)
        view.show()
        qapp.processEvents()
        assert view._wallpaper_source_pixmap is not None
        assert not view._wallpaper_source_pixmap.isNull()
        assert view._wallpaper_scaled_pixmap is not None
        assert view._wallpaper_scaled_pixmap.size().width() == 920
        assert view._wallpaper_scaled_pixmap.size().height() == 600

        # Повторный resize пересчитывает scaled pixmap без сброса source
        src_pm = view._wallpaper_source_pixmap
        view.resize(1024, 520)
        qapp.processEvents()
        assert view._wallpaper_source_pixmap is src_pm
        assert view._wallpaper_scaled_pixmap is not None
        assert view._wallpaper_scaled_pixmap.size().width() == 1024
        assert view._wallpaper_scaled_pixmap.size().height() == 520
        assert not view.grab().isNull()

        # Fallback: отсутствующий файл
        cfg_missing = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
        cfg_missing.duckmain.wallpaper_path = "wallpapers/missing.png"
        view.set_config(cfg_missing)
        assert view._wallpaper_source_pixmap is None
        assert view._wallpaper_scaled_pixmap is None
        assert not view.grab().isNull()

        # Fallback: повреждённый файл
        cfg_corrupt = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
        cfg_corrupt.duckmain.wallpaper_path = "wallpapers/corrupt.png"
        view.set_config(cfg_corrupt)
        assert view._wallpaper_source_pixmap is None
        assert view._wallpaper_scaled_pixmap is None
        assert not view.grab().isNull()

        # Fallback: wallpaper_path = None
        cfg_none = AppConfig(ui_shell_mode="duckmain", ui_theme="duckmain")
        cfg_none.duckmain.wallpaper_path = None
        view.set_config(cfg_none)
        assert view._wallpaper_source_pixmap is None
        assert view._wallpaper_scaled_pixmap is None
        assert not view.grab().isNull()
    finally:
        view.cleanup()
