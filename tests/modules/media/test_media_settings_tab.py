"""
Unit-тесты для MediaSettingsTab, WebProfileManager, AdBlockInterceptor и YouTubeView (Этап 5).
"""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QUrl

from core.event_bus import bus
from core.i18n import I18nManager
from modules.media.interceptor import AdBlockInterceptor
from modules.media.settings_tab import MediaOAuthDialog, MediaSettingsTab
from modules.media.view import YouTubeView
from modules.media.web_profile import DESKTOP_CHROME_UA, FIREFOX_UA, WebProfileManager
from modules.settings.config import AppConfig, MediaConfig, MediaServiceConfig, load_config


@pytest.mark.unit
def test_adblock_interceptor_toggle():
    """Проверка включения и отключения AdBlockInterceptor."""
    interceptor = AdBlockInterceptor()
    assert interceptor.enabled is True

    mock_info = MagicMock()
    mock_info.requestUrl.return_value = QUrl("https://static.doubleclick.net/ads.js")

    interceptor.set_enabled(False)
    assert interceptor.enabled is False
    interceptor.interceptRequest(mock_info)
    mock_info.block.assert_not_called()

    interceptor.set_enabled(True)
    interceptor.interceptRequest(mock_info)
    mock_info.block.assert_called_once_with(True)


@pytest.mark.unit
def test_web_profile_manager_settings_methods(qapp, tmp_path):
    """Проверка методов управления профилем WebProfileManager."""
    mgr = WebProfileManager(base_dir=tmp_path)
    mgr.profile = MagicMock()
    mgr.interceptor = AdBlockInterceptor()

    mgr.set_adblock_enabled(False)
    assert mgr.interceptor.enabled is False

    mgr.set_user_agent_mode("firefox")
    mgr.profile.setHttpUserAgent.assert_called_with(FIREFOX_UA)

    mgr.set_user_agent_mode("chrome")
    mgr.profile.setHttpUserAgent.assert_called_with(DESKTOP_CHROME_UA)

    mgr.clear_http_cache()
    mgr.profile.clearHttpCache.assert_called_once()

    mgr.clear_cookies()
    mgr.profile.cookieStore.return_value.deleteAllCookies.assert_called_once()

    mgr.reload_cookies()
    mgr.profile.cookieStore.return_value.loadAllCookies.assert_called()


@pytest.mark.unit
def test_youtube_view_reacts_to_media_config_updated(qapp):
    """Проверка горячего применения MediaConfig в WebAppView (YouTubeView) по bus.media_config_updated."""
    with patch("modules.media.view.HAS_WEBENGINE", False), patch(
        "modules.media.smtc_bridge.SmtcBridge.start"
    ):
        view = YouTubeView()
        try:
            payload = MediaConfig(
                adblock_enabled=False,
                zoom_factor=1.25,
                user_agent_mode="firefox",
                services=[
                    MediaServiceConfig(id="ytm", label="YTM", url="https://music.youtube.com", enabled=True),
                    MediaServiceConfig(id="hidden", label="Hidden", url="https://example.com", enabled=False),
                ],
            ).model_dump()
            bus.media_config_updated.emit(payload)
            assert view._media_config.zoom_factor == 1.25
            assert view._media_config.adblock_enabled is False
            assert view._media_config.user_agent_mode == "firefox"
        finally:
            view.cleanup()
            view.deleteLater()


@pytest.mark.unit
def test_media_oauth_dialog_headless(qapp):
    """Проверка ленивого диалога MediaOAuthDialog при HAS_WEBENGINE=False."""
    with patch("modules.media.settings_tab.HAS_WEBENGINE", False):
        dlg = MediaOAuthDialog("https://accounts.google.com")
        assert dlg.web_view is None
        assert dlg.lbl_fallback is not None
        dlg.close()


@pytest.mark.unit
def test_media_settings_tab_apply_discard_and_i18n(qapp, tmp_path):
    """Проверка MediaSettingsTab: dirty-state, apply_changes(), discard_changes() и i18n."""
    cfg_file = tmp_path / "config.json"
    cfg = AppConfig()
    tab = MediaSettingsTab(config=cfg, config_path=cfg_file)
    received = []
    def _on_cfg(payload):
        received.append(payload)

    bus.media_config_updated.connect(_on_cfg)

    try:
        assert tab.is_dirty() is False
        tab.edt_default_url.setText("https://www.twitch.tv")
        tab.sld_zoom.setValue(130)
        tab.chk_adblock.setChecked(False)
        assert tab.is_dirty() is True

        tab.apply_changes()
        assert tab.is_dirty() is False
        assert len(received) == 1
        assert received[0]["default_url"] == "https://www.twitch.tv"
        assert received[0]["zoom_factor"] == 1.3
        assert received[0]["adblock_enabled"] is False

        reloaded = load_config(cfg_file)
        assert reloaded.media.default_url == "https://www.twitch.tv"

        tab.edt_default_url.setText("https://example.com")
        assert tab.is_dirty() is True
        tab.discard_changes()
        assert tab.is_dirty() is False
        assert tab.edt_default_url.text() == "https://www.twitch.tv"

        mgr = I18nManager()
        mgr.set_language("en", emit_signal=False)
        tab.retranslate_ui()
        assert "Accounts" in tab.grp_accounts.title()
        mgr.set_language("ru", emit_signal=False)
        tab.retranslate_ui()
    finally:
        try:
            bus.media_config_updated.disconnect(_on_cfg)
        except Exception:
            pass
        tab.deleteLater()


@pytest.mark.unit
def test_adblock_interceptor_auth_header_on_google():
    """Проверка подмены User-Agent на шлюзах Google Auth."""
    interceptor = AdBlockInterceptor()
    mock_info = MagicMock()
    mock_info.requestUrl.return_value = QUrl("https://accounts.google.com/v3/signin")

    interceptor.interceptRequest(mock_info)
    mock_info.setHttpHeader.assert_called_once_with(b"User-Agent", FIREFOX_UA.encode("ascii"))


@pytest.mark.unit
def test_web_profile_real_qnetwork_cookie_and_tab_table(qapp, tmp_path):
    """Проверка обработки реальных QNetworkCookie и отображения в tbl_accounts."""
    from PySide6.QtNetwork import QNetworkCookie

    WebProfileManager.reset_instance()
    mgr = WebProfileManager.get_instance(base_dir=tmp_path)
    try:
        st_yt = mgr.get_account_status("youtube")
        assert st_yt["authenticated"] is False

        c_tw = QNetworkCookie(b"auth-token", b"tw_tok")
        c_tw.setDomain(".twitch.tv")
        mgr._on_cookie_added(c_tw)

        c_tw_login = QNetworkCookie(b"login", b"streamer_x")
        c_tw_login.setDomain(".twitch.tv")
        mgr._on_cookie_added(c_tw_login)

        c_gg = QNetworkCookie(b"SIDCC", b"secret_sidcc")
        c_gg.setDomain(".youtube.com")
        mgr._on_cookie_added(c_gg)
        mgr.set_account_name("youtube", "nexus@gmail.com")

        all_st = mgr.get_all_account_statuses()
        assert all_st["youtube"]["authenticated"] is True
        assert all_st["youtube"]["account"] == "nexus@gmail.com"
        assert all_st["twitch"]["authenticated"] is True
        assert all_st["twitch"]["account"] == "streamer_x"
        assert "yandex_music" not in all_st

        tab = MediaSettingsTab(config=AppConfig(), config_path=tmp_path / "cfg.json")
        try:
            I18nManager().set_language("ru", emit_signal=False)
            tab.retranslate_ui()
            assert tab.tbl_accounts.rowCount() == 2
            assert "Авторизован" in tab.tbl_accounts.item(0, 1).text()
            assert tab.tbl_accounts.item(0, 2).text() == "nexus@gmail.com"
            assert "1 cookies" in tab.tbl_accounts.item(0, 3).text()
            assert tab.tbl_accounts.item(1, 2).text() == "streamer_x"

            mgr._on_cookie_removed(c_tw)
            mgr._on_cookie_removed(c_tw_login)
            assert mgr.get_account_status("twitch")["authenticated"] is False

            mgr.clear_cookies()
            tab.refresh_account_statuses()
            assert "Не авторизован" in tab.tbl_accounts.item(0, 1).text()
            assert tab.tbl_accounts.item(0, 2).text() == "—"
        finally:
            tab.deleteLater()
    finally:
        WebProfileManager.reset_instance()


@pytest.mark.unit
def test_vk_video_auth_status_and_cookie_logging(qapp, tmp_path, capsys):
    """Анонимные cookies vkvideo.ru не считаются входом; auth-cookie vk.com авторизуют vk_video."""
    from PySide6.QtNetwork import QNetworkCookie

    WebProfileManager.reset_instance()
    mgr = WebProfileManager.get_instance(base_dir=tmp_path)
    try:
        anon_cookie = QNetworkCookie(b"remixlang", b"0")
        anon_cookie.setDomain(".vkvideo.ru")
        mgr._on_cookie_added(anon_cookie)

        st_anon = mgr.get_account_status("vk_video", service_url="https://vkvideo.ru/")
        assert st_anon["authenticated"] is False
        assert st_anon["cookie_count"] == 1

        auth_cookie = QNetworkCookie(b"remixsid", b"vk_session_token")
        auth_cookie.setDomain(".vk.com")
        mgr._on_cookie_added(auth_cookie)

        st_auth = mgr.get_account_status("vk_video", service_url="https://vkvideo.ru/")
        assert st_auth["authenticated"] is True
        assert st_auth["cookie_count"] == 2

        mgr._on_cookie_removed(auth_cookie)
        assert mgr.get_account_status("vk_video", service_url="https://vkvideo.ru/")["authenticated"] is False

        out = capsys.readouterr().out
        assert "cookieAdded: domain=vkvideo.ru name=remixlang" in out
        assert "cookieAdded: domain=vk.com name=remixsid" in out
        assert "cookieRemoved: domain=vk.com name=remixsid" in out
    finally:
        WebProfileManager.reset_instance()


@pytest.mark.unit
def test_media_oauth_dialog_idempotent_cleanup(qapp):
    """_cleanup_web_view должен быть идемпотентным и останавливать web_view при закрытии."""
    with patch("modules.media.settings_tab.HAS_WEBENGINE", False):
        dlg = MediaOAuthDialog("https://vkvideo.ru/", service_id="vk_video")
        mock_view = MagicMock()
        mock_page = MagicMock()
        dlg.web_view = mock_view
        dlg._oauth_page = mock_page

        dlg.close()
        dlg._cleanup_web_view()

        mock_view.stop.assert_called_once()
        mock_view.hide.assert_called_once()
        mock_page.deleteLater.assert_called_once()
        mock_view.deleteLater.assert_called_once()
        assert dlg.web_view is None
        assert dlg._oauth_page is None


@pytest.mark.unit
def test_handle_trusted_certificate_error_vk_and_isolation():
    """Overridable CA (-202) принимается только для доверенных VK/RU медиадоменов."""
    from modules.media.web_profile import handle_trusted_certificate_error

    class _FakeType:
        CertificateAuthorityInvalid = 1
        CertificateNameMismatch = 2

    def _make_err(url: str, err_type: int = 1, overridable: bool = True):
        err = MagicMock()
        err.Type = _FakeType
        err.isOverridable.return_value = overridable
        err.type.return_value = err_type
        err.url.return_value = QUrl(url)
        return err

    vk_err = _make_err("https://id.vk.com/auth")
    assert handle_trusted_certificate_error(vk_err) is True
    vk_err.acceptCertificate.assert_called_once()

    other_err = _make_err("https://evil.example.com/login")
    assert handle_trusted_certificate_error(other_err) is False
    other_err.acceptCertificate.assert_not_called()

    mismatch_err = _make_err("https://vkvideo.ru/", err_type=_FakeType.CertificateNameMismatch)
    assert handle_trusted_certificate_error(mismatch_err) is False
    mismatch_err.acceptCertificate.assert_not_called()

    non_overridable = _make_err("https://vk.com/", overridable=False)
    assert handle_trusted_certificate_error(non_overridable) is False
    non_overridable.acceptCertificate.assert_not_called()
