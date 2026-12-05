"""
Тесты архитектурных контрактов Фазы 3 (Dependency Rule, Sibling Isolation, module_id registry).
"""
from unittest.mock import MagicMock, patch

import pytest

from core.event_bus import bus
from core.module_registry import (
    HOME_MODULES,
    SIDEBAR_MODULES,
    get_module_id_for_sidebar_index,
    get_settings_index,
    get_settings_module_id_for_sidebar_index,
)
from core.mouse_barrier import MouseBarrier
from modules.deck.executors import AudioExecutor
from modules.deck.models import AudioActionParams


@pytest.mark.unit
def test_mouse_barrier_get_cursor_pos():
    """MouseBarrier.get_cursor_pos() возвращает (int, int) или None без падения."""
    pos = MouseBarrier.get_cursor_pos()
    assert pos is None or (isinstance(pos, tuple) and len(pos) == 2 and all(isinstance(v, int) for v in pos))


@pytest.mark.unit
def test_module_registry_mapping_showcase_to_general():
    """Единый реестр module_id корректно маппит showcase -> general и peripherals по ID."""
    assert get_module_id_for_sidebar_index(4) == "deck"
    assert get_module_id_for_sidebar_index(6) == "showcase"
    assert get_settings_module_id_for_sidebar_index(6) == "general"
    assert get_settings_index("showcase") == get_settings_index("general")
    assert get_settings_index("peripherals") == 5


@pytest.mark.unit
def test_home_and_sidebar_module_registry_invariants():
    """HOME_MODULES содержит general и music с SVG icon_path, а SIDEBAR_MODULES сохраняет индексы 0..6."""
    assert [m.sidebar_index for m in SIDEBAR_MODULES] == [0, 1, 2, 3, 4, 5, 6]
    assert [m.module_id for m in SIDEBAR_MODULES] == [
        "youtube",
        "youtube_music",
        "twitch",
        "telemetry",
        "deck",
        "audio",
        "showcase",
    ]

    home_by_id = {m.module_id: m for m in HOME_MODULES}
    assert "general" in home_by_id
    assert "music" in home_by_id
    assert home_by_id["general"].icon_path and home_by_id["general"].icon_path.endswith(".svg")
    assert home_by_id["music"].icon_path and home_by_id["music"].icon_path.endswith(".svg")
    for mod in HOME_MODULES:
        if mod.icon_path:
            assert mod.icon_path.startswith("resources/icons/apple/")


@pytest.mark.gui
def test_audio_executor_decoupled_via_eventbus(qapp):
    """AudioExecutor без переданного audio_manager управляет звуком через bus.audio_command_requested."""
    from modules.audio.view import AudioMixerView

    with patch("modules.audio.view.AudioManager") as mock_cls:
        mock_mgr = mock_cls.return_value
        mock_mgr.get_master_volume.return_value = 0.5
        mock_mgr.is_master_muted.return_value = False
        mock_mgr.get_master_device_name.return_value = "Speakers"
        mock_mgr.get_sessions.return_value = []
        mock_mgr.toggle_mic_mute.return_value = True

        view = AudioMixerView()
        try:
            ok, _msg = AudioExecutor.execute(AudioActionParams(target="mic", command="toggle_mute"))
            assert ok is True
            mock_mgr.toggle_mic_mute.assert_called_once()
        finally:
            view.cleanup()
            view.close()


@pytest.mark.gui
def test_sidebar_opens_settings_by_module_id(qapp):
    """SidebarDock на вкладке Showcase (4) открывает SettingsCenterWindow на вкладке general."""
    from ui.sidebar import SidebarDock

    sidebar = SidebarDock()
    try:
        sidebar._on_tab_clicked(6)
        with patch("modules.settings.center.manager.SettingsCenterManager.open_settings") as mock_open:
            sidebar._open_settings_center()
            mock_open.assert_called_once_with(module_id="general")
    finally:
        sidebar.cleanup()
        sidebar.close()


@pytest.mark.gui
def test_extension_slots_create_peripherals_widgets_without_main_window_injection(qapp):
    """SensorsView и DeckView получают виджеты периферии через core.module_registry без инъекции из MainWindow."""
    import modules.peripherals  # noqa: F401
    from modules.deck.view import DeckView
    from modules.telemetry.view import SensorsView

    sensors = SensorsView(auto_start=False)
    deck = DeckView()
    try:
        assert sensors._peripherals_widget is not None
        assert deck._battery_strip is not None
    finally:
        sensors.cleanup()
        deck.cleanup()
        sensors.close()
        deck.close()
        bus.tab_changed  # keep reference active
