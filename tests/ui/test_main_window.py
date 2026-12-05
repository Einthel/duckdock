"""
Тестирование главного окна (MainWindow) и механизмов Спринтов 1 и 2.
"""
import pytest
from unittest.mock import patch, MagicMock
from PySide6.QtCore import Qt, QTimer
from core.config import AppConfig, TrackedAppConfig
from ui.main_window import MainWindow

@pytest.mark.unit
def test_main_window_initialization(qapp):
    config = AppConfig()
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)
    assert win is not None
    assert win.focus_guardian is not None
    assert win.mouse_barrier is not None
    assert hasattr(win, "touch_filter")
    assert hasattr(win, "process_watcher")
    win.close()

@pytest.mark.unit
def test_main_window_reposition_to_subscreen(qapp):
    config = AppConfig()
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)
    win.reposition_to_subscreen()
    
    # Должен установить ширину окна равной ширине экрана
    assert win.width() in (800, 1024, 1920, 2560)
    # Рабочая зона должна быть: ширина окна - ширина сайдбара (80)
    assert win.workspace.width() == win.width() - win.config.layout.sidebar_width
    win.close()

@pytest.mark.unit
def test_main_window_tab_switching_external_app(qapp):
    config = AppConfig(
        tracked_apps=[
            TrackedAppConfig(name="happ", process_name="happ.exe", tab_index=2, auto_tile=True)
        ]
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)

    with patch.object(win, "_tile_and_show_app") as mock_show, \
         patch.object(win, "_hide_app") as mock_hide:
        
        # Переключение на вкладку 2 (happ.exe)
        win._on_tab_changed(2)
        mock_show.assert_called_with("happ.exe")

        # Переключение на вкладку 0 (YouTube) -> happ.exe должен быть скрыт
        win._on_tab_changed(0)
        mock_hide.assert_called_with("happ.exe")

    win.close()

@pytest.mark.unit
def test_main_window_external_app_already_running(qapp):
    """
    Регрессионный тест: стороннее приложение уже запущено до старта DuckDock.
    ProcessWatcher при синхронном scan() в конструкторе не должен вызывать
    AttributeError: 'MainWindow' object has no attribute 'workspace'.
    """
    config = AppConfig(
        tracked_apps=[
            TrackedAppConfig(name="happ", process_name="happ.exe", tab_index=2, auto_tile=True)
        ]
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=77777), \
         patch("core.window_manager.WindowManager.strip_window_decorations", return_value=True), \
         patch("core.window_manager.WindowManager.is_window_valid", return_value=True), \
         patch("core.window_manager.WindowManager.hide_window", return_value=True):

        win = MainWindow(config)
        assert win is not None
        win.close()


@pytest.mark.unit
def test_main_window_mouse_barrier_uses_physical_dpi_pixels(qapp):
    """
    Регрессионный тест: при системном масштабировании Windows (напр. 125% -> 2048x1152 в Qt)
    MouseBarrier должен получать физические пиксели (2560x1440), а не логические QScreen.geometry().
    """
    from PySide6.QtCore import QRect

    mock_primary = MagicMock()
    mock_primary.geometry.return_value = QRect(0, 0, 2048, 1152)
    mock_primary.devicePixelRatio.return_value = 1.25

    config = AppConfig()
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None), \
         patch("core.mouse_barrier.MouseBarrier.get_physical_primary_rect", return_value=None), \
         patch("PySide6.QtGui.QGuiApplication.primaryScreen", return_value=mock_primary), \
         patch("PySide6.QtGui.QGuiApplication.screens", return_value=[mock_primary]):
        win = MainWindow(config)
        assert win.mouse_barrier.primary_rect == (0, 0, 2560, 1440)
        win.close()


@pytest.mark.unit
def test_main_window_reposition_does_not_reveal_app_on_home(qapp):
    """В режиме DuckMain при открытом HomeView/DashboardView reposition_to_subscreen не должен поднимать внешнее окно."""
    config = AppConfig(
        ui_shell_mode="duckmain",
        tracked_apps=[
            TrackedAppConfig(name="happ", process_name="happ.exe", tab_index=0, auto_tile=True)
        ],
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)

    win.workspace.setCurrentIndex(0)
    win._on_home_requested()
    assert win.workspace_host.currentWidget() is win.page_home

    with patch.object(win, "_tile_and_show_app") as mock_show:
        win.reposition_to_subscreen()
        mock_show.assert_not_called()

    win.close()


@pytest.mark.unit
def test_main_window_hide_all_tracked_apps_includes_home_only_apps(qapp):
    """_hide_all_tracked_apps скрывает также приложения с show_on_home=True и auto_tile=False."""
    config = AppConfig(
        ui_shell_mode="duckmain",
        tracked_apps=[
            TrackedAppConfig(
                name="Spotify",
                process_name="spotify.exe",
                tab_index=5,
                auto_tile=False,
                show_on_home=True,
            )
        ],
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)

    with patch.object(win, "_hide_app") as mock_hide:
        win._hide_all_tracked_apps()
        mock_hide.assert_called_with("spotify.exe")

    win.close()


@pytest.mark.unit
def test_main_window_duckmain_general_and_music_routing(qapp):
    """Проверка открытия 'general' (без MRU/смены хоста) и 'music' (page_music, MRU, refresh, cleanup)."""
    from core.event_bus import bus

    config = AppConfig(
        ui_shell_mode="duckmain",
        ui_theme="duckmain",
        tracked_apps=[
            TrackedAppConfig(name="Happ", process_name="happ.exe", tab_index=5, auto_tile=True)
        ],
    )
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)

    settings_calls = []
    refresh_hits = []
    def _on_settings(mid: str, ctx: dict) -> None:
        settings_calls.append((mid, ctx))
    def _on_refresh() -> None:
        refresh_hits.append(True)

    bus.open_settings_requested.connect(_on_settings)
    bus.media_refresh_requested.connect(_on_refresh)

    try:
        assert win.focusPolicy() == Qt.NoFocus
        assert win.page_music.focusPolicy() == Qt.NoFocus
        assert win.workspace_host.currentWidget() is win.page_home
        initial_mru = list(win.duckmain_dock._mru_apps)

        # 1. Клик по 'general' открывает настройки без добавления в MRU и без смены workspace_host
        bus.open_app_requested.emit("general")
        assert settings_calls == [("general", {})]
        assert win.workspace_host.currentWidget() is win.page_home
        assert "general" not in win.duckmain_dock._mru_apps
        assert list(win.duckmain_dock._mru_apps) == initial_mru

        # 2. Клик по 'music' скрывает затайленные окна, открывает page_music, обновляет MRU и эмитит refresh
        with patch.object(win, "_hide_all_tracked_apps") as mock_hide_all:
            bus.open_app_requested.emit("music")
            mock_hide_all.assert_called_once()
        assert win.workspace_host.currentWidget() is win.page_music
        assert "music" in win.duckmain_dock._mru_apps
        assert win.duckmain_dock._active_app_id == "music"
        assert len(refresh_hits) == 1

        # 3. Повторный клик по 'music' из MRU-слота идемпотентен
        mru_idx = win.duckmain_dock._slot_app_ids.index("music")
        with patch.object(win, "_hide_all_tracked_apps") as mock_hide_all:
            win.duckmain_dock._slot_buttons[mru_idx].click()
            mock_hide_all.assert_called_once()
        assert win.workspace_host.currentWidget() is win.page_music
        assert len(refresh_hits) == 2
    finally:
        bus.open_settings_requested.disconnect(_on_settings)
        bus.media_refresh_requested.disconnect(_on_refresh)
        win.close()
        assert win.page_music._is_cleaned_up is True


def test_main_window_app_config_updated_does_not_enable_dimmer_when_unchanged(qapp):
    """Регрессионный тест: применение настроек не включает диммер, если default_opacity не менялся."""
    cfg = AppConfig()
    cfg.dimmer.default_opacity = 0.65
    cfg.dimmer.night_mode_opacity = 0.5

    win = MainWindow(cfg)
    try:
        assert win.dimmer.opacity == 0.0

        # Применение настроек с тем же default_opacity не должно активировать диммер
        updated = cfg.model_copy(deep=True)
        updated.audio.panel_sound_volume = 55
        win._on_app_config_updated(updated.model_dump())
        assert win.dimmer.opacity == 0.0

        # Изменение default_opacity при выключенном диммере должно применяться
        changed_dimmer = updated.model_copy(deep=True)
        changed_dimmer.dimmer.default_opacity = 0.25
        win._on_app_config_updated(changed_dimmer.model_dump())
        assert win.dimmer.opacity == pytest.approx(0.25, abs=0.01)
    finally:
        win.close()
