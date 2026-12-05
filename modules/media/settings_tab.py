"""
Вкладка 1 Единого центра настроек: Медиа и учётные записи (MediaSettingsTab).
Управление сервисами быстрого доступа, параметрами WebProfileManager и ленивой OAuth-авторизацией.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlparse

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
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
from modules.media.web_profile import (
    WebProfileManager,
    handle_trusted_certificate_error,
)
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.config_schema import (
    AppConfig,
    MediaConfig,
    MediaServiceConfig,
    load_config,
    save_config,
)
from core.module_registry import (
    MODULES_BY_ID,
    resolve_resource_path,
    to_relative_resource_path,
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

WEB_MEDIA_MODULE_IDS: Tuple[str, ...] = ("youtube", "youtube_music", "twitch")


if HAS_WEBENGINE:
    class _OAuthWebPage(QWebEnginePage):
        """Страница OAuth-диалога, удерживающая popups внутри окна авторизации."""

        def __init__(self, profile, parent=None):
            super().__init__(profile, parent)
            self.certificateError.connect(handle_trusted_certificate_error)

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
        self._cleaned_up = False
        self._oauth_page = None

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
                self._oauth_page = page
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
            for dom in (
                "accounts.google.",
                "accounts.youtube.",
                "signin.google.",
                "myaccount.google.",
                "passport.twitch.tv",
                "id.twitch.tv",
                "twitch.tv/login",
            )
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
        if self._cleaned_up:
            return
        self._cleaned_up = True

        profile = WebProfileManager.get_instance().get_profile()
        if profile is not None and self._prev_ua:
            profile.setHttpUserAgent(self._prev_ua)

        if self.web_view is not None:
            view = self.web_view
            self.web_view = None
            for sig, slot in (
                (view.urlChanged, self._on_url_changed),
                (view.loadFinished, self._on_load_finished),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
            try:
                view.stop()
            except Exception:
                pass
            try:
                view.hide()
            except Exception:
                pass
            page = self._oauth_page
            self._oauth_page = None
            if page is not None:
                try:
                    page.deleteLater()
                except Exception:
                    pass
            view.deleteLater()

    def closeEvent(self, event) -> None:
        self._cleanup_web_view()
        super().closeEvent(event)


class MediaServiceDialog(QDialog):
    """Диалог создания или редактирования веб-сервиса / пользовательского модуля."""

    _ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

    def __init__(
        self,
        existing_ids: Optional[Set[str]] = None,
        service: Optional[MediaServiceConfig] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._existing_ids: Set[str] = set(existing_ids or ())
        self._editing_service = service
        self._id_manually_edited = service is not None
        self.setMinimumWidth(480)
        self.setWindowTitle(
            t("settings.center.media.service_dialog_edit_title")
            if service is not None
            else t("settings.center.media.service_dialog_add_title")
        )
        self.setStyleSheet(DARK_DIALOG_QSS)
        apply_immersive_dark_titlebar(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.edt_label = QLineEdit(self)
        self.edt_label.setPlaceholderText(t("settings.center.media.service_label_placeholder"))
        self.edt_label.textChanged.connect(self._on_label_changed)
        form.addRow(t("settings.center.media.service_label"), self.edt_label)

        self.edt_id = QLineEdit(self)
        self.edt_id.setPlaceholderText(t("settings.center.media.service_id_placeholder"))
        self.edt_id.textEdited.connect(self._on_id_edited)
        form.addRow(t("settings.center.media.service_id"), self.edt_id)

        self.edt_url = QLineEdit(self)
        self.edt_url.setPlaceholderText(t("settings.center.media.service_url_placeholder"))
        self.edt_url.textChanged.connect(self._on_url_changed)
        form.addRow(t("settings.center.media.service_url"), self.edt_url)

        icon_row = QHBoxLayout()
        self.lbl_icon_preview = QLabel(self)
        self.lbl_icon_preview.setFixedSize(32, 32)
        self.lbl_icon_preview.setAlignment(Qt.AlignCenter)
        self.lbl_icon_preview.setStyleSheet("border: 1px solid #334155; border-radius: 6px; background: #0f172a;")
        self.edt_icon_path = QLineEdit(self)
        self.edt_icon_path.setPlaceholderText(t("settings.center.media.service_icon_placeholder"))
        self.edt_icon_path.textChanged.connect(self._update_icon_preview)
        self.btn_pick_icon = QPushButton(t("settings.center.media.service_pick_icon"), self)
        self.btn_pick_icon.setProperty("class", "center-action-btn")
        self.btn_pick_icon.clicked.connect(self._on_pick_icon)
        icon_row.addWidget(self.lbl_icon_preview)
        icon_row.addWidget(self.edt_icon_path, 1)
        icon_row.addWidget(self.btn_pick_icon)
        form.addRow(t("settings.center.media.service_icon"), icon_row)

        color_row = QHBoxLayout()
        self.edt_accent_color = QLineEdit(self)
        self.edt_accent_color.setText("#38bdf8")
        self.edt_accent_color.textChanged.connect(self._update_color_swatch)
        self.btn_pick_color = QPushButton(t("settings.center.media.service_pick_color"), self)
        self.btn_pick_color.setProperty("class", "center-action-btn")
        self.btn_pick_color.clicked.connect(self._on_pick_color)
        self.lbl_color_swatch = QLabel(self)
        self.lbl_color_swatch.setFixedSize(28, 28)
        color_row.addWidget(self.lbl_color_swatch)
        color_row.addWidget(self.edt_accent_color, 1)
        color_row.addWidget(self.btn_pick_color)
        form.addRow(t("settings.center.media.service_accent_color"), color_row)

        self.chk_register_module = QCheckBox(t("settings.center.media.service_register_module"), self)
        self.chk_register_module.setChecked(True)
        form.addRow("", self.chk_register_module)

        self.chk_enabled = QCheckBox(t("settings.center.media.service_enabled"), self)
        self.chk_enabled.setChecked(True)
        form.addRow("", self.chk_enabled)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_cancel = QPushButton(t("settings.center.media.service_cancel"), self)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton(t("settings.center.media.service_save"), self)
        self.btn_save.setProperty("class", "center-action-btn")
        self.btn_save.clicked.connect(self._on_accept)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        layout.addLayout(btn_row)

        if service is not None:
            self.edt_label.setText(service.label)
            self.edt_id.setText(service.id)
            self.edt_url.setText(service.url)
            self.edt_icon_path.setText(service.icon_path or "")
            self.edt_accent_color.setText(service.accent_color or "#38bdf8")
            self.chk_register_module.setChecked(bool(service.register_as_module))
            self.chk_enabled.setChecked(bool(service.enabled))
        self._update_icon_preview()
        self._update_color_swatch()

    @staticmethod
    def _slugify(text: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
        return slug

    def _suggest_unique_id(self, base: str) -> str:
        slug = self._slugify(base) or "service"
        blocked = set(MODULES_BY_ID.keys()) | self._existing_ids
        if self._editing_service is not None:
            blocked.discard(self._editing_service.id)
        if slug not in blocked:
            return slug
        idx = 2
        while f"{slug}_{idx}" in blocked:
            idx += 1
        return f"{slug}_{idx}"

    def _on_label_changed(self, text: str) -> None:
        if not self._id_manually_edited:
            self.edt_id.setText(self._suggest_unique_id(text))

    def _on_url_changed(self, text: str) -> None:
        if not self._id_manually_edited and not self.edt_label.text().strip():
            host = (urlparse(text.strip()).hostname or "").removeprefix("www.")
            if host:
                self.edt_id.setText(self._suggest_unique_id(host.split(".")[0]))

    def _on_id_edited(self, _text: str) -> None:
        self._id_manually_edited = True

    def _on_pick_icon(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("settings.center.media.service_pick_icon_title"),
            "",
            t("settings.center.media.service_icon_filter"),
        )
        if file_path:
            normalized = to_relative_resource_path(file_path) or file_path
            self.edt_icon_path.setText(normalized)

    def _update_icon_preview(self) -> None:
        raw = self.edt_icon_path.text().strip()
        resolved = resolve_resource_path(raw) if raw else None
        if resolved:
            pix = QPixmap(resolved)
            if not pix.isNull():
                self.lbl_icon_preview.setPixmap(pix.scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.lbl_icon_preview.setText("")
                return
        self.lbl_icon_preview.setPixmap(QPixmap())
        label = (self.edt_label.text().strip() or "?")[0].upper()
        self.lbl_icon_preview.setText(label)

    def _on_pick_color(self) -> None:
        initial = QColor(self.edt_accent_color.text().strip() or "#38bdf8")
        color = QColorDialog.getColor(initial, self, t("settings.center.media.service_accent_color"))
        if color.isValid():
            self.edt_accent_color.setText(color.name())

    def _update_color_swatch(self) -> None:
        raw = self.edt_accent_color.text().strip()
        color = QColor(raw) if QColor.isValidColorName(raw) else QColor("#38bdf8")
        self.lbl_color_swatch.setStyleSheet(
            f"background-color: {color.name()}; border: 1px solid #334155; border-radius: 6px;"
        )

    def _on_accept(self) -> None:
        label = self.edt_label.text().strip()
        svc_id = self.edt_id.text().strip().lower()
        url = self.edt_url.text().strip()

        if not label:
            QMessageBox.warning(
                self,
                t("settings.center.media.service_err_title"),
                t("settings.center.media.service_err_empty_label"),
            )
            return

        if not svc_id or not self._ID_RE.match(svc_id):
            QMessageBox.warning(
                self,
                t("settings.center.media.service_err_title"),
                t("settings.center.media.service_err_invalid_id", svc_id=svc_id or ""),
            )
            return

        blocked = set(MODULES_BY_ID.keys()) | self._existing_ids
        if self._editing_service is not None:
            blocked.discard(self._editing_service.id)
        if svc_id in blocked:
            QMessageBox.warning(
                self,
                t("settings.center.media.service_err_title"),
                t("settings.center.media.service_err_duplicate_id", svc_id=svc_id),
            )
            return

        parsed = urlparse(url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            QMessageBox.warning(
                self,
                t("settings.center.media.service_err_title"),
                t("settings.center.media.service_err_invalid_url", url=url),
            )
            return

        self.accept()

    def get_service(self) -> MediaServiceConfig:
        raw_icon = self.edt_icon_path.text().strip()
        icon_val = (to_relative_resource_path(raw_icon) or raw_icon) if raw_icon else None
        raw_color = self.edt_accent_color.text().strip()
        accent = raw_color if QColor.isValidColorName(raw_color) else "#38bdf8"
        return MediaServiceConfig(
            id=self.edt_id.text().strip().lower(),
            label=self.edt_label.text().strip(),
            url=self.edt_url.text().strip(),
            enabled=self.chk_enabled.isChecked(),
            icon_path=icon_val,
            accent_color=accent,
            register_as_module=self.chk_register_module.isChecked(),
        )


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
        self._load_from_config(self._config.media, self._config.disabled_modules)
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

        # 0. Секция включения/отключения встроенных веб-модулей
        self.grp_modules = QGroupBox(container)
        modules_vbox = QVBoxLayout(self.grp_modules)
        self.lbl_modules_hint = QLabel(self.grp_modules)
        self.lbl_modules_hint.setWordWrap(True)
        modules_vbox.addWidget(self.lbl_modules_hint)

        modules_row = QHBoxLayout()
        modules_row.setSpacing(16)
        self._module_checks: Dict[str, QCheckBox] = {}
        for mod_id in WEB_MEDIA_MODULE_IDS:
            chk = QCheckBox(self.grp_modules)
            chk.stateChanged.connect(self._mark_dirty)
            self._module_checks[mod_id] = chk
            modules_row.addWidget(chk)
        modules_row.addStretch(1)
        modules_vbox.addLayout(modules_row)
        main_layout.addWidget(self.grp_modules)

        # 1. Секция учётных записей (статус авторизации + ленивый OAuth)
        self.grp_accounts = QGroupBox(container)
        acc_vbox = QVBoxLayout(self.grp_accounts)

        self.tbl_accounts = QTableWidget(2, 5, self.grp_accounts)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_accounts.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tbl_accounts.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_accounts.setSelectionMode(QTableWidget.NoSelection)
        self.tbl_accounts.setMinimumHeight(112)
        self.tbl_accounts.setMaximumHeight(180)
        acc_vbox.addWidget(self.tbl_accounts)

        oauth_btns_row = QHBoxLayout()
        self.btn_refresh_accounts = QPushButton(self.grp_accounts)
        self.btn_refresh_accounts.setProperty("class", "center-action-btn")
        self.btn_refresh_accounts.clicked.connect(self.refresh_account_statuses)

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

        self.tbl_services = QTableWidget(0, 5, self.grp_services)
        self.tbl_services.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_services.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_services.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_services.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_services.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tbl_services.setMinimumHeight(140)
        self.tbl_services.itemChanged.connect(self._on_service_item_changed)
        svc_vbox.addWidget(self.tbl_services)

        svc_ctrl_row = QHBoxLayout()
        self.btn_add_service = QPushButton(self.grp_services)
        self.btn_add_service.setProperty("class", "center-action-btn")
        self.btn_add_service.clicked.connect(self._on_add_service)

        self.btn_edit_service = QPushButton(self.grp_services)
        self.btn_edit_service.setProperty("class", "center-action-btn")
        self.btn_edit_service.clicked.connect(self._on_edit_service)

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
        svc_ctrl_row.addWidget(self.btn_edit_service)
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

    def _load_from_config(
        self,
        cfg: MediaConfig,
        disabled_modules: Optional[Sequence[str]] = None,
    ) -> None:
        self._is_loading = True
        try:
            disabled = set(
                disabled_modules
                if disabled_modules is not None
                else self._config.disabled_modules
            )
            for mod_id, chk in self._module_checks.items():
                chk.setChecked(mod_id not in disabled)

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

    def _set_service_row_data(self, row: int, svc: MediaServiceConfig) -> None:
        id_item = QTableWidgetItem(svc.id)
        id_item.setData(
            Qt.UserRole,
            {
                "icon_path": svc.icon_path,
                "accent_color": svc.accent_color or "#38bdf8",
            },
        )
        resolved = resolve_resource_path(svc.icon_path) if svc.icon_path else None
        if resolved:
            id_item.setIcon(QIcon(resolved))
        label_item = QTableWidgetItem(svc.label)
        url_item = QTableWidgetItem(svc.url)

        mod_item = QTableWidgetItem()
        if svc.id in WEB_MEDIA_MODULE_IDS:
            mod_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            mod_item.setCheckState(Qt.Unchecked)
        else:
            mod_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            mod_item.setCheckState(Qt.Checked if svc.register_as_module else Qt.Unchecked)

        enabled_item = QTableWidgetItem()
        enabled_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        enabled_item.setCheckState(Qt.Checked if svc.enabled else Qt.Unchecked)

        self.tbl_services.setItem(row, 0, id_item)
        self.tbl_services.setItem(row, 1, label_item)
        self.tbl_services.setItem(row, 2, url_item)
        self.tbl_services.setItem(row, 3, mod_item)
        self.tbl_services.setItem(row, 4, enabled_item)

    def _append_service_row(self, svc: MediaServiceConfig) -> None:
        row = self.tbl_services.rowCount()
        self.tbl_services.insertRow(row)
        self._set_service_row_data(row, svc)

    def _collect_services(self) -> List[MediaServiceConfig]:
        services: List[MediaServiceConfig] = []
        for row in range(self.tbl_services.rowCount()):
            id_item = self.tbl_services.item(row, 0)
            svc_id = id_item.text().strip() if id_item else ""
            meta = id_item.data(Qt.UserRole) if id_item else None
            icon_path = meta.get("icon_path") if isinstance(meta, dict) else None
            accent_color = (meta.get("accent_color") if isinstance(meta, dict) else None) or "#38bdf8"

            label = self.tbl_services.item(row, 1).text().strip() if self.tbl_services.item(row, 1) else ""
            url = self.tbl_services.item(row, 2).text().strip() if self.tbl_services.item(row, 2) else ""

            mod_item = self.tbl_services.item(row, 3)
            register_as_module = (
                mod_item.checkState() == Qt.Checked
                if mod_item and svc_id not in WEB_MEDIA_MODULE_IDS
                else False
            )

            enabled_item = self.tbl_services.item(row, 4)
            enabled = enabled_item.checkState() == Qt.Checked if enabled_item else True
            if svc_id and label and url:
                services.append(
                    MediaServiceConfig(
                        id=svc_id,
                        label=label,
                        url=url,
                        enabled=enabled,
                        icon_path=icon_path,
                        accent_color=accent_color,
                        register_as_module=register_as_module,
                    )
                )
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
        """Отрисовывает таблицу состояний авторизации и имён аккаунтов с кнопками входа."""
        profile_mgr = WebProfileManager.get_instance()
        statuses = profile_mgr.get_all_account_statuses()
        rows: List[Tuple[str, str, str, Dict[str, object]]] = [
            ("youtube", t("settings.center.media.svc_youtube"), OAUTH_PRESETS[0][1], statuses.get("youtube", {})),
            ("twitch", t("settings.center.media.svc_twitch"), OAUTH_PRESETS[1][1], statuses.get("twitch", {})),
        ]
        for svc in self._collect_services():
            if svc.id not in WEB_MEDIA_MODULE_IDS and self._is_valid_http_url(svc.url):
                rows.append(
                    (
                        svc.id,
                        svc.label,
                        svc.url,
                        profile_mgr.get_account_status(svc.id, service_url=svc.url),
                    )
                )

        self.tbl_accounts.setRowCount(len(rows))
        for row_idx, (svc_id, svc_label, auth_url, info) in enumerate(rows):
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

            btn_login = QPushButton(t("settings.center.media.login_service_btn"), self.tbl_accounts)
            btn_login.setProperty("class", "center-action-btn")
            btn_login.clicked.connect(
                lambda _chk=False, u=auth_url, sid=svc_id: self.open_oauth_dialog(u, sid)
            )

            self.tbl_accounts.setItem(row_idx, 0, svc_item)
            self.tbl_accounts.setItem(row_idx, 1, state_item)
            self.tbl_accounts.setItem(row_idx, 2, acc_item)
            self.tbl_accounts.setItem(row_idx, 3, status_item)
            self.tbl_accounts.setCellWidget(row_idx, 4, btn_login)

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

        services = self._collect_services()
        if row >= len(services) or target >= len(services):
            return

        self._is_loading = True
        try:
            svc_a = services[row]
            svc_b = services[target]
            self._set_service_row_data(row, svc_b)
            self._set_service_row_data(target, svc_a)
            self.tbl_services.setCurrentCell(target, 0)
            self._refresh_default_service_combo()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_add_service(self) -> None:
        existing_ids = {svc.id for svc in self._collect_services()}
        dlg = MediaServiceDialog(existing_ids=existing_ids, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        new_svc = dlg.get_service()
        self._is_loading = True
        try:
            self._append_service_row(new_svc)
            self._refresh_default_service_combo()
            self._render_account_table()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_edit_service(self) -> None:
        row = self.tbl_services.currentRow()
        services = self._collect_services()
        if row < 0 or row >= len(services):
            return
        current_svc = services[row]
        existing_ids = {svc.id for svc in services}
        dlg = MediaServiceDialog(existing_ids=existing_ids, service=current_svc, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        updated_svc = dlg.get_service()
        self._is_loading = True
        try:
            self._set_service_row_data(row, updated_svc)
            self._refresh_default_service_combo()
            self._render_account_table()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_remove_service(self) -> None:
        row = self.tbl_services.currentRow()
        if row >= 0:
            self.tbl_services.removeRow(row)
            self._refresh_default_service_combo()
            self._render_account_table()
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

        managed_modules = set(WEB_MEDIA_MODULE_IDS)
        preserved_disabled = [m for m in cfg.disabled_modules if m not in managed_modules]
        newly_disabled = [
            mod_id
            for mod_id in WEB_MEDIA_MODULE_IDS
            if not self._module_checks[mod_id].isChecked()
        ]
        cfg.disabled_modules = preserved_disabled + newly_disabled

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
        bus.app_config_updated.emit(cfg.model_dump())
        self._set_dirty(False)
        return True

    def discard_changes(self) -> None:
        cfg = load_config(self._config_path)
        self._config = cfg
        self._load_from_config(cfg.media, cfg.disabled_modules)

    def retranslate_ui(self) -> None:
        self.grp_modules.setTitle(t("settings.center.media.modules.group"))
        self.lbl_modules_hint.setText(t("settings.center.media.modules.hint"))
        for mod_id, chk in self._module_checks.items():
            chk.setText(t(f"settings.center.media.modules.{mod_id}"))

        self.grp_accounts.setTitle(t("settings.center.media.grp_accounts"))
        self.tbl_accounts.setHorizontalHeaderLabels([
            t("settings.center.media.col_service"),
            t("settings.center.media.col_auth_state"),
            t("settings.center.media.col_account"),
            t("settings.center.media.col_session_status"),
            t("settings.center.media.col_login"),
        ])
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
            t("settings.center.media.col_module"),
            t("settings.center.media.col_enabled"),
        ])
        self.btn_add_service.setText(t("settings.center.media.add_service"))
        self.btn_edit_service.setText(t("settings.center.media.edit_service"))
        self.btn_remove_service.setText(t("settings.center.media.remove_service"))
        self.btn_move_service_up.setText(t("settings.center.media.move_up"))
        self.btn_move_service_down.setText(t("settings.center.media.move_down"))

        self.grp_yandex.setTitle(t("settings.center.media.grp_yandex_music"))
        self.lbl_yandex_token.setText(t("settings.center.media.yandex_token_label"))
        self.edt_yandex_token.setPlaceholderText(t("settings.center.media.yandex_token_placeholder"))
        self.btn_delete_yandex_token.setText(t("settings.center.media.yandex_token_delete"))
        self._refresh_yandex_token_status()
        self.lbl_yandex_hint.setText(t("settings.center.media.yandex_token_hint"))


__all__ = ["MediaSettingsTab", "MediaOAuthDialog", "MediaServiceDialog"]
