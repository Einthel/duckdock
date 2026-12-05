"""
Тесты Этапа 3 (WebMediaHub):
- Регистрация youtube, youtube_music, twitch в core/module_registry.py и фильтрация disabled_modules;
- Поле disabled_modules и миграция устаревших tab_index (5..6) у tracked_apps в core/config_schema.py;
- UI включения/отключения модулей в MediaSettingsTab, Anti Lost-Update, _config_path=None и GeneralSettingsTab.
"""
from unittest.mock import patch

import pytest

from core.config_schema import AppConfig, TrackedAppConfig, load_config, save_config
from core.event_bus import bus
from core.i18n import I18nManager
from core.module_registry import (
    HOME_MODULES,
    MODULES_BY_ID,
    SETTINGS_TAB_ORDER,
    SIDEBAR_MODULES,
    get_active_home_modules,
    get_active_sidebar_modules,
    get_settings_index,
    get_settings_module_id_for_sidebar_index,
    is_module_enabled,
)
from modules.media.settings_tab import MediaSettingsTab
from modules.settings.center.general_tab import GeneralSettingsTab


@pytest.mark.unit
def test_module_registry_web_media_split_and_helpers():
    """Проверка регистрации 3 медиа-модулей, сдвига индексов и хелперов фильтрации."""
    assert "media" not in [m.module_id for m in SIDEBAR_MODULES]
    assert "media" not in [m.module_id for m in HOME_MODULES]
    assert "media" in MODULES_BY_ID
    assert "music" in MODULES_BY_ID
    assert [m.module_id for m in SIDEBAR_MODULES] == [
        "youtube",
        "youtube_music",
        "twitch",
        "telemetry",
        "deck",
        "audio",
        "showcase",
    ]
    assert [m.sidebar_index for m in SIDEBAR_MODULES] == [0, 1, 2, 3, 4, 5, 6]

    assert MODULES_BY_ID["youtube"].icon_path == "resources/icons/apple/youtube.svg"
    assert MODULES_BY_ID["youtube_music"].icon_path == "resources/icons/apple/youtube_music.svg"
    assert MODULES_BY_ID["twitch"].icon_path == "resources/icons/apple/twitch.svg"

    media_settings_idx = SETTINGS_TAB_ORDER.index("media")
    for mod_id in ("youtube", "youtube_music", "twitch"):
        assert MODULES_BY_ID[mod_id].settings_tab_id == "media"
        assert MODULES_BY_ID[mod_id].show_on_home is True
        assert get_settings_index(mod_id) == media_settings_idx
    assert get_settings_module_id_for_sidebar_index(0) == "media"
    assert get_settings_module_id_for_sidebar_index(1) == "media"
    assert get_settings_module_id_for_sidebar_index(2) == "media"
    assert get_settings_module_id_for_sidebar_index(3) == "telemetry"
    assert get_settings_module_id_for_sidebar_index(6) == "general"

    assert is_module_enabled("twitch", None) is True
    assert is_module_enabled("twitch", ["twitch"]) is False
    assert is_module_enabled("youtube", ["twitch"]) is True

    active_sidebar = get_active_sidebar_modules(["youtube_music", "showcase"])
    assert [m.module_id for m in active_sidebar] == [
        "youtube",
        "twitch",
        "telemetry",
        "deck",
        "audio",
    ]

    active_home = get_active_home_modules(["youtube", "twitch"])
    active_home_ids = [m.module_id for m in active_home]
    assert "youtube" not in active_home_ids
    assert "twitch" not in active_home_ids
    assert "youtube_music" in active_home_ids
    assert len(HOME_MODULES) == 9


@pytest.mark.unit
def test_config_schema_disabled_modules_and_tracked_apps_migration():
    """Проверка обратной совместимости disabled_modules и миграции tab_index 5..6 -> +2."""
    legacy_json = """
    {
      "language": "ru",
      "tracked_apps": [
        {"name": "Hiddify", "process_name": "Hiddify.exe", "tab_index": 5},
        {"name": "WireGuard", "process_name": "wireguard.exe", "tab_index": 6},
        {"name": "Discord", "process_name": "Discord.exe", "tab_index": 7}
      ]
    }
    """
    cfg = AppConfig.model_validate_json(legacy_json)
    assert cfg.disabled_modules == []
    assert [a.tab_index for a in cfg.tracked_apps] == [7, 8, 9]

    # Повторная валидация уже мигрированного конфига идемпотентна
    cfg_reloaded = AppConfig.model_validate(cfg.model_dump())
    assert [a.tab_index for a in cfg_reloaded.tracked_apps] == [7, 8, 9]

    # Новый конфиг с tab_index >= 7 не сдвигается
    modern_cfg = AppConfig(
        disabled_modules=["twitch"],
        tracked_apps=[
            TrackedAppConfig(name="App1", process_name="app1.exe", tab_index=7),
            TrackedAppConfig(name="App2", process_name="app2.exe", tab_index=8),
        ],
    )
    assert modern_cfg.disabled_modules == ["twitch"]
    assert [a.tab_index for a in modern_cfg.tracked_apps] == [7, 8]


@pytest.mark.unit
def test_media_settings_tab_module_toggles_and_lost_update(qapp, tmp_path):
    """Проверка переключателей модулей, защиты от Lost-Update и сохранения при _config_path=None."""
    cfg_path = tmp_path / "config.json"
    initial = AppConfig(disabled_modules=["telemetry", "twitch"])
    assert save_config(initial, cfg_path) is True

    tab = MediaSettingsTab(config_path=cfg_path, secrets_path=tmp_path / "secrets.dpapi")
    app_events = []
    media_events = []
    bus.app_config_updated.connect(app_events.append)
    bus.media_config_updated.connect(media_events.append)
    try:
        I18nManager().set_language("ru", emit_signal=False)
        tab.retranslate_ui()
        assert tab._module_checks["youtube"].isChecked() is True
        assert tab._module_checks["youtube_music"].isChecked() is True
        assert tab._module_checks["twitch"].isChecked() is False
        assert tab.is_dirty() is False

        # Имитируем параллельное изменение другой вкладкой на диске (Anti Lost-Update)
        disk_cfg = load_config(cfg_path)
        disk_cfg.language = "en"
        assert save_config(disk_cfg, cfg_path) is True

        tab._module_checks["youtube_music"].setChecked(False)
        tab._module_checks["twitch"].setChecked(True)
        assert tab.is_dirty() is True

        assert tab.apply_changes() is True
        assert tab.is_dirty() is False

        saved = load_config(cfg_path)
        assert saved.language == "en"
        assert saved.disabled_modules == ["telemetry", "youtube_music"]
        assert len(app_events) == 1
        assert app_events[0]["disabled_modules"] == ["telemetry", "youtube_music"]
        assert len(media_events) == 1

        # Проверка discard_changes()
        tab._module_checks["youtube"].setChecked(False)
        tab.discard_changes()
        assert tab._module_checks["youtube"].isChecked() is True
        assert tab._module_checks["youtube_music"].isChecked() is False
        assert tab._module_checks["twitch"].isChecked() is True

        # Проверка сохранности disabled_modules при сохранении GeneralSettingsTab
        gen_tab = GeneralSettingsTab(config_path=cfg_path)
        try:
            assert gen_tab.apply_changes() is True
            after_gen = load_config(cfg_path)
            assert after_gen.disabled_modules == ["telemetry", "youtube_music"]
        finally:
            gen_tab.deleteLater()
    finally:
        for sig, fn in (
            (bus.app_config_updated, app_events.append),
            (bus.media_config_updated, media_events.append),
        ):
            try:
                sig.disconnect(fn)
            except Exception:
                pass
        tab.deleteLater()

    # Проверка production-ветки _config_path=None
    prod_cfg_path = tmp_path / "prod_config.json"
    save_config(AppConfig(disabled_modules=[]), prod_cfg_path)
    with patch("core.config_schema._resolve_config_path", return_value=prod_cfg_path):
        prod_tab = MediaSettingsTab(config_path=None, secrets_path=tmp_path / "secrets.dpapi")
        try:
            prod_tab._module_checks["twitch"].setChecked(False)
            assert prod_tab.apply_changes() is True
            assert load_config(prod_cfg_path).disabled_modules == ["twitch"]
        finally:
            prod_tab.deleteLater()


@pytest.mark.unit
def test_media_service_dialog_validation_and_custom_module_persistence(qapp, tmp_path):
    """MediaServiceDialog валидирует URL/ID, защищает от дубликатов и сохраняет web:<id> при _config_path=None."""
    from modules.media.settings_tab import MediaServiceDialog

    dlg = MediaServiceDialog(existing_ids={"ytm", "youtube"})
    try:
        # Пустой ввод не проходит валидацию
        with patch("modules.media.settings_tab.QMessageBox.warning") as mock_warn:
            dlg.edt_label.setText("")
            dlg.edt_id.setText("")
            dlg.edt_url.setText("")
            dlg._on_accept()
            assert mock_warn.called
            assert dlg.result() != MediaServiceDialog.Accepted

        # Дубликат ID не проходит валидацию
        with patch("modules.media.settings_tab.QMessageBox.warning") as mock_warn:
            dlg.edt_label.setText("YouTube")
            dlg.edt_id.setText("ytm")
            dlg.edt_url.setText("https://youtube.com")
            dlg._on_accept()
            assert mock_warn.called
            assert dlg.result() != MediaServiceDialog.Accepted

        # Некорректный URL без http(s) не проходит валидацию
        with patch("modules.media.settings_tab.QMessageBox.warning") as mock_warn:
            dlg.edt_label.setText("Netflix")
            dlg.edt_id.setText("netflix")
            dlg.edt_url.setText("ftp://netflix.com")
            dlg._on_accept()
            assert mock_warn.called
            assert dlg.result() != MediaServiceDialog.Accepted

        # Корректный ввод
        dlg.edt_label.setText("Netflix")
        dlg.edt_id.setText("netflix")
        dlg.edt_url.setText("https://www.netflix.com")
        dlg.edt_accent_color.setText("#e50914")
        dlg.chk_register_module.setChecked(True)
        dlg._on_accept()
        assert dlg.result() == MediaServiceDialog.Accepted
        svc = dlg.get_service()
        assert svc.id == "netflix"
        assert svc.register_as_module is True
        assert svc.accent_color == "#e50914"
    finally:
        dlg.deleteLater()

    # Сохранение пользовательского сервиса с _config_path=None без затирания других секций
    prod_cfg_path = tmp_path / "prod_custom_web.json"
    initial = AppConfig(language="en")
    initial.telemetry.poll_interval_ms = 2500
    save_config(initial, prod_cfg_path)

    with patch("core.config_schema._resolve_config_path", return_value=prod_cfg_path):
        tab = MediaSettingsTab(config_path=None, secrets_path=tmp_path / "secrets.dpapi")
        try:
            tab._append_service_row(svc)
            assert tab.apply_changes() is True
            reloaded = load_config(prod_cfg_path)
            assert reloaded.telemetry.poll_interval_ms == 2500
            assert any(s.id == "netflix" and s.register_as_module for s in reloaded.media.services)
        finally:
            tab.deleteLater()


@pytest.mark.integration
def test_main_window_dynamic_custom_web_modules_and_cleanup(qapp):
    """Динамические модули web:<id> создаются без коллизий с tracked_apps и корректно очищаются при удалении."""
    from core.config_schema import MediaConfig, MediaServiceConfig, TrackedAppConfig
    from ui.main_window import MainWindow

    cfg = AppConfig(
        ui_shell_mode="duckmain",
        media=MediaConfig(
            services=[
                MediaServiceConfig(
                    id="netflix",
                    label="Netflix",
                    url="https://www.netflix.com",
                    enabled=True,
                    register_as_module=True,
                    accent_color="#e50914",
                ),
            ]
        ),
        tracked_apps=[
            TrackedAppConfig(name="Spotify", process_name="spotify.exe", tab_index=7, auto_tile=True),
        ],
    )

    with (
        patch("core.window_manager.WindowManager.find_window_by_process_name", return_value=None),
        patch("modules.media.view.HAS_WEBENGINE", False),
        patch("modules.media.smtc_bridge.SmtcBridge.start"),
    ):
        win = MainWindow(cfg)
        try:
            assert "netflix" in win._custom_web_pages
            assert "web:netflix" in win._custom_web_tab_indices
            web_idx = win._custom_web_tab_indices["web:netflix"]
            assert web_idx >= 7
            assert web_idx != win._tracked_app_tab_indices.get("spotify.exe")
            assert "web:netflix" in win.page_home._tiles

            # Переход по open_app_requested("web:netflix")
            bus.open_app_requested.emit("web:netflix")
            assert win.workspace_host.currentWidget() is win.workspace
            assert win.workspace.currentIndex() == web_idx

            # Отключение web:netflix через app_config_updated вызывает cleanup() удалённой страницы
            netflix_page = win._custom_web_pages["netflix"]
            with patch.object(netflix_page, "cleanup", wraps=netflix_page.cleanup) as mock_cleanup:
                updated_cfg = AppConfig(
                    ui_shell_mode="duckmain",
                    disabled_modules=["web:netflix"],
                    media=cfg.media,
                    tracked_apps=cfg.tracked_apps,
                )
                bus.app_config_updated.emit(updated_cfg.model_dump())
                assert mock_cleanup.called
                assert "netflix" not in win._custom_web_pages
                assert "web:netflix" not in win._custom_web_tab_indices
        finally:
            win.close()
