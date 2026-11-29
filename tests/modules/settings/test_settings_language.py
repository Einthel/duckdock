"""
Модульные тесты для переключения языка в GeneralSettingsTab и атомарного save_config().
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from core.config_schema import AppConfig, load_config, save_config
from core.event_bus import bus
from core.i18n import I18nManager, t
from modules.settings.center.general_tab import GeneralSettingsTab


@pytest.fixture(autouse=True)
def reset_i18n_state():
    """Сброс состояния синглтона I18nManager перед каждым тестом."""
    I18nManager._reset_instance()
    mgr = I18nManager()
    mgr.set_language("ru", emit_signal=False)
    yield
    I18nManager._reset_instance()


@pytest.mark.unit
def test_general_tab_language_combo_initial_state(qapp):
    """Проверка начального состояния селектора языка в GeneralSettingsTab."""
    tab_ru = GeneralSettingsTab(config=AppConfig(language="ru"))
    try:
        assert tab_ru.cmb_language.currentData() == "ru"
    finally:
        tab_ru.cleanup()

    tab_en = GeneralSettingsTab(config=AppConfig(language="en"))
    try:
        assert tab_en.cmb_language.currentData() == "en"
    finally:
        tab_en.cleanup()


@pytest.mark.unit
def test_language_switch_saves_config_and_emits_signal(qapp, tmp_path):
    """Переключение языка в GeneralSettingsTab сохраняет config.json и эмитит bus.language_changed."""
    config_file = tmp_path / "config.json"
    save_config(AppConfig(language="ru"), config_file)

    tab = GeneralSettingsTab(config=AppConfig(language="ru"), config_path=config_file)
    spy = MagicMock()
    bus.language_changed.connect(spy)
    try:
        en_idx = tab.cmb_language.findData("en")
        tab.cmb_language.setCurrentIndex(en_idx)
        assert tab.apply_changes() is True

        saved_data = json.loads(config_file.read_text(encoding="utf-8"))
        assert saved_data["language"] == "en"
        spy.assert_called_once_with("en")
        assert I18nManager().current_language == "en"
    finally:
        try:
            bus.language_changed.disconnect(spy)
        except Exception:
            pass
        tab.cleanup()


@pytest.mark.unit
def test_general_tab_retranslate_ui_updates_labels(qapp):
    """Смена языка через I18nManager обновляет локализованные метки GeneralSettingsTab."""
    tab = GeneralSettingsTab(config=AppConfig(language="ru"))
    try:
        ru_group_title = tab.grp_language.title()
        assert ru_group_title == t("settings.center.general.general_section")

        I18nManager().set_language("en", emit_signal=True)
        tab.retranslate_ui()
        en_group_title = tab.grp_language.title()
        assert en_group_title == t("settings.center.general.general_section")
        assert en_group_title != ru_group_title
    finally:
        tab.cleanup()


@pytest.mark.unit
def test_atomic_save_config(tmp_path):
    """Проверка атомарного сохранения save_config и очистки .tmp при ошибке записи."""
    nested_dir = tmp_path / "sub" / "config"
    target_file = nested_dir / "config.json"

    cfg = AppConfig(language="en")
    assert save_config(cfg, target_file) is True
    assert target_file.exists()
    assert load_config(target_file).language == "en"

    with patch("pathlib.Path.replace", side_effect=OSError("Simulated disk error")):
        fail_target = tmp_path / "fail_config.json"
        assert save_config(cfg, fail_target) is False
        assert not (tmp_path / "fail_config.json.tmp").exists()
