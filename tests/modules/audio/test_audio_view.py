"""
Тестирование графического интерфейса сенсорного аудиомикшера (modules.audio.view).
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QPointingDevice
from PySide6.QtWidgets import QApplication, QFileIconProvider

from core.config import AppConfig
from core.event_bus import bus
from core.i18n import I18nManager, tp
from modules.audio.models import AudioSessionInfo
from modules.audio.view import AudioMixerView, SessionCardWidget, TouchSlider
from ui.main_window import MainWindow


@pytest.mark.unit
def test_touch_slider_stealth_focus_and_jump(qapp):
    """
    Проверка инвариантов TouchSlider:
    1. Qt.NoFocus для предотвращения перехвата фокуса у полноэкранных игр.
    2. Мгновенный прыжок значения (Jump-to-touch) при клике в любую точку трека.
    """
    slider = TouchSlider(Qt.Horizontal)
    slider.resize(200, 40)
    slider.setRange(0, 100)
    slider.setValue(10)

    # 1. Проверка политики фокуса
    assert slider.focusPolicy() == Qt.NoFocus

    # 2. Эмуляция тача в середину слайдера (x = 100 при width = 200 -> ~50%)
    dev = QPointingDevice.primaryPointingDevice()
    ev = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(100, 20),
        QPointF(100, 20),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        dev,
    )
    slider.mousePressEvent(ev)
    assert 45 <= slider.value() <= 55


@pytest.mark.unit
def test_session_card_widget(qapp):
    """Проверка создания и обновления карточки сессии приложения."""
    session = AudioSessionInfo(
        pid=999,
        name="Telegram",
        process_name="telegram.exe",
        volume=0.6,
        is_muted=False,
    )
    mock_icon_provider = MagicMock()
    mock_icon_provider.icon.return_value = MagicMock(isNull=lambda: True)

    card = SessionCardWidget(session, mock_icon_provider)

    assert card.pid == 999
    assert card.lbl_name.text() == "Telegram"
    assert card.slider.value() == 60
    assert card.lbl_vol.text() == "60%"
    assert card.btn_mute.text() == "🔊"
    assert card.btn_mute.focusPolicy() == Qt.NoFocus
    assert card.slider.focusPolicy() == Qt.NoFocus

    # Обновление состояния (например, mute включен, громкость 80%)
    session_updated = AudioSessionInfo(
        pid=999,
        name="Telegram",
        process_name="telegram.exe",
        volume=0.8,
        is_muted=True,
    )
    card.update_state(session_updated)
    assert card.slider.value() == 80
    assert card.lbl_vol.text() == "80%"
    assert card.btn_mute.text() == "🔇"
    assert card.btn_mute.property("muted") == "true"


@pytest.mark.unit
def test_audio_mixer_view_integration(qapp):
    """Тест работы AudioMixerView: мастер-громкость, сессии и таймер."""
    mock_sessions = [
        AudioSessionInfo(pid=101, name="Game", process_name="game.exe", volume=0.5, is_muted=False),
        AudioSessionInfo(pid=102, name="Discord", process_name="discord.exe", volume=0.7, is_muted=True),
    ]

    with patch("modules.audio.service.AudioManager.get_master_volume", return_value=0.75), \
         patch("modules.audio.service.AudioManager.is_master_muted", return_value=False), \
         patch("modules.audio.service.AudioManager.get_sessions", return_value=mock_sessions), \
         patch("modules.audio.service.AudioManager.set_master_volume") as mock_set_master_vol, \
         patch("modules.audio.service.AudioManager.toggle_master_mute", return_value=True) as mock_toggle_mute:

        view = AudioMixerView()
        assert view is not None
        assert view.poll_timer.isActive()

        # Проверка мастер-громкости
        assert view.master_slider.value() == 75
        assert view.lbl_master_vol.text() == "75%"
        assert view.btn_master_mute.text() == "🔊 ЗВУК"

        # Проверка списка сессий
        assert len(view._session_cards) == 2
        assert 101 in view._session_cards
        assert 102 in view._session_cards

        # Проверка изменения мастер-громкости слайдером
        view.master_slider.setValue(90)
        mock_set_master_vol.assert_called_with(0.9)

        # Проверка нажатия Mute
        view.btn_master_mute.click()
        mock_toggle_mute.assert_called_once()
        assert view.btn_master_mute.text() == "🔇 MUTE"

        view.poll_timer.stop()


@pytest.mark.unit
def test_main_window_has_audio_mixer_tab(qapp):
    """Проверка, что вкладка 5 главного окна содержит AudioMixerView."""
    config = AppConfig()
    with patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None):
        win = MainWindow(config)

    # Проверяем, что на индексе 5 находится AudioMixerView
    audio_tab = win.workspace.widget(5)
    assert isinstance(audio_tab, AudioMixerView)
    assert hasattr(win, "page_audio")
    assert win.page_audio is audio_tab

    win.close()


@pytest.mark.unit
def test_audio_sessions_pluralization():
    """Валидация плюральных форм числа аудиосессий (RU и EN)."""
    mgr = I18nManager()
    try:
        # RU
        mgr.set_language("ru", emit_signal=False)
        assert tp("audio.sessions.count", count=1) == "1 активный процесс"
        assert tp("audio.sessions.count", count=2) == "2 активных процесса"
        assert tp("audio.sessions.count", count=4) == "4 активных процесса"
        assert tp("audio.sessions.count", count=5) == "5 активных процессов"
        assert tp("audio.sessions.count", count=11) == "11 активных процессов"
        assert tp("audio.sessions.count", count=21) == "21 активный процесс"
        assert tp("audio.sessions.count", count=24) == "24 активных процесса"

        # EN
        mgr.set_language("en", emit_signal=False)
        assert tp("audio.sessions.count", count=1) == "1 active process"
        assert tp("audio.sessions.count", count=2) == "2 active processes"
        assert tp("audio.sessions.count", count=5) == "5 active processes"
        assert tp("audio.sessions.count", count=21) == "21 active processes"
    finally:
        mgr.set_language("ru", emit_signal=False)


@pytest.mark.unit
def test_session_card_retranslate_ui(qapp):
    """Проверка локализации карточки системных звуков (pid=0)."""
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)

    session = AudioSessionInfo(
        pid=0,
        name="System",
        process_name="System",
        volume=0.8,
        is_muted=False,
    )
    icon_provider = QFileIconProvider()
    card = SessionCardWidget(session, icon_provider)

    try:
        assert card.lbl_sub.text() == "Системные звуки"

        # Переключение на английский
        mgr.set_language("en")
        card.retranslate_ui()
        assert card.lbl_sub.text() == "System Sounds"

        # Переключение обратно на русский
        mgr.set_language("ru")
        card.retranslate_ui()
        assert card.lbl_sub.text() == "Системные звуки"
    finally:
        mgr.set_language("ru", emit_signal=False)


@pytest.mark.unit
def test_audio_view_retranslate_ui(qapp):
    """Проверка динамического обновления текстов AudioMixerView без сброса слайдера."""
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)

    with patch("modules.audio.view.AudioManager") as MockManager:
        mock_instance = MockManager.return_value
        mock_instance.get_master_volume.return_value = 0.75
        mock_instance.is_master_muted.return_value = False
        mock_instance.get_master_device_name.return_value = "Наушники Realtek"
        mock_instance.get_sessions.return_value = [
            AudioSessionInfo(pid=0, name="System", process_name="System", volume=0.5, is_muted=False),
            AudioSessionInfo(pid=1234, name="Game", process_name="game.exe", volume=0.8, is_muted=False),
        ]

        view = AudioMixerView()
        try:
            assert view.lbl_title.text() == "WINDOWS CORE AUDIO MIXER"
            assert "ОБЩАЯ ГРОМКОСТЬ" in view.lbl_m_title.text()
            assert "ПРИЛОЖЕНИЯ И ПРОЦЕССЫ" in view.lbl_apps.text()
            assert "ЗВУК" in view.btn_master_mute.text()
            assert view.master_slider.value() == 75

            # Горячая смена языка на английский
            mgr.set_language("en")
            # TouchModuleView автоматически вызывает retranslate_ui()
            assert view.lbl_title.text() == "WINDOWS CORE AUDIO MIXER"
            assert "MASTER VOLUME" in view.lbl_m_title.text()
            assert "APPLICATIONS & PROCESSES" in view.lbl_apps.text()
            assert "AUDIO" in view.btn_master_mute.text()
            assert view.master_slider.value() == 75

            # Переключение обратно на русский
            mgr.set_language("ru")
            assert "ОБЩАЯ ГРОМКОСТЬ" in view.lbl_m_title.text()
            assert "ПРИЛОЖЕНИЯ И ПРОЦЕССЫ" in view.lbl_apps.text()
            assert "ЗВУК" in view.btn_master_mute.text()
            assert view.master_slider.value() == 75
        finally:
            mgr.set_language("ru", emit_signal=False)
            view.cleanup()
            view.deleteLater()


@pytest.mark.gui
def test_audio_view_filters_hidden_processes_on_config_update(qapp):
    """Проверка фильтрации hidden_process_names и quick_toggle_device_ids в AudioMixerView."""
    from modules.audio.models import AudioDeviceInfo
    from modules.audio.settings_tab import AudioSettingsTab
    from modules.settings.config import AppConfig

    with patch("modules.audio.view.AudioManager") as MockManager:
        mock_instance = MockManager.return_value
        mock_instance.get_master_volume.return_value = 0.8
        mock_instance.is_master_muted.return_value = False
        mock_instance.get_master_device_name.return_value = "Speakers"
        mock_instance.get_sessions.return_value = [
            AudioSessionInfo(pid=101, name="Discord", process_name="Discord.exe", volume=0.9, is_muted=False),
            AudioSessionInfo(pid=102, name="Game", process_name="game.exe", volume=0.7, is_muted=False),
        ]

        view = AudioMixerView()
        try:
            assert 101 in view._session_cards
            assert 102 in view._session_cards

            bus.audio_config_updated.emit({"hidden_process_names": ["Discord.exe"]})
            assert 101 not in view._session_cards
            assert 102 in view._session_cards
        finally:
            view.cleanup()
            view.deleteLater()

    # Проверка AudioSettingsTab с моками AudioManager
    mock_mgr = MagicMock()
    mock_mgr.get_playback_devices.return_value = [
        AudioDeviceInfo(id="{0.0.0.00000000}.{1}", name="Speakers", is_default=True),
        AudioDeviceInfo(id="{0.0.0.00000000}.{2}", name="Headphones", is_default=False),
    ]
    mock_mgr.get_default_playback_device_id.return_value = "{0.0.0.00000000}.{1}"
    mock_mgr.get_capture_devices.return_value = [
        AudioDeviceInfo(id="{0.0.1.00000000}.{m1}", name="Mic 1", is_default=True),
    ]
    mock_mgr.get_default_capture_device_id.return_value = "{0.0.1.00000000}.{m1}"
    mock_mgr.get_mic_volume.return_value = 0.75
    mock_mgr.is_mic_muted.return_value = False

    tab = AudioSettingsTab(audio_manager=mock_mgr, config=AppConfig())
    try:
        assert tab.cmb_default_output.count() == 2
        assert tab.cmb_default_mic.count() == 1
        assert tab.sld_mic_volume.value() == 75
        tab.edit_process_name.setText("Spotify.exe")
        tab._add_hidden_process()
        assert tab.is_dirty() is True
        assert tab.build_audio_config().hidden_process_names == ["Spotify.exe"]
    finally:
        tab.cleanup()
        tab.close()


@pytest.mark.unit
def test_audio_view_media_session_commands_and_fallback(qapp):
    """Проверка target='media_session': нечеткий матчинг source_app, команды и фоллбек на master."""
    mock_sessions = [
        AudioSessionInfo(
            pid=501,
            name="Yandex Music",
            process_name="Yandex Music.exe",
            volume=0.65,
            is_muted=False,
        ),
        AudioSessionInfo(
            pid=502,
            name="Spotify",
            process_name="Spotify.exe",
            volume=0.40,
            is_muted=True,
        ),
    ]

    emitted_vol: list[tuple[float, bool]] = []
    bus.media_session_volume_changed.connect(lambda v, m: emitted_vol.append((v, m)))

    with patch("modules.audio.view.AudioManager") as MockManager:
        mock_mgr = MockManager.return_value
        mock_mgr.get_master_volume.return_value = 0.85
        mock_mgr.is_master_muted.return_value = False
        mock_mgr.get_master_device_name.return_value = "Speakers"
        mock_mgr.get_sessions.return_value = mock_sessions
        mock_mgr.toggle_session_mute.return_value = True
        mock_mgr.toggle_master_mute.return_value = True

        view = AudioMixerView()
        try:
            # 1. get_volume с нечетким матчингом кириллицы ("Яндекс Музыка" -> "Yandex Music.exe")
            res1: dict = {}
            bus.audio_command_requested.emit(
                {"target": "media_session", "command": "get_volume", "source_app": "Яндекс Музыка", "result": res1}
            )
            assert res1["ok"] is True
            assert res1["fallback"] is False
            assert res1["percent"] == 65
            assert res1["is_muted"] is False
            assert emitted_vol[-1] == (0.65, False)

            # 2. set_volume без result (как от UI слайдера) для Spotify
            bus.audio_command_requested.emit(
                {"target": "media_session", "command": "set_volume", "source_app": "Spotify", "level": 0.5}
            )
            mock_mgr.set_session_volume.assert_called_once_with(502, 0.5)
            assert emitted_vol[-1] == (0.5, True)

            # 3. toggle_mute для найденной сессии
            res3: dict = {}
            bus.audio_command_requested.emit(
                {"target": "media_session", "command": "toggle_mute", "source_app": "Yandex.Music", "result": res3}
            )
            mock_mgr.toggle_session_mute.assert_called_once_with(501)
            assert res3["ok"] is True
            assert res3["fallback"] is False
            assert res3["is_muted"] is True

            # 4. Фоллбек на master, если сессия не найдена
            res4: dict = {}
            bus.audio_command_requested.emit(
                {"target": "media_session", "command": "set_volume", "source_app": "UnknownPlayer", "level": 0.3, "result": res4}
            )
            mock_mgr.set_master_volume.assert_called_once_with(0.3)
            assert res4["ok"] is True
            assert res4["fallback"] is True
            assert res4["percent"] == 30
            assert emitted_vol[-1] == (0.3, False)

            # 5. Матчинг AUMID/desktop source_app ("ru.yandex.desktop.music" -> "Yandex Music.exe")
            res5: dict = {}
            bus.audio_command_requested.emit(
                {"target": "media_session", "command": "get_volume", "source_app": "ru.yandex.desktop.music", "result": res5}
            )
            assert res5["ok"] is True
            assert res5["fallback"] is False
            assert res5["percent"] == 65
            assert res5["is_muted"] is False
        finally:
            view.cleanup()
            view.deleteLater()


@pytest.mark.gui
def test_audio_view_command_toggle_device_uses_quick_toggle_ids(qapp):
    """Регрессия: команда toggle_device без devices использует quick_toggle_device_ids в обе стороны."""
    from modules.audio.models import AudioDeviceInfo

    dev_head = AudioDeviceInfo(id="{head}", name="Headset Earphone (G435)", is_default=False)
    dev_spk = AudioDeviceInfo(id="{spk}", name="Динамики (Creative Stage SE)", is_default=True)
    dev_hdmi = AudioDeviceInfo(id="{hdmi}", name="Monitor HDMI", is_default=False)

    with patch("modules.audio.view.AudioManager") as MockManager:
        mock_mgr = MockManager.return_value
        mock_mgr.get_master_volume.return_value = 0.5
        mock_mgr.is_master_muted.return_value = False
        mock_mgr.get_master_device_name.return_value = dev_spk.name
        mock_mgr.get_sessions.return_value = []
        mock_mgr.get_playback_devices.return_value = [dev_head, dev_spk, dev_hdmi]
        mock_mgr.set_default_playback_device.return_value = True

        view = AudioMixerView()
        try:
            view._audio_config.quick_toggle_device_ids = [dev_head.id, dev_spk.id]

            # 1. Текущее устройство Динамики -> переключает на Наушники
            res1: dict = {}
            bus.audio_command_requested.emit(
                {"target": "device", "command": "toggle_device", "result": res1}
            )
            mock_mgr.set_default_playback_device.assert_called_with(dev_head.id)
            assert res1["ok"] is True
            assert res1["device_name"] == dev_head.name

            # 2. Текущее устройство Наушники -> переключает обратно на Динамики
            dev_head.is_default = True
            dev_spk.is_default = False
            res2: dict = {}
            bus.audio_command_requested.emit(
                {"target": "device", "command": "toggle_device", "result": res2}
            )
            mock_mgr.set_default_playback_device.assert_called_with(dev_spk.id)
            assert res2["ok"] is True
            assert res2["device_name"] == dev_spk.name
        finally:
            view.cleanup()
            view.deleteLater()
