"""
Тач-оптимизированный медиаплеер / YouTube контейнер под 944x600.
Поддерживает изолированный профиль Chromium на iGPU с блокировкой рекламы,
инжекцией тач-стилей, обходом детекции авторизации Google Accounts
и двунаправленным обменом состояния с MiniMediaBar.
"""
import base64
import warnings
from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QFrame,
    QStackedWidget, QWidget, QScrollArea,
)
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QPixmap

from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_GLOW,
    ACCENT_BLUE_HOVER,
    ACCENT_BLUE_LIGHT,
    ACCENT_BLUE_PRESSED,
    ACCENT_CYAN,
    BORDER_HOVER,
    BORDER_SURFACE_2,
    RADIUS_LG,
    RADIUS_MD,
    SURFACE_0_CANVAS,
    SURFACE_1_PANEL,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
    TOUCH_MIN_SIZE,
    apply_touch_scroll,
)
from core.ui_base import TouchModuleView
from modules.media.coordinator import MediaCoordinator
from modules.media.interceptor import DESKTOP_CHROME_UA, FIREFOX_UA
from modules.media.smtc_bridge import SmtcBridge
from modules.media.web_profile import WebProfileManager
from core.config_schema import MediaConfig, MediaServiceConfig, load_config

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False

YOUTUBE_QSS = f"""
MediaHubView {{
    background-color: {SURFACE_0_CANVAS};
}}

QLabel#media_header_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 14px;
    font-weight: bold;
    background: transparent;
}}

QLabel#media_np_cover {{
    background-color: {SURFACE_1_PANEL};
    color: {ACCENT_CYAN};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_LG}px;
    font-size: 48px;
}}

QLabel#media_np_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 20px;
    font-weight: bold;
    background: transparent;
}}

QLabel#media_np_artist {{
    color: {TEXT_SECONDARY_MED};
    font-size: 14px;
    background: transparent;
}}

QLabel#media_smtc_sessions_title {{
    color: {TEXT_SECONDARY_MED};
    font-size: 12px;
    font-weight: bold;
    letter-spacing: 0.5px;
    background: transparent;
}}

QLabel#media_no_sessions {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 13px;
    padding: 8px 0;
    background: transparent;
}}

QLabel#media_fallback_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 18px;
    font-weight: bold;
    background: transparent;
}}

QLabel#media_fallback_subtitle {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 13px;
    background: transparent;
}}

QLabel#media_vol_label {{
    color: {TEXT_SECONDARY_MED};
    font-size: 13px;
    background: transparent;
}}

QFrame.media-card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_LG}px;
    padding: 16px;
}}

QPushButton.media-ctrl-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_HOVER};
    border-radius: 24px;
    font-size: 18px;
    min-width: 48px;
    min-height: 48px;
}}

QPushButton.media-ctrl-btn:pressed {{
    background-color: {ACCENT_BLUE};
    border-color: {ACCENT_BLUE_GLOW};
}}

QPushButton.quick-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: bold;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
}}

QPushButton.quick-btn:pressed {{
    background-color: {ACCENT_BLUE_PRESSED};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QPushButton.quick-btn[active="true"] {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QPushButton.reload-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    font-size: 14px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
}}

QPushButton.reload-btn:pressed {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QSlider::groove:horizontal {{
    background-color: {SURFACE_2_CARD};
    height: 8px;
    border-radius: 4px;
}}

QSlider::sub-page:horizontal {{
    background-color: {ACCENT_BLUE_LIGHT};
    border-radius: 4px;
}}

QSlider::handle:horizontal {{
    background-color: {ACCENT_BLUE_GLOW};
    width: 20px;
    margin-top: -6px;
    margin-bottom: -6px;
    border-radius: 10px;
}}

QPushButton.hub-tab-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: bold;
    min-height: {TOUCH_MIN_SIZE}px;
    min-width: {TOUCH_MIN_SIZE}px;
}}

QPushButton.hub-tab-btn:pressed {{
    background-color: {SURFACE_3_HOVER};
    color: {TEXT_PRIMARY_HIGH};
}}

QPushButton.hub-tab-btn:checked,
QPushButton.hub-tab-btn[active="true"] {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QPushButton.np-ctrl-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_HOVER};
    border-radius: 28px;
    font-size: 22px;
    min-width: 64px;
    min-height: 56px;
}}

QPushButton.np-ctrl-btn:pressed {{
    background-color: {ACCENT_BLUE};
    border-color: {ACCENT_BLUE_GLOW};
}}

QPushButton.np-play-btn {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border: 1px solid {ACCENT_BLUE_GLOW};
    border-radius: 28px;
    font-size: 24px;
    min-width: 72px;
    min-height: 56px;
}}

QPushButton.np-play-btn:pressed {{
    background-color: {ACCENT_BLUE_PRESSED};
}}

QPushButton.source-chip-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: bold;
    min-height: {TOUCH_MIN_SIZE}px;
    min-width: {TOUCH_MIN_SIZE}px;
    text-align: left;
}}

QPushButton.source-chip-btn:pressed {{
    background-color: {SURFACE_3_HOVER};
}}

QPushButton.source-chip-btn:checked,
QPushButton.source-chip-btn[active="true"] {{
    background-color: {ACCENT_BLUE_HOVER};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QLabel.source-badge {{
    background-color: {SURFACE_2_CARD};
    color: {ACCENT_CYAN};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_MD}px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: bold;
}}
"""

if HAS_WEBENGINE:
    class DuckDockWebPage(QWebEnginePage):
        """
        Кастомный WebEnginePage:
        1. Перенаправляет всплывающие окна авторизации OAuth/Google в текущий web_view.
        2. Гарантирует бесшовную работу диалогов входа без потери сессии.
        """

        def createWindow(self, type_):
            # Перенаправляем popups и редиректы авторизации в текущий виджет
            return self
else:
    class DuckDockWebPage:
        pass


class MediaHubView(TouchModuleView):
    """Универсальный медиа-хаб: встроенный веб-плеер (iGPU) и системный SMTC Now Playing."""

    def __init__(self, parent=None, smtc_bridge=None, coordinator=None):
        super().__init__(parent)
        self.setStyleSheet(YOUTUBE_QSS)

        self._current_media_state = {
            "title": "",
            "artist": "",
            "is_playing": False,
        }
        self._hub_state: dict = {}
        self._smtc_sessions: list = []
        self._selected_source: str = "auto"

        try:
            self._media_config = load_config().media
        except Exception:
            self._media_config = MediaConfig()
        self._service_buttons: list[QPushButton] = []
        self._session_buttons: list[QPushButton] = []

        self._owns_smtc_bridge = smtc_bridge is None
        self._owns_coordinator = coordinator is None
        self._smtc_bridge = smtc_bridge if smtc_bridge is not None else SmtcBridge(parent=self)
        self._coordinator = (
            coordinator
            if coordinator is not None
            else MediaCoordinator(
                smtc_bridge=self._smtc_bridge,
                embedded_action_handler=self._handle_media_action,
                parent=self,
            )
        )

        self._init_ui()
        self._apply_profile_settings(self._media_config)

        # Подписка на горячее обновление конфигурации медиа и состояния хаба
        # Подключаемся ДО запуска SmtcBridge, чтобы не пропустить первичный снимок сессий
        bus.media_config_updated.connect(self._on_media_config_updated)
        bus.media_auth_updated.connect(self.reload_page)
        bus.media_state_changed.connect(self._on_hub_state_changed)
        bus.media_sessions_updated.connect(self._on_sessions_updated)

        if self._owns_smtc_bridge:
            self._smtc_bridge.start()
            existing_sessions = self._smtc_bridge.get_sessions()
            if existing_sessions:
                self._on_sessions_updated(existing_sessions)

        # Таймер периодического опроса состояния плеера (1000 мс)
        self._state_poll_timer = QTimer(self)
        self._state_poll_timer.setInterval(1000)
        self._state_poll_timer.timeout.connect(self._poll_media_state)
        self._state_poll_timer.start()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Верхняя панель быстрых переходов
        quick_bar = QHBoxLayout()
        quick_bar.setSpacing(8)

        self.lbl_header = QLabel(t("media.header.title"))
        self.lbl_header.setObjectName("media_header_title")
        quick_bar.addWidget(self.lbl_header)
        quick_bar.addStretch()

        self._services_layout = QHBoxLayout()
        self._services_layout.setSpacing(8)
        quick_bar.addLayout(self._services_layout)
        self._rebuild_service_buttons(self._media_config.services)

        self.btn_login = QPushButton(t("media.nav.login"), self)
        self.btn_login.setProperty("class", "quick-btn")
        self.btn_login.setFocusPolicy(Qt.NoFocus)
        self.btn_login.setToolTip(t("media.nav.login_tooltip"))
        self.btn_login.clicked.connect(
            lambda: self.navigate(
                "https://accounts.google.com/AccountChooser?continue=https%3A%2F%2Fmusic.youtube.com"
            )
        )
        self.btn_login.hide()

        self.btn_reload = QPushButton("🔄")
        self.btn_reload.setProperty("class", "reload-btn")
        self.btn_reload.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_reload.setFocusPolicy(Qt.NoFocus)
        self.btn_reload.setToolTip(t("media.player.reload_tooltip"))
        self.btn_reload.clicked.connect(self.reload_page)
        quick_bar.addWidget(self.btn_reload)

        # Переключатель режимов Web | Now Playing
        self.btn_tab_web = QPushButton(t("media.hub.tab_web"))
        self.btn_tab_web.setProperty("class", "hub-tab-btn")
        self.btn_tab_web.setFocusPolicy(Qt.NoFocus)
        self.btn_tab_web.setCheckable(True)
        self.btn_tab_web.setChecked(True)
        self.btn_tab_web.setMinimumHeight(44)
        self.btn_tab_web.clicked.connect(lambda: self.switch_hub_tab(0))
        quick_bar.addWidget(self.btn_tab_web)

        self.btn_tab_now_playing = QPushButton(t("media.hub.tab_now_playing"))
        self.btn_tab_now_playing.setProperty("class", "hub-tab-btn")
        self.btn_tab_now_playing.setFocusPolicy(Qt.NoFocus)
        self.btn_tab_now_playing.setCheckable(True)
        self.btn_tab_now_playing.setMinimumHeight(44)
        self.btn_tab_now_playing.clicked.connect(lambda: self.switch_hub_tab(1))
        quick_bar.addWidget(self.btn_tab_now_playing)

        layout.addLayout(quick_bar)

        # Стек страниц: 0 — Web/Fallback, 1 — Now Playing (SMTC)
        self.content_stack = QStackedWidget(self)
        self.content_stack.setFocusPolicy(Qt.NoFocus)
        self.web_page_container = QWidget(self)
        self.web_page_container.setFocusPolicy(Qt.NoFocus)
        web_layout = QVBoxLayout(self.web_page_container)
        web_layout.setContentsMargins(0, 0, 0, 0)
        web_layout.setSpacing(0)

        if HAS_WEBENGINE:
            self.web_view = QWebEngineView(self.web_page_container)
            self.web_view.setFocusPolicy(Qt.NoFocus)
            profile = WebProfileManager.get_instance().get_profile()
            if profile:
                self.web_page = DuckDockWebPage(profile, self.web_view)
                self.web_view.setPage(self.web_page)
                WebProfileManager.get_instance().reload_cookies()

            self.web_view.settings().setAttribute(
                QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False
            )
            self.web_view.urlChanged.connect(self._on_url_changed)
            self.web_view.loadFinished.connect(lambda _ok: WebProfileManager.get_instance().reload_cookies())
            self.web_view.setZoomFactor(self._media_config.zoom_factor)
            self.web_view.setUrl(QUrl(self._media_config.default_url or "https://music.youtube.com"))
            web_layout.addWidget(self.web_view)
        else:
            self._create_fallback_player(web_layout)

        self.content_stack.addWidget(self.web_page_container)

        self.now_playing_page = self._create_now_playing_page()
        self.content_stack.addWidget(self.now_playing_page)
        self.content_stack.setCurrentIndex(0)
        layout.addWidget(self.content_stack)

        self.retranslate_ui()

    def _create_now_playing_page(self) -> QWidget:
        """Создаёт экран Now Playing с обложкой, источником, крупными кнопками и SMTC-сессиями."""
        page = QWidget(self)
        root_layout = QVBoxLayout(page)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(12)

        # Верхняя карточка трека
        hero_card = QFrame(page)
        hero_card.setProperty("class", "media-card")
        hero_layout = QHBoxLayout(hero_card)
        hero_layout.setContentsMargins(16, 16, 16, 16)
        hero_layout.setSpacing(18)

        self.lbl_np_cover = QLabel("🎵", hero_card)
        self.lbl_np_cover.setObjectName("media_np_cover")
        self.lbl_np_cover.setFixedSize(160, 160)
        self.lbl_np_cover.setAlignment(Qt.AlignCenter)
        self.lbl_np_cover.setFocusPolicy(Qt.NoFocus)
        hero_layout.addWidget(self.lbl_np_cover)

        info_col = QVBoxLayout()
        info_col.setSpacing(8)

        badge_row = QHBoxLayout()
        self.lbl_np_source_badge = QLabel(t("media.hub.source_embedded"), hero_card)
        self.lbl_np_source_badge.setProperty("class", "source-badge")
        self.lbl_np_source_badge.setFocusPolicy(Qt.NoFocus)
        badge_row.addWidget(self.lbl_np_source_badge)
        badge_row.addStretch()
        info_col.addLayout(badge_row)

        self.lbl_np_title = QLabel(t("media.hub.no_track"), hero_card)
        self.lbl_np_title.setObjectName("media_np_title")
        self.lbl_np_title.setWordWrap(True)
        self.lbl_np_title.setFocusPolicy(Qt.NoFocus)
        info_col.addWidget(self.lbl_np_title)

        self.lbl_np_artist = QLabel("", hero_card)
        self.lbl_np_artist.setObjectName("media_np_artist")
        self.lbl_np_artist.setWordWrap(True)
        self.lbl_np_artist.setFocusPolicy(Qt.NoFocus)
        info_col.addWidget(self.lbl_np_artist)

        info_col.addStretch()

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(14)

        self.btn_np_prev = QPushButton("⏮", hero_card)
        self.btn_np_prev.setProperty("class", "np-ctrl-btn")
        self.btn_np_prev.setFocusPolicy(Qt.NoFocus)
        self.btn_np_prev.setMinimumSize(64, 56)
        self.btn_np_prev.clicked.connect(lambda: bus.media_action_requested.emit("prev"))
        ctrl_row.addWidget(self.btn_np_prev)

        self.btn_np_play = QPushButton("▶", hero_card)
        self.btn_np_play.setProperty("class", "np-play-btn")
        self.btn_np_play.setFocusPolicy(Qt.NoFocus)
        self.btn_np_play.setMinimumSize(72, 56)
        self.btn_np_play.clicked.connect(lambda: bus.media_action_requested.emit("toggle_play"))
        ctrl_row.addWidget(self.btn_np_play)

        self.btn_np_next = QPushButton("⏭", hero_card)
        self.btn_np_next.setProperty("class", "np-ctrl-btn")
        self.btn_np_next.setFocusPolicy(Qt.NoFocus)
        self.btn_np_next.setMinimumSize(64, 56)
        self.btn_np_next.clicked.connect(lambda: bus.media_action_requested.emit("next"))
        ctrl_row.addWidget(self.btn_np_next)

        ctrl_row.addStretch()
        info_col.addLayout(ctrl_row)
        hero_layout.addLayout(info_col, stretch=1)
        root_layout.addWidget(hero_card)

        # Нижняя карточка: выбор источника и список активных SMTC-сессий
        sessions_card = QFrame(page)
        sessions_card.setProperty("class", "media-card")
        sessions_layout = QVBoxLayout(sessions_card)
        sessions_layout.setContentsMargins(16, 12, 16, 12)
        sessions_layout.setSpacing(10)

        header_row = QHBoxLayout()
        self.lbl_smtc_sessions_title = QLabel(t("media.smtc.sessions_title"), sessions_card)
        self.lbl_smtc_sessions_title.setObjectName("media_smtc_sessions_title")
        self.lbl_smtc_sessions_title.setFocusPolicy(Qt.NoFocus)
        header_row.addWidget(self.lbl_smtc_sessions_title)
        header_row.addStretch()

        self.btn_source_auto = QPushButton(t("media.hub.auto_source"), sessions_card)
        self.btn_source_auto.setProperty("class", "source-chip-btn")
        self.btn_source_auto.setFocusPolicy(Qt.NoFocus)
        self.btn_source_auto.setCheckable(True)
        self.btn_source_auto.setChecked(True)
        self.btn_source_auto.setMinimumHeight(44)
        self.btn_source_auto.clicked.connect(lambda: self._select_media_source("auto"))
        header_row.addWidget(self.btn_source_auto)

        self.btn_source_embedded = QPushButton(t("media.hub.source_embedded"), sessions_card)
        self.btn_source_embedded.setProperty("class", "source-chip-btn")
        self.btn_source_embedded.setFocusPolicy(Qt.NoFocus)
        self.btn_source_embedded.setCheckable(True)
        self.btn_source_embedded.setMinimumHeight(44)
        self.btn_source_embedded.clicked.connect(lambda: self._select_media_source("embedded"))
        header_row.addWidget(self.btn_source_embedded)

        sessions_layout.addLayout(header_row)

        self.lbl_no_sessions = QLabel(t("media.smtc.no_sessions"), sessions_card)
        self.lbl_no_sessions.setObjectName("media_no_sessions")
        self.lbl_no_sessions.setFocusPolicy(Qt.NoFocus)
        sessions_layout.addWidget(self.lbl_no_sessions)

        scroll = QScrollArea(sessions_card)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        apply_touch_scroll(scroll)

        sessions_container = QWidget(scroll)
        sessions_container.setStyleSheet("background: transparent;")
        self._smtc_sessions_layout = QVBoxLayout(sessions_container)
        self._smtc_sessions_layout.setContentsMargins(0, 0, 0, 0)
        self._smtc_sessions_layout.setSpacing(6)
        self._smtc_sessions_layout.addStretch()

        scroll.setWidget(sessions_container)
        sessions_layout.addWidget(scroll, stretch=1)

        root_layout.addWidget(sessions_card, stretch=1)
        return page

    def switch_hub_tab(self, index: int) -> None:
        """Переключает вкладки хаба: 0 = Web, 1 = Now Playing."""
        target = 1 if index == 1 else 0
        self.content_stack.setCurrentIndex(target)
        self.btn_tab_web.setChecked(target == 0)
        self.btn_tab_now_playing.setChecked(target == 1)
        if target == 1 and self._smtc_bridge is not None and hasattr(self._smtc_bridge, "get_sessions"):
            sessions = self._smtc_bridge.get_sessions()
            if sessions and not self._smtc_sessions:
                self._on_sessions_updated(sessions)

    def _select_media_source(self, source_id: str) -> None:
        """Выбирает активный источник медиа через EventBus."""
        self._selected_source = source_id
        self._update_source_buttons_checked()
        bus.media_source_selected.emit(source_id)

    def _update_source_buttons_checked(self) -> None:
        if hasattr(self, "btn_source_auto"):
            self.btn_source_auto.setChecked(self._selected_source == "auto")
        if hasattr(self, "btn_source_embedded"):
            self.btn_source_embedded.setChecked(self._selected_source == "embedded")
        for btn in self._session_buttons:
            sid = btn.property("session_id")
            btn.setChecked(self._selected_source == f"smtc:{sid}")

    def _on_hub_state_changed(self, state: dict) -> None:
        """Обновляет экран Now Playing по унифицированному событию MediaCoordinator."""
        if not isinstance(state, dict):
            return
        self._hub_state = dict(state)
        self._render_now_playing()

    def _render_now_playing(self) -> None:
        if not hasattr(self, "lbl_np_title"):
            return
        state = self._hub_state
        title = state.get("title", "")
        artist = state.get("artist", "")
        album = state.get("album", "")
        source_app = state.get("source_app", "")
        source_kind = state.get("source_kind", "")
        is_playing = bool(state.get("is_playing", False))
        thumb_b64 = state.get("thumbnail_b64")

        self.lbl_np_title.setText(title or t("media.hub.no_track"))
        artist_text = f"{artist} · {album}" if artist and album else (artist or album)
        self.lbl_np_artist.setText(artist_text)

        if source_app:
            self.lbl_np_source_badge.setText(source_app)
        elif source_kind == "embedded":
            self.lbl_np_source_badge.setText(t("media.hub.source_embedded"))
        else:
            self.lbl_np_source_badge.setText(t("media.hub.auto_source"))

        self.btn_np_play.setText("⏸" if is_playing else "▶")
        self.btn_np_play.setToolTip(t("media.player.pause") if is_playing else t("media.player.play"))

        pixmap = QPixmap()
        if thumb_b64:
            try:
                raw = base64.b64decode(thumb_b64)
                pixmap.loadFromData(raw)
            except Exception:
                pixmap = QPixmap()

        if not pixmap.isNull():
            scaled = pixmap.scaled(
                self.lbl_np_cover.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_np_cover.setPixmap(scaled)
        else:
            self.lbl_np_cover.setPixmap(QPixmap())
            self.lbl_np_cover.setText("🎵")

    def _on_sessions_updated(self, sessions: list) -> None:
        """Обновляет список активных SMTC-сессий на экране Now Playing."""
        self._smtc_sessions = list(sessions) if sessions else []
        self._rebuild_sessions_list()

    def _rebuild_sessions_list(self) -> None:
        if not hasattr(self, "_smtc_sessions_layout"):
            return
        while self._smtc_sessions_layout.count():
            item = self._smtc_sessions_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._session_buttons.clear()

        has_sessions = len(self._smtc_sessions) > 0
        self.lbl_no_sessions.setVisible(not has_sessions)

        for sess in self._smtc_sessions:
            status_label = t("media.smtc.playing") if sess.is_playing else t("media.smtc.paused")
            btn = QPushButton(f"{sess.display_name}  •  {status_label}", self)
            btn.setProperty("class", "source-chip-btn")
            btn.setProperty("session_id", sess.session_id)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setCheckable(True)
            btn.setMinimumHeight(44)
            btn.setChecked(self._selected_source == f"smtc:{sess.session_id}")
            sid = sess.session_id
            btn.clicked.connect(lambda _checked=False, s=sid: self._select_media_source(f"smtc:{s}"))
            self._smtc_sessions_layout.addWidget(btn)
            self._session_buttons.append(btn)

        self._smtc_sessions_layout.addStretch()

    def _create_fallback_player(self, parent_layout: QVBoxLayout):
        """Fallback плеер для окружений без установленного QtWebEngine."""
        card = QFrame()
        card.setProperty("class", "media-card")
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(16)

        self.lbl_fallback_title = QLabel(t("media.fallback.title"))
        self.lbl_fallback_title.setObjectName("media_fallback_title")
        card_layout.addWidget(self.lbl_fallback_title)

        self.lbl_fallback_subtitle = QLabel(t("media.fallback.subtitle"))
        self.lbl_fallback_subtitle.setObjectName("media_fallback_subtitle")
        card_layout.addWidget(self.lbl_fallback_subtitle)

        card_layout.addStretch()

        # Кнопки управления воспроизведением
        ctrl_layout = QHBoxLayout()
        ctrl_layout.addStretch()

        self.btn_prev = QPushButton("⏮")
        self.btn_prev.setProperty("class", "media-ctrl-btn")
        self.btn_prev.setFocusPolicy(Qt.NoFocus)
        self.btn_prev.setToolTip(t("media.player.prev"))
        self.btn_prev.clicked.connect(lambda: self._handle_media_action("prev"))
        ctrl_layout.addWidget(self.btn_prev)

        self.btn_play_fallback = QPushButton("▶")
        self.btn_play_fallback.setProperty("class", "media-ctrl-btn")
        self.btn_play_fallback.setFocusPolicy(Qt.NoFocus)
        self.btn_play_fallback.setToolTip(t("media.player.play"))
        self.btn_play_fallback.clicked.connect(lambda: self._handle_media_action("toggle_play"))
        ctrl_layout.addWidget(self.btn_play_fallback)

        self.btn_next = QPushButton("⏭")
        self.btn_next.setProperty("class", "media-ctrl-btn")
        self.btn_next.setFocusPolicy(Qt.NoFocus)
        self.btn_next.setToolTip(t("media.player.next"))
        self.btn_next.clicked.connect(lambda: self._handle_media_action("next"))
        ctrl_layout.addWidget(self.btn_next)

        ctrl_layout.addStretch()
        card_layout.addLayout(ctrl_layout)

        # Слайдер громкости
        vol_layout = QHBoxLayout()
        self.lbl_vol = QLabel(t("media.fallback.volume_label"))
        self.lbl_vol.setObjectName("media_vol_label")
        vol_layout.addWidget(self.lbl_vol)

        vol_slider = QSlider(Qt.Horizontal)
        vol_slider.setRange(0, 100)
        vol_slider.setValue(70)
        vol_slider.setFocusPolicy(Qt.NoFocus)
        vol_layout.addWidget(vol_slider)

        card_layout.addLayout(vol_layout)
        parent_layout.addWidget(card)

    def retranslate_ui(self) -> None:
        """Обновление всех текстовых элементов интерфейса при смене языка."""
        if hasattr(self, "lbl_header"):
            self.lbl_header.setText(t("media.header.title"))
        if getattr(self, "btn_ytm", None) is not None:
            self.btn_ytm.setText(t("media.nav.youtube_music"))
        if getattr(self, "btn_yt", None) is not None:
            self.btn_yt.setText(t("media.nav.youtube"))
        if getattr(self, "btn_twitch", None) is not None:
            self.btn_twitch.setText(t("media.nav.twitch"))
        if hasattr(self, "btn_login"):
            self.btn_login.setText(t("media.nav.login"))
            self.btn_login.setToolTip(t("media.nav.login_tooltip"))
        if hasattr(self, "btn_reload"):
            self.btn_reload.setToolTip(t("media.player.reload_tooltip"))
        if hasattr(self, "lbl_fallback_title"):
            self.lbl_fallback_title.setText(t("media.fallback.title"))
        if hasattr(self, "lbl_fallback_subtitle"):
            self.lbl_fallback_subtitle.setText(t("media.fallback.subtitle"))
        if hasattr(self, "lbl_vol"):
            self.lbl_vol.setText(t("media.fallback.volume_label"))
        if hasattr(self, "btn_prev"):
            self.btn_prev.setToolTip(t("media.player.prev"))
        if hasattr(self, "btn_next"):
            self.btn_next.setToolTip(t("media.player.next"))
        if hasattr(self, "btn_play_fallback"):
            is_playing = self._current_media_state.get("is_playing", False)
            self.btn_play_fallback.setToolTip(t("media.player.pause") if is_playing else t("media.player.play"))
        if hasattr(self, "btn_tab_web"):
            self.btn_tab_web.setText(t("media.hub.tab_web"))
        if hasattr(self, "btn_tab_now_playing"):
            self.btn_tab_now_playing.setText(t("media.hub.tab_now_playing"))
        if hasattr(self, "btn_np_prev"):
            self.btn_np_prev.setToolTip(t("media.player.prev"))
        if hasattr(self, "btn_np_next"):
            self.btn_np_next.setToolTip(t("media.player.next"))
        if hasattr(self, "lbl_smtc_sessions_title"):
            self.lbl_smtc_sessions_title.setText(t("media.smtc.sessions_title"))
        if hasattr(self, "btn_source_auto"):
            self.btn_source_auto.setText(t("media.hub.auto_source"))
        if hasattr(self, "btn_source_embedded"):
            self.btn_source_embedded.setText(t("media.hub.source_embedded"))
        if hasattr(self, "lbl_no_sessions"):
            self.lbl_no_sessions.setText(t("media.smtc.no_sessions"))
        self._render_now_playing()
        self._rebuild_sessions_list()

    def navigate(self, url: str):
        """Переход по URL."""
        if HAS_WEBENGINE and hasattr(self, "web_view"):
            self.web_view.setUrl(QUrl(url))

    def reload_page(self):
        """Перезагрузка текущей страницы."""
        if HAS_WEBENGINE and hasattr(self, "web_view"):
            self.web_view.reload()

    def _on_url_changed(self, qurl: QUrl):
        """Адаптивное переключение User-Agent при переходе на шлюзы авторизации Google."""
        host = qurl.host().lower()
        profile = WebProfileManager.get_instance().get_profile()
        if not profile:
            return
        if "accounts.google" in host or "accounts.youtube" in host:
            profile.setHttpUserAgent(FIREFOX_UA)
        else:
            ua_mode = getattr(self._media_config, "user_agent_mode", "chrome")
            profile.setHttpUserAgent(FIREFOX_UA if ua_mode == "firefox" else DESKTOP_CHROME_UA)

    def _poll_media_state(self):
        """Асинхронный опрос состояния воспроизведения через Chromium JS Bridge."""
        if HAS_WEBENGINE and hasattr(self, "web_view") and self.web_view.page():
            js_code = (
                "typeof window.__duckdock_get_media_state === 'function' "
                "? window.__duckdock_get_media_state() : null;"
            )
            self.web_view.page().runJavaScript(js_code, 0, self._on_media_state_received)

    def _on_media_state_received(self, result):
        """Обработка ответа JS Bridge со статусом трека."""
        if isinstance(result, dict) and "title" in result:
            self._current_media_state = result
            self._coordinator.update_embedded_state(result)

    def _handle_media_action(self, action: str):
        """Управление воспроизведением (коллбэк для MediaCoordinator и fallback-кнопок)."""
        if HAS_WEBENGINE and hasattr(self, "web_view") and self.web_view.page():
            js_code = f"typeof window.__duckdock_media_action === 'function' ? window.__duckdock_media_action('{action}') : false;"
            self.web_view.page().runJavaScript(js_code)
        else:
            # Fallback обработка
            if action in ("toggle_play", "play_pause"):
                is_playing = not self._current_media_state.get("is_playing", False)
                self._current_media_state["is_playing"] = is_playing
                if hasattr(self, "btn_play_fallback"):
                    self.btn_play_fallback.setText("⏸" if is_playing else "▶")
                self._coordinator.update_embedded_state(self._current_media_state)

    def _rebuild_service_buttons(self, services: list[MediaServiceConfig]) -> None:
        """Перестраивает кнопки быстрого перехода по списку MediaConfig.services."""
        while self._services_layout.count():
            item = self._services_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._service_buttons.clear()
        self.btn_ytm = None
        self.btn_yt = None
        self.btn_twitch = None

        for svc in services:
            if not svc.enabled:
                continue
            btn = QPushButton(svc.label, self)
            btn.setProperty("class", "quick-btn")
            btn.setFocusPolicy(Qt.NoFocus)
            target_url = svc.url
            btn.clicked.connect(lambda _checked=False, u=target_url: self.navigate(u))
            self._services_layout.addWidget(btn)
            self._service_buttons.append(btn)
            if svc.id == "youtube_music":
                self.btn_ytm = btn
            elif svc.id == "youtube":
                self.btn_yt = btn
            elif svc.id == "twitch":
                self.btn_twitch = btn

    def _apply_profile_settings(self, cfg: MediaConfig) -> None:
        """Синхронизирует профиль WebProfileManager и масштаб страницы."""
        mgr = WebProfileManager.get_instance()
        mgr.set_adblock_enabled(cfg.adblock_enabled)
        mgr.set_user_agent_mode(cfg.user_agent_mode)
        if HAS_WEBENGINE and hasattr(self, "web_view"):
            self.web_view.setZoomFactor(cfg.zoom_factor)

    def _on_media_config_updated(self, payload: dict) -> None:
        """Слот горячего применения MediaConfig из центра настроек."""
        if not isinstance(payload, dict):
            return
        self.apply_media_config(payload)

    def apply_media_config(self, payload: dict) -> None:
        """Применяет обновлённую конфигурацию медиа без перезапуска."""
        cfg = MediaConfig.model_validate(payload)
        self._media_config = cfg
        self._rebuild_service_buttons(cfg.services)
        self._apply_profile_settings(cfg)

    def _on_view_destroyed(self, *args) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        """Очистка таймеров, координатора, SMTC-моста и отписка от шины EventBus."""
        super().cleanup()
        try:
            self._state_poll_timer.stop()
        except Exception:
            pass
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.media_config_updated, self._on_media_config_updated),
                (bus.media_auth_updated, self.reload_page),
                (bus.media_state_changed, self._on_hub_state_changed),
                (bus.media_sessions_updated, self._on_sessions_updated),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
        if getattr(self, "_owns_coordinator", False) and getattr(self, "_coordinator", None) is not None:
            try:
                self._coordinator.cleanup()
            except Exception:
                pass
        if getattr(self, "_owns_smtc_bridge", False) and getattr(self, "_smtc_bridge", None) is not None:
            try:
                self._smtc_bridge.cleanup()
            except Exception:
                pass


YouTubeView = MediaHubView

__all__ = [
    "MediaHubView",
    "YouTubeView",
    "DuckDockWebPage",
    "HAS_WEBENGINE",
    "YOUTUBE_QSS",
]
