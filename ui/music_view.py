"""
Представление модуля «Музыка» (SMTC Now Playing) для оболочки DuckMain.
Изолировано от modules/media через EventBus (Sibling Isolation).
"""
from __future__ import annotations

import base64
import warnings
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_GLOW,
    ACCENT_BLUE_HOVER,
    ACCENT_BLUE_PRESSED,
    ACCENT_CYAN,
    RADIUS_LG,
    RADIUS_MD,
    TOUCH_MIN_SIZE,
    apply_touch_scroll,
    get_theme,
)
from core.ui_base import TouchModuleView

__all__ = ["MusicView", "build_music_qss"]


def build_music_qss(theme_name: str = "obsidian") -> str:
    """Сгенерировать QSS для MusicView (Dark Obsidian / DuckMain) без sticky :hover."""
    pal = get_theme(theme_name)
    return f"""
QWidget#duckmain_music_view {{
    background: {pal.wallpaper_gradient};
}}

QLabel#music_header_title {{
    color: {pal.text_primary};
    font-size: 16px;
    font-weight: 700;
    background: transparent;
}}

QFrame.media-card {{
    background-color: {pal.surface_2};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_LG}px;
    padding: 16px;
}}

QLabel#media_np_cover {{
    background-color: {pal.surface_1};
    color: {ACCENT_CYAN};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_LG}px;
    font-size: 48px;
}}

QLabel#media_np_title {{
    color: {pal.text_primary};
    font-size: 20px;
    font-weight: bold;
    background: transparent;
}}

QLabel#media_np_artist {{
    color: {pal.text_secondary};
    font-size: 14px;
    background: transparent;
}}

QLabel#media_smtc_sessions_title {{
    color: {pal.text_secondary};
    font-size: 12px;
    font-weight: bold;
    letter-spacing: 0.5px;
    background: transparent;
}}

QLabel#media_no_sessions {{
    color: {pal.text_muted};
    font-size: 13px;
    padding: 8px 0;
    background: transparent;
}}

QPushButton.np-ctrl-btn {{
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_2};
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
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: bold;
    min-height: {TOUCH_MIN_SIZE}px;
    min-width: {TOUCH_MIN_SIZE}px;
    text-align: left;
}}

QPushButton.source-chip-btn:pressed {{
    background-color: {pal.surface_pressed};
}}

QPushButton.source-chip-btn:checked,
QPushButton.source-chip-btn[active="true"] {{
    background-color: {ACCENT_BLUE_HOVER};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QLabel.source-badge {{
    background-color: {pal.surface_1};
    color: {ACCENT_CYAN};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: bold;
}}
"""


class MusicView(TouchModuleView):
    """Экран «Музыка» (SMTC Now Playing): обложка, транспорт, источник и список сессий."""

    def __init__(
        self,
        theme_name: str = "obsidian",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("duckmain_music_view")
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._theme_name: str = theme_name
        self._hub_state: Dict[str, Any] = {}
        self._embedded_sources: List[Dict[str, Any]] = []
        self._smtc_sessions: List[Any] = []
        self._selected_source: str = "auto"
        self._session_buttons: List[QPushButton] = []
        self._is_cleaned_up: bool = False

        self._init_ui()
        self.apply_theme(self._theme_name)
        self.retranslate_ui()

        bus.media_state_changed.connect(self._on_hub_state_changed)
        bus.media_sessions_updated.connect(self._on_sessions_updated)
        bus.embedded_sources_updated.connect(self._on_embedded_sources_updated)
        bus.media_source_selected.connect(self._on_media_source_selected)
        bus.language_changed.connect(self._on_language_changed)
        bus.theme_changed.connect(self.apply_theme)

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 14, 16, 14)
        root_layout.setSpacing(12)

        # Верхняя панель с заголовком
        header_bar = QHBoxLayout()
        header_bar.setSpacing(10)

        self.lbl_header_title = QLabel("", self)
        self.lbl_header_title.setObjectName("music_header_title")
        self.lbl_header_title.setFocusPolicy(Qt.NoFocus)
        header_bar.addWidget(self.lbl_header_title)
        header_bar.addStretch()

        root_layout.addLayout(header_bar)

        # Верхняя карточка трека
        hero_card = QFrame(self)
        hero_card.setProperty("class", "media-card")
        hero_card.setFocusPolicy(Qt.NoFocus)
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
        self.lbl_np_source_badge = QLabel("", hero_card)
        self.lbl_np_source_badge.setProperty("class", "source-badge")
        self.lbl_np_source_badge.setFocusPolicy(Qt.NoFocus)
        badge_row.addWidget(self.lbl_np_source_badge)
        badge_row.addStretch()
        info_col.addLayout(badge_row)

        self.lbl_np_title = QLabel("", hero_card)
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
        sessions_card = QFrame(self)
        sessions_card.setProperty("class", "media-card")
        sessions_card.setFocusPolicy(Qt.NoFocus)
        sessions_layout = QVBoxLayout(sessions_card)
        sessions_layout.setContentsMargins(16, 12, 16, 12)
        sessions_layout.setSpacing(10)

        header_row = QHBoxLayout()
        self.lbl_smtc_sessions_title = QLabel("", sessions_card)
        self.lbl_smtc_sessions_title.setObjectName("media_smtc_sessions_title")
        self.lbl_smtc_sessions_title.setFocusPolicy(Qt.NoFocus)
        header_row.addWidget(self.lbl_smtc_sessions_title)
        header_row.addStretch()

        self.btn_source_auto = QPushButton("", sessions_card)
        self.btn_source_auto.setProperty("class", "source-chip-btn")
        self.btn_source_auto.setFocusPolicy(Qt.NoFocus)
        self.btn_source_auto.setCheckable(True)
        self.btn_source_auto.setChecked(True)
        self.btn_source_auto.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_source_auto.clicked.connect(lambda: self._select_media_source("auto"))
        header_row.addWidget(self.btn_source_auto)

        self.btn_source_embedded = QPushButton("", sessions_card)
        self.btn_source_embedded.setProperty("class", "source-chip-btn")
        self.btn_source_embedded.setFocusPolicy(Qt.NoFocus)
        self.btn_source_embedded.setCheckable(True)
        self.btn_source_embedded.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_source_embedded.clicked.connect(lambda: self._select_media_source("embedded"))
        header_row.addWidget(self.btn_source_embedded)

        sessions_layout.addLayout(header_row)

        self.lbl_no_sessions = QLabel("", sessions_card)
        self.lbl_no_sessions.setObjectName("media_no_sessions")
        self.lbl_no_sessions.setFocusPolicy(Qt.NoFocus)
        sessions_layout.addWidget(self.lbl_no_sessions)

        scroll = QScrollArea(sessions_card)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.setStyleSheet("background: transparent;")
        apply_touch_scroll(scroll)

        sessions_container = QWidget(scroll)
        sessions_container.setFocusPolicy(Qt.NoFocus)
        sessions_container.setStyleSheet("background: transparent;")
        self._smtc_sessions_layout = QVBoxLayout(sessions_container)
        self._smtc_sessions_layout.setContentsMargins(0, 0, 0, 0)
        self._smtc_sessions_layout.setSpacing(6)
        self._smtc_sessions_layout.addStretch()

        scroll.setWidget(sessions_container)
        sessions_layout.addWidget(scroll, stretch=1)

        root_layout.addWidget(sessions_card, stretch=1)

    def _select_media_source(self, source_id: str) -> None:
        self._selected_source = source_id
        self._update_source_buttons_checked()
        bus.media_source_selected.emit(source_id)

    def _on_media_source_selected(self, source_id: str) -> None:
        if isinstance(source_id, str) and source_id != self._selected_source:
            self._selected_source = source_id
            self._update_source_buttons_checked()

    def _update_source_buttons_checked(self) -> None:
        self.btn_source_auto.setChecked(self._selected_source == "auto")
        self.btn_source_embedded.setChecked(self._selected_source == "embedded")
        for btn in self._session_buttons:
            full_src = btn.property("full_source_id")
            if not full_src:
                sid = btn.property("session_id")
                full_src = f"smtc:{sid}"
            btn.setChecked(self._selected_source == full_src)

    def _on_hub_state_changed(self, state: dict) -> None:
        if not isinstance(state, dict):
            return
        self._hub_state = dict(state)
        self._render_now_playing()

    def _render_now_playing(self) -> None:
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
        self._smtc_sessions = list(sessions) if sessions else []
        self._rebuild_sessions_list()

    def _on_embedded_sources_updated(self, sources: list) -> None:
        self._embedded_sources = [dict(s) for s in (sources or []) if isinstance(s, dict)]
        self._rebuild_sessions_list()

    def _rebuild_sessions_list(self) -> None:
        while self._smtc_sessions_layout.count():
            item = self._smtc_sessions_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._session_buttons.clear()

        has_sources = len(self._embedded_sources) > 0 or len(self._smtc_sessions) > 0
        self.lbl_no_sessions.setVisible(not has_sources)

        for emb in self._embedded_sources:
            emb_id = str(emb.get("id") or "").strip()
            if not emb_id:
                continue
            full_src = str(emb.get("source_id") or f"embedded:{emb_id}")
            display_name = str(emb.get("name") or emb_id)
            is_playing = bool(emb.get("is_playing", False))
            status_label = t("media.smtc.playing") if is_playing else t("media.smtc.paused")
            btn = QPushButton(f"{display_name}  •  {status_label}", self)
            btn.setProperty("class", "source-chip-btn")
            btn.setProperty("session_id", emb_id)
            btn.setProperty("full_source_id", full_src)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setCheckable(True)
            btn.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
            btn.setChecked(self._selected_source == full_src)
            btn.clicked.connect(lambda _checked=False, s=full_src: self._select_media_source(s))
            self._smtc_sessions_layout.addWidget(btn)
            self._session_buttons.append(btn)

        for sess in self._smtc_sessions:
            if isinstance(sess, dict):
                sid = sess.get("session_id", "")
                display_name = sess.get("display_name", sid)
                is_playing = bool(sess.get("is_playing", False))
            else:
                sid = getattr(sess, "session_id", "")
                display_name = getattr(sess, "display_name", sid)
                is_playing = bool(getattr(sess, "is_playing", False))

            full_src = f"smtc:{sid}"
            status_label = t("media.smtc.playing") if is_playing else t("media.smtc.paused")
            btn = QPushButton(f"{display_name}  •  {status_label}", self)
            btn.setProperty("class", "source-chip-btn")
            btn.setProperty("session_id", sid)
            btn.setProperty("full_source_id", full_src)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setCheckable(True)
            btn.setMinimumSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
            btn.setChecked(self._selected_source == full_src)
            btn.clicked.connect(lambda _checked=False, s=full_src: self._select_media_source(s))
            self._smtc_sessions_layout.addWidget(btn)
            self._session_buttons.append(btn)

        self._smtc_sessions_layout.addStretch()

    def _on_language_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def apply_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        self.setStyleSheet(build_music_qss(theme_name))

    def retranslate_ui(self) -> None:
        self.lbl_header_title.setText(t("duckmain.music.title"))
        self.btn_np_prev.setToolTip(t("media.player.prev"))
        self.btn_np_next.setToolTip(t("media.player.next"))
        self.lbl_smtc_sessions_title.setText(t("media.smtc.sessions_title"))
        self.btn_source_auto.setText(t("media.hub.auto_source"))
        self.btn_source_embedded.setText(t("media.hub.source_embedded"))
        self.lbl_no_sessions.setText(t("media.smtc.no_sessions"))
        self._render_now_playing()
        self._rebuild_sessions_list()

    def cleanup(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.media_state_changed, self._on_hub_state_changed),
                (bus.media_sessions_updated, self._on_sessions_updated),
                (bus.embedded_sources_updated, self._on_embedded_sources_updated),
                (bus.media_source_selected, self._on_media_source_selected),
                (bus.language_changed, self._on_language_changed),
                (bus.theme_changed, self.apply_theme),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
        super().cleanup()
