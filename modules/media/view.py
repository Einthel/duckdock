"""
Тач-оптимизированный параметризованный веб-контейнер WebAppView (944x600)
для модулей YouTube, YouTube Music, Twitch и пользовательских веб-сервисов.
Поддерживает ленивую инициализацию QWebEngineView при первом открытии,
общий профиль Chromium на iGPU, адаптивный User-Agent для Google Accounts,
интеграцию с MediaService / MediaCoordinator и fallback без QtWebEngine.
"""
import json
from typing import Optional
import warnings

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import MediaConfig, load_config
from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_GLOW,
    ACCENT_BLUE_LIGHT,
    ACCENT_BLUE_PRESSED,
    BORDER_HOVER,
    BORDER_SURFACE_2,
    RADIUS_LG,
    RADIUS_MD,
    SURFACE_0_CANVAS,
    SURFACE_2_CARD,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
    TOUCH_MIN_SIZE,
)
from core.ui_base import TouchModuleView
from modules.media.coordinator import MediaCoordinator
from modules.media.interceptor import DESKTOP_CHROME_UA, FIREFOX_UA
from modules.media.models import WebAppSpec
from modules.media.service import MediaService
from modules.media.smtc_bridge import SmtcBridge
from modules.media.web_profile import (
    WebProfileManager,
    handle_trusted_certificate_error,
)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False

YOUTUBE_QSS = f"""
WebAppView {{
    background-color: {SURFACE_0_CANVAS};
}}

QLabel#media_header_title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 14px;
    font-weight: bold;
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
"""

if HAS_WEBENGINE:
    class DuckDockWebPage(QWebEnginePage):
        """
        Кастомный WebEnginePage:
        1. Перенаправляет всплывающие окна авторизации OAuth/Google в текущий web_view.
        2. Гарантирует бесшовную работу диалогов входа без потери сессии.
        """

        def __init__(self, profile, parent=None):
            super().__init__(profile, parent)
            self.certificateError.connect(handle_trusted_certificate_error)

        def createWindow(self, type_):
            return self
else:
    class DuckDockWebPage:
        pass


class WebAppView(TouchModuleView):
    """Параметризованный веб-контейнер с ленивой инициализацией QWebEngineView."""

    def __init__(
        self,
        spec: Optional[WebAppSpec] = None,
        media_service: Optional[MediaService] = None,
        parent: Optional[QWidget] = None,
        smtc_bridge: Optional[SmtcBridge] = None,
        coordinator: Optional[MediaCoordinator] = None,
    ) -> None:
        super().__init__(parent)
        self.setStyleSheet(YOUTUBE_QSS)

        try:
            self._media_config = load_config().media
        except Exception:
            self._media_config = MediaConfig()

        if spec is None:
            default_url = self._media_config.default_url or "https://music.youtube.com"
            spec = WebAppSpec(
                module_id="youtube",
                default_url=default_url,
                title_key="media.header.title",
                source_name="YouTube",
            )
        self._spec = spec

        self._current_media_state: dict = {
            "title": "",
            "artist": "",
            "is_playing": False,
            "source_app": self._spec.source_name,
            "module_id": self._spec.module_id,
        }
        self._hub_state: dict = {}
        self._is_loaded: bool = False
        self.web_view = None
        self.web_page = None

        self._media_service = media_service
        if media_service is not None:
            self._owns_smtc_bridge = False
            self._owns_coordinator = False
            self._smtc_bridge = media_service.smtc_bridge
            self._coordinator = media_service.coordinator
            self._media_service.register_embedded_source(
                self._spec.module_id,
                self._handle_media_action,
                display_name=self._spec.source_name,
            )
        else:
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
            self._coordinator.register_embedded_source(
                self._spec.module_id,
                self._handle_media_action,
                display_name=self._spec.source_name,
            )

        self._init_ui()
        self._apply_profile_settings(self._media_config)

        bus.media_config_updated.connect(self._on_media_config_updated)
        bus.media_auth_updated.connect(self.reload_page)
        self._owns_bus_hub_signals = self._media_service is None
        if self._owns_bus_hub_signals:
            bus.media_state_changed.connect(self._on_hub_state_changed)
            bus.media_refresh_requested.connect(self._on_media_refresh_requested)
            if self._owns_smtc_bridge:
                self._smtc_bridge.start()

        # Таймер создаётся, но запускается только при ленивой загрузке в ensure_loaded()
        self._state_poll_timer = QTimer(self)
        self._state_poll_timer.setInterval(1000)
        self._state_poll_timer.timeout.connect(self._poll_media_state)

    @property
    def spec(self) -> WebAppSpec:
        """Спецификация текущего веб-модуля."""
        return self._spec

    @property
    def is_loaded(self) -> bool:
        """Признак выполненной ленивой инициализации веб-движка."""
        return self._is_loaded

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Компактный заголовок без панели переключения сервисов
        quick_bar = QHBoxLayout()
        quick_bar.setSpacing(8)

        self.lbl_header = QLabel(self._resolve_header_title(), self)
        self.lbl_header.setObjectName("media_header_title")
        self.lbl_header.setFocusPolicy(Qt.NoFocus)
        quick_bar.addWidget(self.lbl_header)
        quick_bar.addStretch()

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

        self.btn_reload = QPushButton("🔄", self)
        self.btn_reload.setProperty("class", "reload-btn")
        self.btn_reload.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_reload.setFocusPolicy(Qt.NoFocus)
        self.btn_reload.setToolTip(t("media.player.reload_tooltip"))
        self.btn_reload.clicked.connect(self.reload_page)
        quick_bar.addWidget(self.btn_reload)

        layout.addLayout(quick_bar)

        # Контейнер Web / Fallback-плеера (до showEvent QWebEngineView не создаётся)
        self.web_page_container = QWidget(self)
        self.web_page_container.setFocusPolicy(Qt.NoFocus)
        self._web_layout = QVBoxLayout(self.web_page_container)
        self._web_layout.setContentsMargins(0, 0, 0, 0)
        self._web_layout.setSpacing(0)

        if not HAS_WEBENGINE:
            self._create_fallback_player(self._web_layout)

        layout.addWidget(self.web_page_container)
        self.retranslate_ui()

    def _resolve_header_title(self) -> str:
        if self._spec.custom_title:
            return self._spec.custom_title
        return t(self._spec.title_key)

    def ensure_loaded(self) -> None:
        """Ленивая инициализация QWebEngineView и старт таймера опроса при первом показе."""
        if self._is_loaded:
            return
        self._is_loaded = True

        if not HAS_WEBENGINE:
            return

        self.web_view = QWebEngineView(self.web_page_container)
        self.web_view.setFocusPolicy(Qt.NoFocus)
        profile = WebProfileManager.get_instance().get_profile()
        if profile:
            self.web_page = DuckDockWebPage(profile, self.web_view)
            self.web_view.setPage(self.web_page)
            WebProfileManager.get_instance().reload_cookies()

        self.web_view.settings().setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,
            False,
        )
        self.web_view.urlChanged.connect(self._on_url_changed)
        self.web_view.loadFinished.connect(
            lambda _ok: WebProfileManager.get_instance().reload_cookies()
        )
        self.web_view.setZoomFactor(self._media_config.zoom_factor)
        self.web_view.setUrl(QUrl(self._spec.default_url))
        self._web_layout.addWidget(self.web_view)
        self._state_poll_timer.start()

    def showEvent(self, event) -> None:
        """Активирует ленивую загрузку и помечает текущий модуль активным embedded-источником."""
        super().showEvent(event)
        self.ensure_loaded()
        if self._media_service is not None:
            self._media_service.set_active_embedded_source(self._spec.module_id)
        elif self._coordinator is not None:
            self._coordinator.set_active_embedded_source(self._spec.module_id)

    def _on_hub_state_changed(self, state: dict) -> None:
        """Кэширует последнее состояние трека при автономной работе без MediaService."""
        if isinstance(state, dict):
            self._hub_state = dict(state)

    def _on_media_refresh_requested(self) -> None:
        """Публикует актуальное состояние трека и список SMTC-сессий при работе без MediaService."""
        if self._hub_state:
            bus.media_state_changed.emit(dict(self._hub_state))
        if self._smtc_bridge is not None and hasattr(self._smtc_bridge, "get_sessions"):
            try:
                sessions = self._smtc_bridge.get_sessions() or []
            except Exception:
                sessions = []
            bus.media_sessions_updated.emit(list(sessions))

    def _create_fallback_player(self, parent_layout: QVBoxLayout) -> None:
        """Fallback плеер для окружений без установленного QtWebEngine."""
        card = QFrame(self)
        card.setProperty("class", "media-card")
        card.setFocusPolicy(Qt.NoFocus)
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(16)

        self.lbl_fallback_title = QLabel(t("media.fallback.title"), card)
        self.lbl_fallback_title.setObjectName("media_fallback_title")
        self.lbl_fallback_title.setFocusPolicy(Qt.NoFocus)
        card_layout.addWidget(self.lbl_fallback_title)

        self.lbl_fallback_subtitle = QLabel(t("media.fallback.subtitle"), card)
        self.lbl_fallback_subtitle.setObjectName("media_fallback_subtitle")
        self.lbl_fallback_subtitle.setFocusPolicy(Qt.NoFocus)
        card_layout.addWidget(self.lbl_fallback_subtitle)

        card_layout.addStretch()

        ctrl_layout = QHBoxLayout()
        ctrl_layout.addStretch()

        self.btn_prev = QPushButton("⏮", card)
        self.btn_prev.setProperty("class", "media-ctrl-btn")
        self.btn_prev.setFocusPolicy(Qt.NoFocus)
        self.btn_prev.setToolTip(t("media.player.prev"))
        self.btn_prev.clicked.connect(lambda: self._handle_media_action("prev"))
        ctrl_layout.addWidget(self.btn_prev)

        self.btn_play_fallback = QPushButton("▶", card)
        self.btn_play_fallback.setProperty("class", "media-ctrl-btn")
        self.btn_play_fallback.setFocusPolicy(Qt.NoFocus)
        self.btn_play_fallback.setToolTip(t("media.player.play"))
        self.btn_play_fallback.clicked.connect(lambda: self._handle_media_action("toggle_play"))
        ctrl_layout.addWidget(self.btn_play_fallback)

        self.btn_next = QPushButton("⏭", card)
        self.btn_next.setProperty("class", "media-ctrl-btn")
        self.btn_next.setFocusPolicy(Qt.NoFocus)
        self.btn_next.setToolTip(t("media.player.next"))
        self.btn_next.clicked.connect(lambda: self._handle_media_action("next"))
        ctrl_layout.addWidget(self.btn_next)

        ctrl_layout.addStretch()
        card_layout.addLayout(ctrl_layout)

        vol_layout = QHBoxLayout()
        self.lbl_vol = QLabel(t("media.fallback.volume_label"), card)
        self.lbl_vol.setObjectName("media_vol_label")
        self.lbl_vol.setFocusPolicy(Qt.NoFocus)
        vol_layout.addWidget(self.lbl_vol)

        vol_slider = QSlider(Qt.Horizontal, card)
        vol_slider.setRange(0, 100)
        vol_slider.setValue(70)
        vol_slider.setFocusPolicy(Qt.NoFocus)
        vol_layout.addWidget(vol_slider)

        card_layout.addLayout(vol_layout)
        parent_layout.addWidget(card)

    def retranslate_ui(self) -> None:
        """Обновление всех текстовых элементов интерфейса при смене языка."""
        if hasattr(self, "lbl_header"):
            self.lbl_header.setText(self._resolve_header_title())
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
            self.btn_play_fallback.setToolTip(
                t("media.player.pause") if is_playing else t("media.player.play")
            )

    def navigate(self, url: str) -> None:
        """Переход по URL с автоматической ленивой загрузкой WebEngine."""
        self.ensure_loaded()
        if HAS_WEBENGINE and self.web_view is not None:
            self.web_view.setUrl(QUrl(url))

    def reload_page(self) -> None:
        """Перезагрузка текущей страницы."""
        if HAS_WEBENGINE and self.web_view is not None:
            self.web_view.reload()

    def _on_url_changed(self, qurl: QUrl) -> None:
        """Адаптивное переключение User-Agent при переходе на шлюзы авторизации Google и Twitch."""
        host = qurl.host().lower()
        url_str = qurl.toString().lower()
        profile = WebProfileManager.get_instance().get_profile()
        if not profile:
            return
        if (
            "accounts.google" in host
            or "accounts.youtube" in host
            or "passport.twitch.tv" in host
            or "id.twitch.tv" in host
            or "twitch.tv/login" in url_str
        ):
            profile.setHttpUserAgent(FIREFOX_UA)
        else:
            ua_mode = getattr(self._media_config, "user_agent_mode", "chrome")
            profile.setHttpUserAgent(FIREFOX_UA if ua_mode == "firefox" else DESKTOP_CHROME_UA)

    def _poll_media_state(self) -> None:
        """Асинхронный опрос состояния воспроизведения через Chromium JS Bridge."""
        if HAS_WEBENGINE and self.web_view is not None and self.web_view.page():
            js_code = (
                "typeof window.__duckdock_get_media_state === 'function' "
                "? JSON.stringify(window.__duckdock_get_media_state()) : null;"
            )
            self.web_view.page().runJavaScript(js_code, 0, self._on_media_state_received)

    def _on_media_state_received(self, result) -> None:
        """Обработка ответа JS Bridge со статусом трека."""
        if isinstance(result, str):
            raw = result.strip()
            if not raw or raw == "null":
                return
            try:
                result = json.loads(raw)
            except (ValueError, TypeError):
                return
        if isinstance(result, dict) and "title" in result:
            state_payload = dict(result)
            if not state_payload.get("source_app"):
                state_payload["source_app"] = self._spec.source_name
            state_payload["module_id"] = self._spec.module_id
            self._current_media_state = state_payload
            if self._media_service is not None:
                self._media_service.update_embedded_state(
                    state_payload,
                    source_id=self._spec.module_id,
                )
            elif self._coordinator is not None:
                self._coordinator.update_embedded_state(
                    state_payload,
                    source_id=self._spec.module_id,
                )

    def _handle_media_action(self, action: str) -> None:
        """Управление воспроизведением (коллбэк для MediaCoordinator и fallback-кнопок)."""
        if HAS_WEBENGINE and self.web_view is not None and self.web_view.page():
            js_code = (
                "typeof window.__duckdock_media_action === 'function' "
                f"? window.__duckdock_media_action('{action}') : false;"
            )
            self.web_view.page().runJavaScript(js_code)
        else:
            if action in ("toggle_play", "play_pause"):
                is_playing = not self._current_media_state.get("is_playing", False)
                self._current_media_state["is_playing"] = is_playing
                if hasattr(self, "btn_play_fallback"):
                    self.btn_play_fallback.setText("⏸" if is_playing else "▶")
                if self._media_service is not None:
                    self._media_service.update_embedded_state(
                        self._current_media_state,
                        source_id=self._spec.module_id,
                    )
                elif self._coordinator is not None:
                    self._coordinator.update_embedded_state(
                        self._current_media_state,
                        source_id=self._spec.module_id,
                    )

    def _apply_profile_settings(self, cfg: MediaConfig) -> None:
        """Синхронизирует профиль WebProfileManager и масштаб страницы."""
        mgr = WebProfileManager.get_instance()
        mgr.set_adblock_enabled(cfg.adblock_enabled)
        mgr.set_user_agent_mode(cfg.user_agent_mode)
        if HAS_WEBENGINE and self.web_view is not None:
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
        self._apply_profile_settings(cfg)

    def _on_view_destroyed(self, *args) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        """Остановка таймеров, снятие регистрации embedded-источника и отписка от EventBus."""
        super().cleanup()
        try:
            self._state_poll_timer.stop()
        except Exception:
            pass

        if self._media_service is not None:
            try:
                self._media_service.unregister_embedded_source(self._spec.module_id)
            except Exception:
                pass
        elif self._coordinator is not None:
            try:
                self._coordinator.unregister_embedded_source(self._spec.module_id)
            except Exception:
                pass

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            signals_to_disconnect = [
                (bus.media_config_updated, self._on_media_config_updated),
                (bus.media_auth_updated, self.reload_page),
            ]
            if getattr(self, "_owns_bus_hub_signals", False):
                signals_to_disconnect.extend([
                    (bus.media_state_changed, self._on_hub_state_changed),
                    (bus.media_refresh_requested, self._on_media_refresh_requested),
                ])
            for sig, slot in signals_to_disconnect:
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


MediaHubView = WebAppView
YouTubeView = WebAppView

__all__ = [
    "WebAppView",
    "MediaHubView",
    "YouTubeView",
    "DuckDockWebPage",
    "HAS_WEBENGINE",
    "YOUTUBE_QSS",
]
