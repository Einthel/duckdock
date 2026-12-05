"""
Вкладка 1 Единого центра настроек: Медиа и учётные записи (MediaSettingsTab).
Управление сервисами быстрого доступа, параметрами WebProfileManager и ленивой OAuth-авторизацией.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.secret_store import (
    YANDEX_MUSIC_TOKEN_KEY,
    delete_secret,
    has_secret,
    migrate_yandex_token_from_config,
    save_secret,
)
from core.theme import DARK_DIALOG_QSS
from core.window_theme import apply_immersive_dark_titlebar
from core.i18n import t
from modules.media.interceptor import DESKTOP_CHROME_UA, FIREFOX_UA
from modules.media.web_profile import WebProfileManager
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.config_schema import (
    AppConfig,
    MediaConfig,
    MediaServiceConfig,
    load_config,
    save_config,
)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import QWebEnginePage
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False


OAUTH_PRESETS = (
    ("youtube", "https://accounts.google.com/AccountChooser?continue=https%3A%2F%2Fmusic.youtube.com"),
    ("twitch", "https://www.twitch.tv/login"),
)


if HAS_WEBENGINE:
    class _OAuthWebPage(QWebEnginePage):
        """Страница OAuth-диалога, удерживающая popups внутри окна авторизации."""

        def createWindow(self, _type):
            return self


class MediaOAuthDialog(QDialog):
    """
    Ленивое диалоговое окно авторизации на общем профиле WebProfileManager.
    Переключает User-Agent на Firefox для обхода блокировки Google Auth и
    уничтожается через deleteLater() при закрытии.
    """

    def __init__(
        self,
        target_url: str,
        service_id: str = "youtube",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setMinimumSize(860, 640)
        self.setWindowTitle(t("settings.center.media.oauth_dialog_title"))
        self.setStyleSheet(DARK_DIALOG_QSS)
        apply_immersive_dark_titlebar(self)
        self._service_id = service_id
        self._prev_ua: Optional[str] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.web_view = None
        self.lbl_fallback: Optional[QLabel] = None

        if HAS_WEBENGINE:
            self.web_view = QWebEngineView(self)
            profile = WebProfileManager.get_instance().get_profile()
            if profile is not None:
                self._prev_ua = profile.httpUserAgent()
                if self._is_google_auth_url(target_url):
                    profile.setHttpUserAgent(FIREFOX_UA)
                page = _OAuthWebPage(profile, self.web_view)
                self.web_view.setPage(page)
            self.web_view.urlChanged.connect(self._on_url_changed)
            self.web_view.loadFinished.connect(self._on_load_finished)
            self.web_view.setUrl(QUrl(target_url))
            layout.addWidget(self.web_view, 1)
        else:
            self.lbl_fallback = QLabel(t("settings.center.media.oauth_unavailable"), self)
            self.lbl_fallback.setAlignment(Qt.AlignCenter)
            self.lbl_fallback.setWordWrap(True)
            layout.addWidget(self.lbl_fallback, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_close = QPushButton(t("settings.center.media.oauth_close"), self)
        self.btn_close.clicked.connect(self.accept)
        btn_row.addWidget(self.btn_close)
        layout.addLayout(btn_row)
        self.finished.connect(self._cleanup_web_view)

    @staticmethod
    def _is_google_auth_url(url: str) -> bool:
        lower = (url or "").lower()
        return any(
            dom in lower
            for dom in ("accounts.google.", "accounts.youtube.", "signin.google.", "myaccount.google.")
        )

    def _on_url_changed(self, qurl: QUrl) -> None:
        url_str = qurl.toString()
        print(f"[MediaAuth] OAuthDialog.urlChanged -> {url_str}", flush=True)
        profile = WebProfileManager.get_instance().get_profile()
        if profile is None:
            return
        if self._is_google_auth_url(url_str):
            profile.setHttpUserAgent(FIREFOX_UA)
        else:
            profile.setHttpUserAgent(self._prev_ua or DESKTOP_CHROME_UA)

    def _on_load_finished(self, ok: bool) -> None:
        cur_url = self.web_view.url().toString() if self.web_view is not None else ""
        print(f"[MediaAuth] OAuthDialog.loadFinished(ok={ok}) url={cur_url}", flush=True)
        WebProfileManager.get_instance().reload_cookies()
        if not ok or self.web_view is None or self.web_view.page() is None:
            return
        js_extract = """
        (function() {
            try {
                const emailEl = document.querySelector('[data-email], [data-identifier]');
                if (emailEl) {
                    return emailEl.getAttribute('data-email') || emailEl.getAttribute('data-identifier') || '';
                }
                const avatar = document.querySelector('a[aria-label*="@"], button[aria-label*="@"]');
                if (avatar) {
                    const m = (avatar.getAttribute('aria-label') || '').match(/[\\w.+-]+@[\\w.-]+\\.[a-zA-Z]{2,}/);
                    if (m) return m[0];
                }
                const txt = (document.body && document.body.innerText) || '';
                const m = txt.match(/[\\w.+-]+@(?:gmail|googlemail)\\.com/);
                return m ? m[0] : '';
            } catch (e) {
                return '';
            }
        })();
        """
        self.web_view.page().runJavaScript(js_extract, 0, self._on_account_extracted)

    def _on_account_extracted(self, result) -> None:
        print(f"[MediaAuth] OAuthDialog._on_account_extracted -> {result!r}", flush=True)
        if isinstance(result, str) and result.strip():
            WebProfileManager.get_instance().set_account_name(self._service_id, result.strip())

    def _cleanup_web_view(self, *_args) -> None:
        profile = WebProfileManager.get_instance().get_profile()
        if profile is not None and self._prev_ua:
            profile.setHttpUserAgent(self._prev_ua)
        if self.web_view is not None:
            self.web_view.deleteLater()
            self.web_view = None

    def closeEvent(self, event) -> None:
        self._cleanup_web_view()
        self.deleteLater()
        super().closeEvent(event)


class MediaSettingsTab(BaseSettingsTab):
    """
    Вкладка 1: Медиа-сервисы, авторизация в аккаунтах и настройки WebEngine.
    """

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        config_path: Optional[Path | str] = None,
        secrets_path: Optional[Path | str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._config_path = config_path
        self._secrets_path = secrets_path
        self._config = config if config is not None else load_config(config_path)
        self._dirty: bool = False
        self._is_loading: bool = False

        self._init_ui()
        self._load_from_config(self._config.media)
        self.retranslate_ui()
        self.refresh_account_statuses()
        QTimer.singleShot(300, self.refresh_account_statuses)

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        root.addWidget(scroll)

        container = QWidget(scroll)
        scroll.setWidget(container)
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(14)

        # 1. Секция учётных записей (статус авторизации + ленивый OAuth)
        self.grp_accounts = QGroupBox(container)
        acc_vbox = QVBoxLayout(self.grp_accounts)

        self.tbl_accounts = QTableWidget(2, 4, self.grp_accounts)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_accounts.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_accounts.setSelectionMode(QTableWidget.NoSelection)
        self.tbl_accounts.setFixedHeight(104)
        acc_vbox.addWidget(self.tbl_accounts)

        oauth_btns_row = QHBoxLayout()
        self.btn_login_yt = QPushButton(self.grp_accounts)
        self.btn_login_yt.setProperty("class", "center-action-btn")
        self.btn_login_yt.clicked.connect(lambda: self.open_oauth_dialog(OAUTH_PRESETS[0][1], "youtube"))

        self.btn_login_twitch = QPushButton(self.grp_accounts)
        self.btn_login_twitch.setProperty("class", "center-action-btn")
        self.btn_login_twitch.clicked.connect(lambda: self.open_oauth_dialog(OAUTH_PRESETS[1][1], "twitch"))

        self.btn_refresh_accounts = QPushButton(self.grp_accounts)
        self.btn_refresh_accounts.setProperty("class", "center-action-btn")
        self.btn_refresh_accounts.clicked.connect(self.refresh_account_statuses)

        oauth_btns_row.addWidget(self.btn_login_yt)
        oauth_btns_row.addWidget(self.btn_login_twitch)
        oauth_btns_row.addStretch(1)
        oauth_btns_row.addWidget(self.btn_refresh_accounts)
        acc_vbox.addLayout(oauth_btns_row)

        custom_row = QHBoxLayout()
        self.edt_custom_auth_url = QLineEdit(self.grp_accounts)
        self.btn_login_custom = QPushButton(self.grp_accounts)
        self.btn_login_custom.setProperty("class", "center-action-btn")
        self.btn_login_custom.clicked.connect(self._on_open_custom_oauth)
        custom_row.addWidget(self.edt_custom_auth_url, 1)
        custom_row.addWidget(self.btn_login_custom)
        acc_vbox.addLayout(custom_row)

        storage_row = QHBoxLayout()
        self.btn_clear_cache = QPushButton(self.grp_accounts)
        self.btn_clear_cache.setProperty("class", "center-action-btn")
        self.btn_clear_cache.clicked.connect(self._on_clear_cache)

        self.btn_clear_cookies = QPushButton(self.grp_accounts)
        self.btn_clear_cookies.setProperty("class", "center-action-btn")
        self.btn_clear_cookies.clicked.connect(self._on_clear_cookies)

        self.lbl_storage_status = QLabel("", self.grp_accounts)
        storage_row.addWidget(self.btn_clear_cache)
        storage_row.addWidget(self.btn_clear_cookies)
        storage_row.addWidget(self.lbl_storage_status, 1)
        acc_vbox.addLayout(storage_row)
        main_layout.addWidget(self.grp_accounts)

        # 2. Секция параметров браузера / WebEngine
        self.grp_browser = QGroupBox(container)
        browser_form = QFormLayout(self.grp_browser)

        self.lbl_default_url = QLabel(self.grp_browser)
        default_url_row = QHBoxLayout()
        default_url_row.setSpacing(8)
        self.cmb_default_service = QComboBox(self.grp_browser)
        self.cmb_default_service.setMinimumWidth(160)
        self.cmb_default_service.currentIndexChanged.connect(self._on_default_service_selected)
        self.edt_default_url = QLineEdit(self.grp_browser)
        self.edt_default_url.textChanged.connect(self._mark_dirty)
        default_url_row.addWidget(self.cmb_default_service)
        default_url_row.addWidget(self.edt_default_url, 1)
        browser_form.addRow(self.lbl_default_url, default_url_row)

        self.lbl_user_agent = QLabel(self.grp_browser)
        self.cmb_user_agent = QComboBox(self.grp_browser)
        self.cmb_user_agent.addItem("Chrome Desktop", "chrome")
        self.cmb_user_agent.addItem("Firefox Desktop", "firefox")
        self.cmb_user_agent.currentIndexChanged.connect(self._mark_dirty)
        browser_form.addRow(self.lbl_user_agent, self.cmb_user_agent)

        self.lbl_zoom = QLabel(self.grp_browser)
        zoom_row = QHBoxLayout()
        self.sld_zoom = QSlider(Qt.Horizontal, self.grp_browser)
        self.sld_zoom.setRange(50, 200)
        self.sld_zoom.valueChanged.connect(self._on_zoom_changed)
        self.lbl_zoom_val = QLabel("100%", self.grp_browser)
        self.lbl_zoom_val.setMinimumWidth(48)
        zoom_row.addWidget(self.sld_zoom, 1)
        zoom_row.addWidget(self.lbl_zoom_val)
        browser_form.addRow(self.lbl_zoom, zoom_row)

        self.chk_adblock = QCheckBox(self.grp_browser)
        self.chk_adblock.stateChanged.connect(self._mark_dirty)
        browser_form.addRow("", self.chk_adblock)
        main_layout.addWidget(self.grp_browser)

        # 3. Менеджер сервисов быстрого перехода
        self.grp_services = QGroupBox(container)
        svc_vbox = QVBoxLayout(self.grp_services)

        self.tbl_services = QTableWidget(0, 4, self.grp_services)
        self.tbl_services.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_services.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_services.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_services.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_services.setMinimumHeight(140)
        self.tbl_services.itemChanged.connect(self._on_service_item_changed)
        svc_vbox.addWidget(self.tbl_services)

        svc_ctrl_row = QHBoxLayout()
        self.btn_add_service = QPushButton(self.grp_services)
        self.btn_add_service.setProperty("class", "center-action-btn")
        self.btn_add_service.clicked.connect(self._on_add_service)

        self.btn_remove_service = QPushButton(self.grp_services)
        self.btn_remove_service.setProperty("class", "center-action-btn")
        self.btn_remove_service.clicked.connect(self._on_remove_service)

        self.btn_move_service_up = QPushButton(self.grp_services)
        self.btn_move_service_up.setProperty("class", "center-action-btn")
        self.btn_move_service_up.clicked.connect(lambda: self._move_service_row(-1))

        self.btn_move_service_down = QPushButton(self.grp_services)
        self.btn_move_service_down.setProperty("class", "center-action-btn")
        self.btn_move_service_down.clicked.connect(lambda: self._move_service_row(1))

        svc_ctrl_row.addWidget(self.btn_add_service)
        svc_ctrl_row.addWidget(self.btn_remove_service)
        svc_ctrl_row.addWidget(self.btn_move_service_up)
        svc_ctrl_row.addWidget(self.btn_move_service_down)
        svc_ctrl_row.addStretch(1)
        svc_vbox.addLayout(svc_ctrl_row)
        main_layout.addWidget(self.grp_services)

        # 4. Интеграция с Яндекс.Музыкой (write-only OAuth-токен в Windows DPAPI)
        self.grp_yandex = QGroupBox(container)
        ym_vbox = QVBoxLayout(self.grp_yandex)

        ym_status_row = QHBoxLayout()
        self.lbl_yandex_status = QLabel(self.grp_yandex)
        self.lbl_yandex_status.setObjectName("settings_status_label")
        self.btn_delete_yandex_token = QPushButton(self.grp_yandex)
        self.btn_delete_yandex_token.setProperty("class", "center-action-btn")
        self.btn_delete_yandex_token.clicked.connect(self._on_delete_yandex_token)
        ym_status_row.addWidget(self.lbl_yandex_status, 1)
        ym_status_row.addWidget(self.btn_delete_yandex_token)
        ym_vbox.addLayout(ym_status_row)

        ym_row = QHBoxLayout()
        self.lbl_yandex_token = QLabel(self.grp_yandex)
        self.edt_yandex_token = QLineEdit(self.grp_yandex)
        self.edt_yandex_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.edt_yandex_token.textChanged.connect(self._mark_dirty)

        ym_row.addWidget(self.lbl_yandex_token)
        ym_row.addWidget(self.edt_yandex_token, 1)
        ym_vbox.addLayout(ym_row)

        self.lbl_yandex_hint = QLabel(self.grp_yandex)
        self.lbl_yandex_hint.setWordWrap(True)
        ym_vbox.addWidget(self.lbl_yandex_hint)
        main_layout.addWidget(self.grp_yandex)

        main_layout.addStretch(1)
        disable_wheel_on_inputs(container)

    def _load_from_config(self, cfg: MediaConfig) -> None:
        self._is_loading = True
        try:
            self.edt_default_url.setText(cfg.default_url)
            idx = self.cmb_user_agent.findData(cfg.user_agent_mode)
            if idx >= 0:
                self.cmb_user_agent.setCurrentIndex(idx)
            self.sld_zoom.setValue(int(round(cfg.zoom_factor * 100)))
            self.lbl_zoom_val.setText(f"{self.sld_zoom.value()}%")
            self.chk_adblock.setChecked(cfg.adblock_enabled)
            self.edt_yandex_token.clear()
            if (cfg.yandex_music_token or "").strip():
                migrate_yandex_token_from_config(self._config_path, self._secrets_path)
            self._refresh_yandex_token_status()

            self.tbl_services.setRowCount(0)
            for svc in cfg.services:
                self._append_service_row(svc)
            self._refresh_default_service_combo()
        finally:
            self._is_loading = False
        self._set_dirty(False)

    def _append_service_row(self, svc: MediaServiceConfig) -> None:
        row = self.tbl_services.rowCount()
        self.tbl_services.insertRow(row)

        id_item = QTableWidgetItem(svc.id)
        label_item = QTableWidgetItem(svc.label)
        url_item = QTableWidgetItem(svc.url)
        enabled_item = QTableWidgetItem()
        enabled_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        enabled_item.setCheckState(Qt.Checked if svc.enabled else Qt.Unchecked)

        self.tbl_services.setItem(row, 0, id_item)
        self.tbl_services.setItem(row, 1, label_item)
        self.tbl_services.setItem(row, 2, url_item)
        self.tbl_services.setItem(row, 3, enabled_item)

    def _collect_services(self) -> List[MediaServiceConfig]:
        services: List[MediaServiceConfig] = []
        for row in range(self.tbl_services.rowCount()):
            svc_id = self.tbl_services.item(row, 0).text().strip() if self.tbl_services.item(row, 0) else ""
            label = self.tbl_services.item(row, 1).text().strip() if self.tbl_services.item(row, 1) else ""
            url = self.tbl_services.item(row, 2).text().strip() if self.tbl_services.item(row, 2) else ""
            enabled_item = self.tbl_services.item(row, 3)
            enabled = enabled_item.checkState() == Qt.Checked if enabled_item else True
            if svc_id and label and url:
                services.append(MediaServiceConfig(id=svc_id, label=label, url=url, enabled=enabled))
        return services

    def open_oauth_dialog(self, url: str, service_id: str = "youtube") -> MediaOAuthDialog:
        """Открывает ленивый диалог авторизации на общем WebProfileManager."""
        print(f"[MediaAuth] Click: open_oauth_dialog service={service_id} url={url}", flush=True)
        dlg = MediaOAuthDialog(url, service_id=service_id, parent=self)
        dlg.exec()
        print(f"[MediaAuth] OAuthDialog closed for service={service_id}, refreshing statuses...", flush=True)
        self.refresh_account_statuses()
        bus.media_auth_updated.emit()
        return dlg

    def refresh_account_statuses(self) -> None:
        """Запрашивает выгрузку cookies и обновляет таблицу состояний авторизации."""
        print("[MediaAuth] MediaSettingsTab.refresh_account_statuses() called", flush=True)
        WebProfileManager.get_instance().reload_cookies()
        self._render_account_table()
        QTimer.singleShot(250, self._render_account_table)

    def _render_account_table(self) -> None:
        """Отрисовывает таблицу состояний авторизации и имён аккаунтов."""
        statuses = WebProfileManager.get_instance().get_all_account_statuses()
        print(f"[MediaAuth] _render_account_table statuses={statuses}", flush=True)
        rows = (
            ("youtube", t("settings.center.media.svc_youtube")),
            ("twitch", t("settings.center.media.svc_twitch")),
        )
        for row_idx, (svc_id, svc_label) in enumerate(rows):
            info = statuses.get(svc_id, {})
            is_auth = bool(info.get("authenticated"))
            account = str(info.get("account") or "")
            cookie_count = int(info.get("cookie_count") or 0)

            svc_item = QTableWidgetItem(svc_label)
            state_item = QTableWidgetItem(
                t("settings.center.media.auth_yes")
                if is_auth
                else t("settings.center.media.auth_no")
            )
            state_item.setForeground(QColor("#4ade80" if is_auth else "#94a3b8"))

            if is_auth:
                acc_text = account or t("settings.center.media.account_session")
                if cookie_count > 0:
                    status_text = t("settings.center.media.session_active", count=cookie_count)
                else:
                    status_text = t("settings.center.media.session_saved")
            else:
                acc_text = "—"
                status_text = t("settings.center.media.session_required")

            acc_item = QTableWidgetItem(acc_text)
            status_item = QTableWidgetItem(status_text)
            status_item.setForeground(QColor("#38bdf8" if is_auth else "#64748b"))

            self.tbl_accounts.setItem(row_idx, 0, svc_item)
            self.tbl_accounts.setItem(row_idx, 1, state_item)
            self.tbl_accounts.setItem(row_idx, 2, acc_item)
            self.tbl_accounts.setItem(row_idx, 3, status_item)

    def _on_open_custom_oauth(self) -> None:
        url = self.edt_custom_auth_url.text().strip()
        if url:
            self.open_oauth_dialog(url)

    def _on_clear_cache(self) -> None:
        WebProfileManager.get_instance().clear_http_cache()
        self.lbl_storage_status.setText(t("settings.center.media.cache_cleared"))

    def _on_clear_cookies(self) -> None:
        WebProfileManager.get_instance().clear_cookies()
        self.lbl_storage_status.setText(t("settings.center.media.cookies_cleared"))
        self.refresh_account_statuses()
        bus.media_auth_updated.emit()

    def _refresh_yandex_token_status(self) -> None:
        is_set = has_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=self._secrets_path)
        if is_set:
            self.lbl_yandex_status.setText(t("settings.center.media.yandex_token_status_set"))
            self.lbl_yandex_status.setProperty("state", "ok")
        else:
            self.lbl_yandex_status.setText(t("settings.center.media.yandex_token_status_empty"))
            self.lbl_yandex_status.setProperty("state", "muted")
        self.lbl_yandex_status.style().unpolish(self.lbl_yandex_status)
        self.lbl_yandex_status.style().polish(self.lbl_yandex_status)
        self.btn_delete_yandex_token.setEnabled(is_set)

    def _on_delete_yandex_token(self) -> None:
        delete_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=self._secrets_path)
        self._is_loading = True
        try:
            self.edt_yandex_token.clear()
        finally:
            self._is_loading = False
        self._refresh_yandex_token_status()
        bus.media_secrets_updated.emit()

    def _on_zoom_changed(self, value: int) -> None:
        self.lbl_zoom_val.setText(f"{value}%")
        self._mark_dirty()

    def _on_service_item_changed(self, _item: QTableWidgetItem) -> None:
        if not self._is_loading:
            self._refresh_default_service_combo()
        self._mark_dirty()

    def _refresh_default_service_combo(self) -> None:
        self.cmb_default_service.blockSignals(True)
        try:
            self.cmb_default_service.clear()
            self.cmb_default_service.addItem(t("settings.center.media.select_service_url"), "")
            for svc in self._collect_services():
                if svc.enabled and self._is_valid_http_url(svc.url):
                    self.cmb_default_service.addItem(svc.label, svc.url)
        finally:
            self.cmb_default_service.blockSignals(False)

    def _on_default_service_selected(self, index: int) -> None:
        if self._is_loading or index <= 0:
            return
        url = self.cmb_default_service.itemData(index)
        if url:
            self.edt_default_url.setText(str(url))

    @staticmethod
    def _is_valid_http_url(url: str) -> bool:
        raw = (url or "").strip()
        if not raw:
            return False
        parsed = urlparse(raw)
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)

    def _move_service_row(self, delta: int) -> None:
        row = self.tbl_services.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.tbl_services.rowCount():
            return

        self._is_loading = True
        try:
            row_vals = []
            target_vals = []
            for col in range(self.tbl_services.columnCount()):
                item_a = self.tbl_services.item(row, col)
                item_b = self.tbl_services.item(target, col)
                row_vals.append((item_a.text() if item_a else "", item_a.checkState() if item_a else Qt.Unchecked))
                target_vals.append((item_b.text() if item_b else "", item_b.checkState() if item_b else Qt.Unchecked))
            for col in range(self.tbl_services.columnCount()):
                self.tbl_services.item(row, col).setText(target_vals[col][0])
                self.tbl_services.item(target, col).setText(row_vals[col][0])
                if col == 3:
                    self.tbl_services.item(row, col).setCheckState(target_vals[col][1])
                    self.tbl_services.item(target, col).setCheckState(row_vals[col][1])
            self.tbl_services.setCurrentCell(target, 0)
            self._refresh_default_service_combo()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_add_service(self) -> None:
        idx = self.tbl_services.rowCount() + 1
        self._is_loading = True
        try:
            self._append_service_row(
                MediaServiceConfig(
                    id=f"custom_{idx}",
                    label=f"Service {idx}",
                    url="https://",
                    enabled=True,
                )
            )
            self._refresh_default_service_combo()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_remove_service(self) -> None:
        row = self.tbl_services.currentRow()
        if row >= 0:
            self.tbl_services.removeRow(row)
            self._refresh_default_service_combo()
            self._mark_dirty()

    def _mark_dirty(self, *_args) -> None:
        if not self._is_loading:
            self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self.dirty_changed.emit(dirty)

    def is_dirty(self) -> bool:
        return self._dirty

    def apply_changes(self) -> bool:
        default_url = self.edt_default_url.text().strip() or "https://music.youtube.com"
        if not self._is_valid_http_url(default_url):
            QMessageBox.warning(
                self,
                t("settings.center.media.grp_browser"),
                t("settings.center.media.invalid_url", url=default_url),
            )
            return False

        services = self._collect_services()
        for svc in services:
            if not self._is_valid_http_url(svc.url):
                QMessageBox.warning(
                    self,
                    t("settings.center.media.grp_services"),
                    t("settings.center.media.invalid_url", url=svc.url),
                )
                return False

        cfg = load_config(self._config_path)
        ua_mode = str(self.cmb_user_agent.currentData() or "chrome")
        zoom_factor = round(self.sld_zoom.value() / 100.0, 2)
        adblock_enabled = self.chk_adblock.isChecked()
        new_yandex_token = self.edt_yandex_token.text().strip()

        cfg.media = MediaConfig(
            default_url=default_url,
            adblock_enabled=adblock_enabled,
            zoom_factor=zoom_factor,
            user_agent_mode="firefox" if ua_mode == "firefox" else "chrome",
            yandex_music_token="",
            services=services or cfg.media.services,
        )
        if not save_config(cfg, self._config_path):
            return False
        self._config = cfg

        if new_yandex_token:
            if not save_secret(YANDEX_MUSIC_TOKEN_KEY, new_yandex_token, secrets_path=self._secrets_path):
                return False
            self._is_loading = True
            try:
                self.edt_yandex_token.clear()
            finally:
                self._is_loading = False
            self._refresh_yandex_token_status()
            bus.media_secrets_updated.emit()

        profile_mgr = WebProfileManager.get_instance()
        profile_mgr.set_adblock_enabled(cfg.media.adblock_enabled)
        profile_mgr.set_user_agent_mode(cfg.media.user_agent_mode)

        bus.media_config_updated.emit(cfg.media.model_dump())
        self._set_dirty(False)
        return True

    def discard_changes(self) -> None:
        cfg = load_config(self._config_path)
        self._config = cfg
        self._load_from_config(cfg.media)

    def retranslate_ui(self) -> None:
        self.grp_accounts.setTitle(t("settings.center.media.grp_accounts"))
        self.tbl_accounts.setHorizontalHeaderLabels([
            t("settings.center.media.col_service"),
            t("settings.center.media.col_auth_state"),
            t("settings.center.media.col_account"),
            t("settings.center.media.col_session_status"),
        ])
        self.btn_login_yt.setText(t("settings.center.media.login_youtube"))
        self.btn_login_twitch.setText(t("settings.center.media.login_twitch"))
        self.btn_refresh_accounts.setText(t("settings.center.media.refresh_accounts"))
        self.refresh_account_statuses()
        self.edt_custom_auth_url.setPlaceholderText(t("settings.center.media.custom_url_placeholder"))
        self.btn_login_custom.setText(t("settings.center.media.login_custom"))
        self.btn_clear_cache.setText(t("settings.center.media.clear_cache"))
        self.btn_clear_cookies.setText(t("settings.center.media.clear_cookies"))

        self.grp_browser.setTitle(t("settings.center.media.grp_browser"))
        self.lbl_default_url.setText(t("settings.center.media.default_url"))
        if self.cmb_default_service.count() > 0:
            self.cmb_default_service.setItemText(0, t("settings.center.media.select_service_url"))
        self.lbl_user_agent.setText(t("settings.center.media.user_agent"))
        self.lbl_zoom.setText(t("settings.center.media.zoom_factor"))
        self.chk_adblock.setText(t("settings.center.media.adblock_enabled"))

        self.grp_services.setTitle(t("settings.center.media.grp_services"))
        self.tbl_services.setHorizontalHeaderLabels([
            t("settings.center.media.col_id"),
            t("settings.center.media.col_label"),
            t("settings.center.media.col_url"),
            t("settings.center.media.col_enabled"),
        ])
        self.btn_add_service.setText(t("settings.center.media.add_service"))
        self.btn_remove_service.setText(t("settings.center.media.remove_service"))
        self.btn_move_service_up.setText(t("settings.center.media.move_up"))
        self.btn_move_service_down.setText(t("settings.center.media.move_down"))

        self.grp_yandex.setTitle(t("settings.center.media.grp_yandex_music"))
        self.lbl_yandex_token.setText(t("settings.center.media.yandex_token_label"))
        self.edt_yandex_token.setPlaceholderText(t("settings.center.media.yandex_token_placeholder"))
        self.btn_delete_yandex_token.setText(t("settings.center.media.yandex_token_delete"))
        self._refresh_yandex_token_status()
        self.lbl_yandex_hint.setText(t("settings.center.media.yandex_token_hint"))


__all__ = ["MediaSettingsTab", "MediaOAuthDialog"]
