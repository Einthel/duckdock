"""
Левая секция DeckInteractivePanel: мультимедийный пульт (DeckLeftSection, 280x216 px).
Инвариант: Qt.NoFocus.
"""
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_CYAN,
    BORDER_SURFACE_2,
    RADIUS_MD,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
)
from core.widgets.marquee_label import MarqueeLabel


class DeckLeftSection(QFrame):
    """
    Левая секция DeckInteractivePanel (280x216 px).
    Медиа-пульт: обложка 48x48, бегущая строка MarqueeLabel, подпись, кнопки ⏮ ⏯ ⏭.
    Инвариант: Qt.NoFocus.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DeckLeftSection")
        self.setFixedSize(280, 216)
        self.setFocusPolicy(Qt.NoFocus)

        self._is_playing = False
        self._eventbus_connected = False

        self._init_ui()
        self._subscribe_eventbus()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        # Верхняя информационная зона
        info_layout = QHBoxLayout()
        info_layout.setSpacing(10)

        # Обложка / иконка 48x48
        self.lbl_cover = QLabel("🎵", self)
        self.lbl_cover.setFixedSize(48, 48)
        self.lbl_cover.setAlignment(Qt.AlignCenter)
        self.lbl_cover.setFocusPolicy(Qt.NoFocus)
        self.lbl_cover.setStyleSheet(
            f"background-color: {SURFACE_2_CARD}; border: 1px solid {BORDER_SURFACE_2}; border-radius: {RADIUS_MD}px; font-size: 20px;"
        )
        info_layout.addWidget(self.lbl_cover)

        # Текстовый блок (трек + артист)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        text_layout.setAlignment(Qt.AlignVCenter)

        self.lbl_title = MarqueeLabel(t("deck.interactive.media_default"), self)
        self.lbl_title.setStyleSheet(f"color: {TEXT_PRIMARY_HIGH}; font-size: 13px; font-weight: bold;")
        text_layout.addWidget(self.lbl_title)

        self.lbl_artist = QLabel(t("deck.interactive.media_waiting"), self)
        self.lbl_artist.setFocusPolicy(Qt.NoFocus)
        self.lbl_artist.setStyleSheet(f"color: {TEXT_SECONDARY_MED}; font-size: 11px;")
        text_layout.addWidget(self.lbl_artist)

        info_layout.addLayout(text_layout)
        layout.addLayout(info_layout)

        # Органы управления (⏮ ⏯ ⏭)
        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(8)
        ctrl_layout.setAlignment(Qt.AlignCenter)

        btn_style = f"""
            QPushButton {{
                background-color: {SURFACE_2_CARD};
                color: {TEXT_PRIMARY_HIGH};
                border: 1px solid {BORDER_SURFACE_2};
                border-radius: 10px;
                font-size: 16px;
            }}
            QPushButton:pressed {{
                background-color: {SURFACE_3_HOVER};
                border-color: {ACCENT_CYAN};
            }}
        """

        self.btn_prev = QPushButton("⏮", self)
        self.btn_prev.setFixedSize(44, 44)
        self.btn_prev.setFocusPolicy(Qt.NoFocus)
        self.btn_prev.setStyleSheet(btn_style)
        self.btn_prev.clicked.connect(lambda: bus.media_action_requested.emit("prev"))
        ctrl_layout.addWidget(self.btn_prev)

        self.btn_play = QPushButton("⏯", self)
        self.btn_play.setFixedSize(44, 44)
        self.btn_play.setFocusPolicy(Qt.NoFocus)
        self.btn_play.setStyleSheet(btn_style)
        self.btn_play.clicked.connect(lambda: bus.media_action_requested.emit("toggle_play"))
        ctrl_layout.addWidget(self.btn_play)

        self.btn_next = QPushButton("⏭", self)
        self.btn_next.setFixedSize(44, 44)
        self.btn_next.setFocusPolicy(Qt.NoFocus)
        self.btn_next.setStyleSheet(btn_style)
        self.btn_next.clicked.connect(lambda: bus.media_action_requested.emit("next"))
        ctrl_layout.addWidget(self.btn_next)

        layout.addLayout(ctrl_layout)

    def _subscribe_eventbus(self) -> None:
        if not self._eventbus_connected:
            bus.media_state_changed.connect(self._on_media_state_changed)
            self._eventbus_connected = True

    def _unsubscribe_eventbus(self) -> None:
        if self._eventbus_connected:
            try:
                bus.media_state_changed.disconnect(self._on_media_state_changed)
            except Exception:
                pass
            self._eventbus_connected = False

    def _on_media_state_changed(self, state: dict) -> None:
        title = state.get("title", "")
        artist = state.get("artist", "")
        source_app = state.get("source_app", "")
        self._is_playing = bool(state.get("is_playing", False))

        if title:
            self.lbl_title.set_track_text(title)
        if artist and source_app:
            self.lbl_artist.setText(f"{artist} · {source_app}")
        elif artist:
            self.lbl_artist.setText(artist)
        elif source_app:
            self.lbl_artist.setText(source_app)

        if title and source_app:
            self.setToolTip(f"{title} — {source_app}")
        elif title:
            self.setToolTip(title)

        self.btn_play.setText("⏸" if self._is_playing else "▶")

    def retranslate_ui(self) -> None:
        """Обновление текстовых меток при отсутствии активного трека."""
        if not self._is_playing:
            self.lbl_artist.setText(t("deck.interactive.media_waiting"))
            if not self.lbl_title.text() or self.lbl_title.text() in ("YouTube Music", "YouTube", ""):
                self.lbl_title.setText(t("deck.interactive.media_default"))

    def cleanup(self) -> None:
        """Очистка ресурсов и отписка от EventBus."""
        self._unsubscribe_eventbus()
        if hasattr(self.lbl_title, "_timer") and self.lbl_title._timer.isActive():
            self.lbl_title._timer.stop()
