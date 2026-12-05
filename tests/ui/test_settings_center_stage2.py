"""Тесты Этапа 2 доработки Единого центра настроек (2.1–2.6)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QMessageBox, QSpinBox

from core.config_schema import AppConfig, MediaServiceConfig, PeripheralsConfig
from modules.audio.models import AudioDeviceInfo, AudioSessionInfo
from modules.audio.settings_tab import AudioSettingsTab
from modules.deck.editor.settings_tab import DeckSettingsTab
from modules.media.settings_tab import MediaSettingsTab
from modules.peripherals.models import PeripheralBatteryInfo
from modules.peripherals.settings_tab import PeripheralsSettingsTab
from modules.settings.center.general_tab import GeneralSettingsTab
from modules.telemetry.settings_tab import TelemetrySettingsTab


@pytest.mark.unit
def test_deck_settings_tab_audio_provider_and_dirty_sync(qapp, tmp_path):
    """2.1: DeckSettingsTab принимает audio_devices_provider / audio_manager и сбрасывает dirty при сохранении."""
    deck_cfg = tmp_path / "deck_config.json"
    tab = DeckSettingsTab(
        config_path=str(deck_cfg),
        audio_devices_provider=lambda: [("dev-1", "Headphones"), ("dev-2", "Speakers")],
    )
    try:
        assert tab.editor_widget._audio_devices == [
            ("dev-1", "Headphones"),
            ("dev-2", "Speakers"),
        ]
        dirty_events: list[bool] = []
        tab.dirty_changed.connect(dirty_events.append)
        assert tab.editor_widget.save_configuration() is True
        assert dirty_events[-1] is False
        assert tab.is_dirty() is False
    finally:
        tab.cleanup()
        tab.deleteLater()


@pytest.mark.unit
def test_audio_settings_tab_refresh_devices_and_session_picker(qapp, tmp_path):
    """2.2: AudioSettingsTab обновляет устройства с сохранением выбора и добавляет процессы из активных сессий."""
    cfg_file = tmp_path / "config.json"
    mgr = MagicMock()
    mgr.get_playback_devices.return_value = [
        AudioDeviceInfo(id="out-1", name="Speakers", is_default=True),
    ]
    mgr.get_default_playback_device_id.return_value = "out-1"
    mgr.get_capture_devices.return_value = [
        AudioDeviceInfo(id="mic-1", name="USB Mic", is_default=True),
    ]
    mgr.get_default_capture_device_id.return_value = "mic-1"
    mgr.get_mic_volume.return_value = 0.8
    mgr.is_mic_muted.return_value = False
    mgr.get_sessions.return_value = [
        AudioSessionInfo(pid=101, name="Spotify", process_name="Spotify.exe"),
    ]

    tab = AudioSettingsTab(audio_manager=mgr, config=AppConfig(), config_path=cfg_file)
    try:
        assert tab.cmb_active_sessions.count() == 1
        assert tab.cmb_active_sessions.itemData(0) == "Spotify.exe"

        tab.btn_add_session_process.click()
        assert tab.is_dirty() is True
        assert tab.lst_hidden_processes.count() == 1
        assert tab.lst_hidden_processes.item(0).text() == "Spotify.exe"

        # Имитируем подключение нового устройства при refresh_devices()
        mgr.get_playback_devices.return_value = [
            AudioDeviceInfo(id="out-1", name="Speakers", is_default=True),
            AudioDeviceInfo(id="out-2", name="Headset", is_default=False),
        ]
        tab.refresh_devices()
        assert tab.cmb_default_output.count() == 2
        assert tab.cmb_default_output.currentData() == "out-1"
        assert tab.is_dirty() is True
    finally:
        tab.cleanup()
        tab.deleteLater()


@pytest.mark.unit
def test_telemetry_settings_tab_spinboxes_validation_and_color(qapp, tmp_path):
    """2.3: TelemetrySettingsTab использует QSpinBox, валидирует warn < crit и хранит цвет/имя карточки."""
    cfg_file = tmp_path / "config.json"
    tab = TelemetrySettingsTab(config=AppConfig(), config_path=cfg_file)
    try:
        spn_warn = tab.tbl_cards.cellWidget(0, 2)
        spn_crit = tab.tbl_cards.cellWidget(0, 3)
        assert isinstance(spn_warn, QSpinBox)
        assert isinstance(spn_crit, QSpinBox)
        assert tab.tbl_cards.item(0, 0).data(Qt.UserRole) == "cpu"

        # Невалидный диапазон: warn >= crit -> apply_changes возвращает False
        spn_warn.setValue(90)
        spn_crit.setValue(80)
        with patch.object(QMessageBox, "warning") as warn_mock:
            assert tab.apply_changes() is False
            assert warn_mock.called

        # Валидный диапазон -> сохраняется
        spn_warn.setValue(70)
        spn_crit.setValue(90)
        assert tab.apply_changes() is True
    finally:
        tab.deleteLater()


@pytest.mark.unit
def test_general_settings_tab_dimmer_group_and_fill_from_screen(qapp, tmp_path):
    """2.4: GeneralSettingsTab выделяет grp_dimmer и заполняет геометрию из выбранного QScreen."""
    cfg_file = tmp_path / "config.json"
    tab = GeneralSettingsTab(config=AppConfig(), config_path=cfg_file)
    try:
        assert hasattr(tab, "grp_dimmer")
        assert tab.grp_dimmer is not tab.grp_language

        fake_screen = SimpleNamespace(geometry=lambda: QRect(2560, 0, 1024, 600))
        with patch("modules.settings.center.general_tab.QGuiApplication.screens", return_value=[fake_screen]):
            tab.cmb_screen_index.clear()
            tab.cmb_screen_index.addItem("[0] 1024x600", 0)
            tab.cmb_screen_index.setCurrentIndex(0)
            tab.btn_fill_from_screen.click()

        assert tab.spn_width.value() == 1024
        assert tab.spn_height.value() == 600
        assert tab.spn_fb_x.value() == 2560
        assert tab.spn_fb_y.value() == 0
        assert tab.spn_fb_w.value() == 1024
        assert tab.spn_fb_h.value() == 600
    finally:
        tab.deleteLater()


@pytest.mark.unit
def test_media_settings_tab_default_url_validation_and_reorder(qapp, tmp_path):
    """2.5: MediaSettingsTab выбирает default_url из сервисов, валидирует URL и меняет порядок сервисов."""
    cfg_file = tmp_path / "config.json"
    cfg = AppConfig()
    cfg.media.services = [
        MediaServiceConfig(id="yt", label="YouTube", url="https://music.youtube.com", enabled=True),
        MediaServiceConfig(id="tw", label="Twitch", url="https://www.twitch.tv", enabled=True),
    ]
    tab = MediaSettingsTab(config=cfg, config_path=cfg_file)
    try:
        assert tab.cmb_default_service.count() == 3
        tab.cmb_default_service.setCurrentIndex(2)
        assert tab.edt_default_url.text() == "https://www.twitch.tv"

        # Перемещение 2-й строки вверх
        tab.tbl_services.setCurrentCell(1, 0)
        tab.btn_move_service_up.click()
        assert tab.tbl_services.item(0, 0).text() == "tw"

        # Невалидная схема URL -> apply_changes возвращает False
        tab.edt_default_url.setText("ftp://invalid.local")
        with patch.object(QMessageBox, "warning") as warn_mock:
            assert tab.apply_changes() is False
            assert warn_mock.called
    finally:
        tab.deleteLater()


@pytest.mark.unit
def test_peripherals_settings_tab_battery_connection_and_offline_devices(qapp, tmp_path):
    """2.6: PeripheralsSettingsTab показывает заряд, тип подключения и оффлайн-устройства из конфига."""
    cfg_file = tmp_path / "config.json"
    cfg = AppConfig(
        peripherals=PeripheralsConfig(
            aliases={"offline-1": "Saved Mouse"},
            hidden_devices=["offline-1"],
        )
    )
    from core.config_schema import save_config

    save_config(cfg, cfg_file)
    tab = PeripheralsSettingsTab(config_path=cfg_file)
    try:
        tab.update_devices([
            PeripheralBatteryInfo(
                device_id="online-1",
                name="G Pro X",
                category="mouse",
                battery_percent=78,
                is_charging=False,
                is_connected=True,
                source="hid",
            )
        ])
        assert tab.tbl_devices.columnCount() == 6
        assert tab.tbl_devices.rowCount() == 2
        assert tab.tbl_devices.item(0, 0).text() == "G Pro X"
        assert tab.tbl_devices.item(0, 1).text() == "78%"
        assert tab.tbl_devices.item(0, 2).text() == "HID"

        # Вторая строка — оффлайн-устройство из конфига
        assert tab.tbl_devices.item(1, 0).text() == "Saved Mouse"
        assert tab.tbl_devices.item(1, 2).text() == "—"
    finally:
        tab.cleanup()
        tab.deleteLater()
