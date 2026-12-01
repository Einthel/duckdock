"""
DuckMain Dashboard Split View (944x600 px) для DuckDock.
Содержит разделённый экран (55% / 45%) с живыми виджетами:
- Now Playing (левая панель: обложка, трек, управление, аудиовыход)
- Quick Deck 2x2 (правая верхняя карточка: топ-4 макроса активного профиля)
- Telemetry & Peripherals (правая нижняя карточка: температуры CPU/GPU и заряд устройств)
Поддерживает Dual-Theme (Obsidian / DuckMain), горизонтальный свайп в HomeView,
реактивную локализацию (retranslate_ui) и безопасную очистку сигналов (cleanup).
"""
from __future__ import annotations

import base64
import os
import warnings
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import AppConfig
from core.event_bus import bus
from core.i18n import t
from core.theme import (
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SQUIRCLE_SM,
    TOUCH_MIN_SIZE,
    build_dashboard_card_qss,
    get_theme,
)
from core.ui_base import TouchModuleView
from modules.deck.action_dispatcher import DeckActionDispatcher
from modules.deck.models import DeckButtonConfig, DeckConfigLoader, DeckPageConfig, DeckRootConfig

__all__ = [
    "DashboardView",
    "NowPlayingCard",
    "QuickDeckCard",
    "TelemetryPeripheralsCard",
]

SWIPE_THRESHOLD_PX = 50
DEFAULT_DECK_CONFIG_PATH = "config/deck_config.json"

_CATEGORY_ICONS: Dict[str, str] = {
    "mouse": "🖱",
    "keyboard": "⌨",
    "headset": "🎧",
    "gamepad": "🎮",
    "other": "🔋",
}


def _build_dashboard_extra_qss(theme_name: str) -> str:
    """Сформировать дополнительные QSS-правила для виджетов DashboardView из токенов темы."""
    pal = get_theme(theme_name)
    return f"""
QLabel#dash_cover_art {{
    background-color: {pal.surface_1};
    color: {pal.text_secondary};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_LG}px;
    font-size: 46px;
}}
QLabel#dash_source_badge {{
    background-color: {pal.surface_3};
    color: {pal.text_secondary};
    border: 1px solid {pal.border_2};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#dash_track_title {{
    color: {pal.text_primary};
    font-size: 18px;
    font-weight: 700;
    background: transparent;
}}
QLabel#dash_track_artist {{
    color: {pal.text_secondary};
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}}
QProgressBar#dash_media_progress {{
    background-color: {pal.surface_1};
    border: none;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
}}
QProgressBar#dash_media_progress::chunk {{
    background-color: {pal.accent_blue};
    border-radius: 3px;
}}
QPushButton[dashTransport="true"] {{
    background-color: {pal.surface_3};
    color: {pal.text_primary};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_SQUIRCLE_SM}px;
    min-width: 56px;
    min-height: 52px;
    font-size: 20px;
    font-weight: 700;
}}
QPushButton[dashTransport="true"]:pressed {{
    background-color: {pal.surface_pressed};
    border-color: {pal.border_focus_neon};
}}
QPushButton[dashTransport="true"][primary="true"] {{
    background-color: {pal.accent_blue};
    color: {pal.text_primary};
    border-color: {pal.border_focus_neon};
}}
QPushButton#dash_audio_btn {{
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: 46px;
    padding: 6px 14px;
    font-size: 13px;
    font-weight: 600;
    text-align: left;
}}
QPushButton#dash_audio_btn:pressed {{
    background-color: {pal.surface_pressed};
    border-color: {pal.border_focus_neon};
}}
QPushButton[dashHeaderBtn="true"] {{
    background-color: transparent;
    color: {pal.text_secondary};
    border: 1px solid transparent;
    border-radius: {RADIUS_MD}px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton[dashHeaderBtn="true"]:pressed {{
    background-color: {pal.surface_3};
    color: {pal.text_primary};
    border-color: {pal.border_2};
}}
QPushButton[quickDeckBtn="true"] {{
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: 58px;
    padding: 8px 10px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton[quickDeckBtn="true"]:pressed {{
    background-color: {pal.surface_pressed};
    border-color: {pal.border_focus_neon};
}}
QPushButton[quickDeckBtn="true"][state="executing"] {{
    border: 2px solid {pal.accent_cyan};
}}
QPushButton[quickDeckBtn="true"][state="success"] {{
    border: 2px solid {pal.status_success};
}}
QPushButton[quickDeckBtn="true"][state="error"] {{
    border: 2px solid {pal.status_danger};
}}
QPushButton[quickDeckBtn="true"][empty="true"] {{
    color: {pal.text_muted};
    border-style: dashed;
}}
QFrame[tempPill="true"] {{
    background-color: {pal.surface_1};
    border: 1px solid {pal.border_2};
    border-radius: {RADIUS_MD}px;
    padding: 6px 10px;
}}
QLabel[tempValue="true"] {{
    color: {pal.text_primary};
    font-size: 18px;
    font-weight: 700;
    background: transparent;
}}
QLabel[tempValue="true"][state="ok"] {{
    color: {pal.status_info};
}}
QLabel[tempValue="true"][state="warn"] {{
    color: {pal.status_warning};
}}
QLabel[tempValue="true"][state="error"] {{
    color: {pal.status_danger};
}}
QLabel[periphItem="true"] {{
    background-color: {pal.surface_1};
    color: {pal.text_primary};
    border: 1px solid {pal.border_1};
    border-radius: {RADIUS_MD}px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
}}
QLabel[periphItem="true"][low="true"] {{
    color: {pal.status_danger};
    border-color: {pal.status_danger};
}}
"""


def _set_widget_state(widget: QWidget, prop: str, value: str) -> None:
    widget.setProperty(prop, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class NowPlayingCard(QFrame):
    """Левая карточка Dashboard (~55%): текущее медиа, транспорт и аудиовыход."""

    open_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_now_playing_card")
        self.setProperty("dashboardCard", "true")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._media_state: Dict[str, Any] = {}
        self._device_name: str = ""
        self._volume_level: float = 1.0
        self._is_muted: bool = False
        self._press_pos: Optional[QPointF] = None

        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Верхняя строка: заголовок + источник + кнопка открытия
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.lbl_card_title = QLabel(self)
        self.lbl_card_title.setProperty("dashboardTitle", "true")
        self.lbl_card_title.setFocusPolicy(Qt.NoFocus)
        header.addWidget(self.lbl_card_title)

        self.lbl_source = QLabel(self)
        self.lbl_source.setObjectName("dash_source_badge")
        self.lbl_source.setFocusPolicy(Qt.NoFocus)
        self.lbl_source.hide()
        header.addWidget(self.lbl_source)

        header.addStretch(1)

        self.btn_open_media = QPushButton(self)
        self.btn_open_media.setProperty("dashHeaderBtn", "true")
        self.btn_open_media.setFocusPolicy(Qt.NoFocus)
        self.btn_open_media.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_open_media.clicked.connect(self.open_requested.emit)
        header.addWidget(self.btn_open_media)

        root.addLayout(header)

        # Центральная область: обложка + название трека / исполнитель
        center = QVBoxLayout()
        center.setContentsMargins(0, 4, 0, 4)
        center.setSpacing(12)
        center.setAlignment(Qt.AlignCenter)

        self.lbl_cover = QLabel("🎵", self)
        self.lbl_cover.setObjectName("dash_cover_art")
        self.lbl_cover.setFixedSize(QSize(156, 156))
        self.lbl_cover.setAlignment(Qt.AlignCenter)
        self.lbl_cover.setFocusPolicy(Qt.NoFocus)
        center.addWidget(self.lbl_cover, alignment=Qt.AlignHCenter)

        self.lbl_title = QLabel(self)
        self.lbl_title.setObjectName("dash_track_title")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setMaximumHeight(52)
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        center.addWidget(self.lbl_title)

        self.lbl_artist = QLabel(self)
        self.lbl_artist.setObjectName("dash_track_artist")
        self.lbl_artist.setAlignment(Qt.AlignCenter)
        self.lbl_artist.setWordWrap(False)
        self.lbl_artist.setFocusPolicy(Qt.NoFocus)
        center.addWidget(self.lbl_artist)

        root.addLayout(center, stretch=1)

        # Полоса статуса воспроизведения
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setObjectName("dash_media_progress")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFocusPolicy(Qt.NoFocus)
        root.addWidget(self.progress_bar)

        # Кнопки управления воспроизведением
        controls = QHBoxLayout()
        controls.setContentsMargins(0, 4, 0, 4)
        controls.setSpacing(18)
        controls.setAlignment(Qt.AlignCenter)

        self.btn_prev = QPushButton("⏮", self)
        self.btn_prev.setProperty("dashTransport", "true")
        self.btn_prev.setFocusPolicy(Qt.NoFocus)
        self.btn_prev.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_prev.setFixedSize(QSize(68, 54))
        self.btn_prev.clicked.connect(lambda: bus.media_action_requested.emit("prev"))
        controls.addWidget(self.btn_prev)

        self.btn_play_pause = QPushButton("▶", self)
        self.btn_play_pause.setProperty("dashTransport", "true")
        self.btn_play_pause.setProperty("primary", "true")
        self.btn_play_pause.setFocusPolicy(Qt.NoFocus)
        self.btn_play_pause.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_play_pause.setFixedSize(QSize(84, 54))
        self.btn_play_pause.clicked.connect(lambda: bus.media_action_requested.emit("toggle_play"))
        controls.addWidget(self.btn_play_pause)

        self.btn_next = QPushButton("⏭", self)
        self.btn_next.setProperty("dashTransport", "true")
        self.btn_next.setFocusPolicy(Qt.NoFocus)
        self.btn_next.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_next.setFixedSize(QSize(68, 54))
        self.btn_next.clicked.connect(lambda: bus.media_action_requested.emit("next"))
        controls.addWidget(self.btn_next)

        root.addLayout(controls)

        # Кнопка быстрого переключения аудиовыхода
        self.btn_audio_output = QPushButton(self)
        self.btn_audio_output.setObjectName("dash_audio_btn")
        self.btn_audio_output.setFocusPolicy(Qt.NoFocus)
        self.btn_audio_output.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_audio_output.clicked.connect(self._on_audio_switch_clicked)
        root.addWidget(self.btn_audio_output)

    def _on_audio_switch_clicked(self) -> None:
        bus.audio_command_requested.emit(
            {"target": "device", "command": "toggle_device", "result": {}}
        )

    def update_media_state(self, state: dict) -> None:
        if not isinstance(state, dict):
            return
        self._media_state = dict(state)
        self._render_media()

    def update_playback_device(self, device_name: str, _device_id: str = "") -> None:
        self._device_name = (device_name or "").strip()
        self._render_audio_button()

    def update_master_volume(self, level: float, is_muted: bool) -> None:
        self._volume_level = max(0.0, min(1.0, float(level)))
        self._is_muted = bool(is_muted)
        self._render_audio_button()

    def _render_media(self) -> None:
        title = str(self._media_state.get("title") or "").strip()
        artist = str(self._media_state.get("artist") or "").strip()
        source_app = str(self._media_state.get("source_app") or "").strip()
        is_playing = bool(self._media_state.get("is_playing", False))
        thumb_b64 = self._media_state.get("thumbnail_b64") or ""

        if title:
            self.lbl_title.setText(title)
            self.lbl_artist.setText(artist or (t("duckmain.dashboard.playing") if is_playing else t("duckmain.dashboard.paused")))
        else:
            self.lbl_title.setText(t("duckmain.dashboard.no_media"))
            self.lbl_artist.setText(t("duckmain.dashboard.no_media_hint"))

        if source_app:
            self.lbl_source.setText(source_app)
            self.lbl_source.show()
        else:
            self.lbl_source.hide()

        self.btn_play_pause.setText("⏸" if is_playing else "▶")
        self.progress_bar.setValue(62 if is_playing else (25 if title else 0))

        self._render_cover(thumb_b64)

    def _render_cover(self, thumb_b64: str) -> None:
        if thumb_b64:
            try:
                raw = base64.b64decode(thumb_b64)
                pix = QPixmap()
                if pix.loadFromData(raw) and not pix.isNull():
                    scaled = pix.scaled(
                        self.lbl_cover.size(),
                        Qt.KeepAspectRatioByExpanding,
                        Qt.SmoothTransformation,
                    )
                    self.lbl_cover.setPixmap(scaled)
                    self.lbl_cover.setText("")
                    return
            except Exception:
                pass
        self.lbl_cover.setPixmap(QPixmap())
        self.lbl_cover.setText("🎵")

    def _render_audio_button(self) -> None:
        dev = self._device_name or t("duckmain.dashboard.audio_default")
        dev_short = dev if len(dev) <= 26 else f"{dev[:24]}…"
        icon = "🔇" if self._is_muted else "🔊"
        vol_suffix = t("duckmain.dashboard.audio_mute") if self._is_muted else f"{int(round(self._volume_level * 100))}%"
        label = t("duckmain.dashboard.audio_output", device=dev_short)
        self.btn_audio_output.setText(f"{icon}  {label}  •  {vol_suffix}")

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press_pos = QPointF(event.globalPosition())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            delta = event.globalPosition() - self._press_pos
            self._press_pos = None
            if abs(delta.x()) < 16 and abs(delta.y()) < 16:
                self.open_requested.emit()
        super().mouseReleaseEvent(event)

    def retranslate_ui(self) -> None:
        self.lbl_card_title.setText(t("duckmain.dashboard.now_playing_title"))
        self.btn_open_media.setText(f"{t('duckmain.dashboard.open_media')} ›")
        self.btn_prev.setToolTip(t("duckmain.dashboard.prev_tooltip"))
        self.btn_play_pause.setToolTip(t("duckmain.dashboard.play_pause_tooltip"))
        self.btn_next.setToolTip(t("duckmain.dashboard.next_tooltip"))
        self.btn_audio_output.setToolTip(t("duckmain.dashboard.audio_switch_tooltip"))
        self._render_media()
        self._render_audio_button()


class QuickDeckCard(QFrame):
    """Правая верхняя карточка Dashboard (~45%): сетка 2x2 быстрых макросов DuckDeck."""

    open_requested = Signal()

    def __init__(
        self,
        deck_config_path: str = DEFAULT_DECK_CONFIG_PATH,
        dispatcher: Optional[DeckActionDispatcher] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("dash_quick_deck_card")
        self.setProperty("dashboardCard", "true")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._deck_config_path = deck_config_path
        self._dispatcher = dispatcher or DeckActionDispatcher(parent=self)
        self._root_config: DeckRootConfig = DeckConfigLoader.get_default_config()
        self._active_page_id: str = "default"
        self._buttons_cfg: List[Optional[DeckButtonConfig]] = [None, None, None, None]
        self._slot_buttons: List[QPushButton] = []
        self._is_cleaned_up: bool = False

        self._dispatcher.action_started.connect(self._on_action_started)
        self._dispatcher.action_finished.connect(self._on_action_finished)

        self._init_ui()
        self.reload_config()
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.lbl_title = QLabel(self)
        self.lbl_title.setProperty("dashboardTitle", "true")
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        header.addWidget(self.lbl_title)

        header.addStretch(1)

        self.btn_open_deck = QPushButton(self)
        self.btn_open_deck.setProperty("dashHeaderBtn", "true")
        self.btn_open_deck.setFocusPolicy(Qt.NoFocus)
        self.btn_open_deck.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_open_deck.clicked.connect(self.open_requested.emit)
        header.addWidget(self.btn_open_deck)

        root.addLayout(header)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        for idx in range(4):
            btn = QPushButton(self)
            btn.setProperty("quickDeckBtn", "true")
            btn.setProperty("state", "idle")
            btn.setProperty("empty", "true")
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setAttribute(Qt.WA_AcceptTouchEvents, True)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            btn.clicked.connect(lambda _checked=False, i=idx: self._on_slot_clicked(i))
            self._slot_buttons.append(btn)
            grid.addWidget(btn, idx // 2, idx % 2)

        root.addLayout(grid, stretch=1)

    def reload_config(self) -> None:
        try:
            cfg = DeckConfigLoader.load_from_file(self._deck_config_path)
            if not cfg.pages:
                cfg = DeckConfigLoader.get_default_config()
        except Exception:
            cfg = DeckConfigLoader.get_default_config()

        self._root_config = cfg
        self._dispatcher.simulation_mode = getattr(cfg, "simulation_mode", False)

        pages = [p for p in cfg.pages if len(p.buttons) > 0] or cfg.pages
        target_id = cfg.active_profile or (pages[0].id if pages else "default")
        if pages and not any(p.id == target_id for p in pages):
            target_id = pages[0].id
        self.set_active_page(target_id)

    def set_active_page(self, page_id: str) -> None:
        self._active_page_id = page_id
        page: Optional[DeckPageConfig] = next(
            (p for p in self._root_config.pages if p.id == page_id),
            self._root_config.pages[0] if self._root_config.pages else None,
        )
        buttons = sorted(page.buttons, key=lambda b: b.slot_index) if page else []
        self._buttons_cfg = [buttons[i] if i < len(buttons) else None for i in range(4)]
        self._render_slots()

    def _render_slots(self) -> None:
        for idx, btn in enumerate(self._slot_buttons):
            cfg = self._buttons_cfg[idx]
            if cfg is None or (not cfg.title and not cfg.icon):
                btn.setIcon(QIcon())
                btn.setText(f"— {t('duckmain.dashboard.quick_deck_empty')} {idx + 1}")
                btn.setEnabled(False)
                _set_widget_state(btn, "empty", "true")
                _set_widget_state(btn, "state", "idle")
            else:
                title_part = cfg.title or cfg.name or cfg.id
                icon_val = (cfg.icon or "").strip()
                if icon_val and os.path.isfile(icon_val):
                    btn.setIcon(QIcon(icon_val))
                    btn.setIconSize(QSize(22, 22))
                    label = title_part
                elif icon_val and ("/" in icon_val or "\\" in icon_val or icon_val.endswith((".svg", ".png", ".ico"))):
                    btn.setIcon(QIcon())
                    label = title_part
                else:
                    btn.setIcon(QIcon())
                    label = f"{icon_val} {title_part}".strip() if icon_val else title_part
                btn.setText(label if len(label) <= 18 else f"{label[:16]}…")
                btn.setEnabled(True)
                _set_widget_state(btn, "empty", "false")
                _set_widget_state(btn, "state", "idle")

    def _on_slot_clicked(self, idx: int) -> None:
        if not (0 <= idx < len(self._buttons_cfg)):
            return
        cfg = self._buttons_cfg[idx]
        if cfg is None:
            return
        self._dispatcher.dispatch(cfg.id, cfg.action, button_title=cfg.title)

    def _find_slot_by_button_id(self, button_id: str) -> Optional[QPushButton]:
        for idx, cfg in enumerate(self._buttons_cfg):
            if cfg is not None and cfg.id == button_id:
                return self._slot_buttons[idx]
        return None

    def _on_action_started(self, button_id: str) -> None:
        btn = self._find_slot_by_button_id(button_id)
        if btn is not None:
            _set_widget_state(btn, "state", "executing")

    def _on_action_finished(self, button_id: str, success: bool, _message: str) -> None:
        btn = self._find_slot_by_button_id(button_id)
        if btn is not None:
            _set_widget_state(btn, "state", "success" if success else "error")
            QTimer.singleShot(900, lambda b=btn: self._reset_slot_state(b))

    def _reset_slot_state(self, btn: QPushButton) -> None:
        if self._is_cleaned_up:
            return
        try:
            _set_widget_state(btn, "state", "idle")
        except RuntimeError:
            pass

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t("duckmain.dashboard.quick_deck_title"))
        self.btn_open_deck.setText(f"{t('duckmain.dashboard.quick_deck_open')} ›")
        self._render_slots()

    def cleanup(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (self._dispatcher.action_started, self._on_action_started),
                (self._dispatcher.action_finished, self._on_action_finished),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass


class TelemetryPeripheralsCard(QFrame):
    """Правая нижняя карточка Dashboard (~45%): температуры CPU/GPU и заряд периферии."""

    open_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_telemetry_card")
        self.setProperty("dashboardCard", "true")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._cpu_temp: Optional[float] = None
        self._gpu_temp: Optional[float] = None
        self._devices: List[Dict[str, Any]] = []
        self._press_pos: Optional[QPointF] = None

        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.lbl_title = QLabel(self)
        self.lbl_title.setProperty("dashboardTitle", "true")
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        header.addWidget(self.lbl_title)

        header.addStretch(1)

        self.btn_open_sensors = QPushButton(self)
        self.btn_open_sensors.setProperty("dashHeaderBtn", "true")
        self.btn_open_sensors.setFocusPolicy(Qt.NoFocus)
        self.btn_open_sensors.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_open_sensors.clicked.connect(self.open_requested.emit)
        header.addWidget(self.btn_open_sensors)

        root.addLayout(header)

        # Строка температур CPU и GPU
        temps_row = QHBoxLayout()
        temps_row.setContentsMargins(0, 0, 0, 0)
        temps_row.setSpacing(10)

        self.cpu_pill, self.lbl_cpu_caption, self.lbl_cpu_val = self._create_temp_pill()
        self.gpu_pill, self.lbl_gpu_caption, self.lbl_gpu_val = self._create_temp_pill()
        temps_row.addWidget(self.cpu_pill, stretch=1)
        temps_row.addWidget(self.gpu_pill, stretch=1)

        root.addLayout(temps_row)

        # Список периферийных устройств (до 2 строк/чипов)
        self.periph_container = QVBoxLayout()
        self.periph_container.setContentsMargins(0, 0, 0, 0)
        self.periph_container.setSpacing(6)

        self.lbl_periph_empty = QLabel(self)
        self.lbl_periph_empty.setProperty("dashboardSubtitle", "true")
        self.lbl_periph_empty.setFocusPolicy(Qt.NoFocus)
        self.periph_container.addWidget(self.lbl_periph_empty)

        self._periph_labels: List[QLabel] = []
        for _ in range(2):
            lbl = QLabel(self)
            lbl.setProperty("periphItem", "true")
            lbl.setProperty("low", "false")
            lbl.setFocusPolicy(Qt.NoFocus)
            lbl.hide()
            self._periph_labels.append(lbl)
            self.periph_container.addWidget(lbl)

        root.addLayout(self.periph_container, stretch=1)

    def _create_temp_pill(self) -> Tuple[QFrame, QLabel, QLabel]:
        pill = QFrame(self)
        pill.setProperty("tempPill", "true")
        pill.setFocusPolicy(Qt.NoFocus)

        lay = QHBoxLayout(pill)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(6)

        cap = QLabel(pill)
        cap.setProperty("dashboardSubtitle", "true")
        cap.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(cap)

        lay.addStretch(1)

        val = QLabel(pill)
        val.setProperty("tempValue", "true")
        val.setProperty("state", "ok")
        val.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(val)

        return pill, cap, val

    def update_sensors(self, data: dict) -> None:
        if not isinstance(data, dict):
            return
        self._cpu_temp = self._parse_temp(data.get("cpu_temp"))
        self._gpu_temp = self._parse_temp(data.get("gpu_temp"))
        self._render_temps()

    def update_peripherals(self, devices: list) -> None:
        if not isinstance(devices, list):
            return
        self._devices = [d for d in devices if isinstance(d, dict)]
        self._render_peripherals()

    @staticmethod
    def _parse_temp(val: Any) -> Optional[float]:
        if val is None:
            return None
        try:
            f = float(val)
            return f if f > 0 else None
        except (TypeError, ValueError):
            return None

    def _render_temps(self) -> None:
        for lbl, val in ((self.lbl_cpu_val, self._cpu_temp), (self.lbl_gpu_val, self._gpu_temp)):
            if val is None:
                lbl.setText(t("duckmain.dashboard.temp_na"))
                _set_widget_state(lbl, "state", "ok")
            else:
                iv = int(round(val))
                lbl.setText(f"{iv}°C")
                state = "error" if iv >= 80 else ("warn" if iv >= 68 else "ok")
                _set_widget_state(lbl, "state", state)

    def _render_peripherals(self) -> None:
        connected = [d for d in self._devices if d.get("is_connected", True)]
        visible = (connected or self._devices)[:2]

        if not visible:
            self.lbl_periph_empty.show()
            for lbl in self._periph_labels:
                lbl.hide()
            return

        self.lbl_periph_empty.hide()
        for idx, lbl in enumerate(self._periph_labels):
            if idx >= len(visible):
                lbl.hide()
                continue
            d = visible[idx]
            cat = str(d.get("category") or "other")
            icon = _CATEGORY_ICONS.get(cat, "🔋")
            name = str(d.get("alias") or d.get("name") or cat).strip()
            if len(name) > 20:
                name = f"{name[:18]}…"
            pct = d.get("battery_percent")
            pct_str = f"{int(pct)}%" if pct is not None else "--%"
            charging = " ⚡" if d.get("is_charging") else ""
            is_low = bool(d.get("is_low_battery") or (isinstance(pct, (int, float)) and pct <= 15))
            lbl.setText(f"{icon}  {name}  •  {pct_str}{charging}")
            _set_widget_state(lbl, "low", "true" if is_low else "false")
            lbl.show()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press_pos = QPointF(event.globalPosition())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._press_pos is not None:
            delta = event.globalPosition() - self._press_pos
            self._press_pos = None
            if abs(delta.x()) < 16 and abs(delta.y()) < 16:
                self.open_requested.emit()
        super().mouseReleaseEvent(event)

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t("duckmain.dashboard.telemetry_title"))
        self.btn_open_sensors.setText(f"{t('duckmain.dashboard.telemetry_open')} ›")
        self.lbl_cpu_caption.setText(t("duckmain.dashboard.cpu_label"))
        self.lbl_gpu_caption.setText(t("duckmain.dashboard.gpu_label"))
        self.lbl_periph_empty.setText(t("duckmain.dashboard.no_peripherals"))
        self._render_temps()
        self._render_peripherals()


class DashboardView(TouchModuleView):
    """DuckMain Dashboard Split View (55% Now Playing / 45% Quick Deck + Telemetry)."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        theme_name: Optional[str] = None,
        deck_config_path: str = DEFAULT_DECK_CONFIG_PATH,
        dispatcher: Optional[DeckActionDispatcher] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("duckmain_dashboard_view")
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._config: AppConfig = config or AppConfig()
        self._theme_name: str = theme_name or self._config.ui_theme
        self._is_cleaned_up: bool = False
        self._swipe_start_pos: Optional[QPointF] = None

        self._init_ui(deck_config_path=deck_config_path, dispatcher=dispatcher)
        self._install_swipe_filters()
        self.apply_theme(self._theme_name)
        self.retranslate_ui()

        bus.theme_changed.connect(self._on_theme_changed)
        bus.media_state_changed.connect(self.now_playing_card.update_media_state)
        bus.playback_device_changed.connect(self.now_playing_card.update_playback_device)
        bus.master_volume_changed.connect(self.now_playing_card.update_master_volume)
        bus.deck_config_updated.connect(self.quick_deck_card.reload_config)
        bus.deck_page_changed.connect(self.quick_deck_card.set_active_page)
        bus.sensors_updated.connect(self.telemetry_card.update_sensors)
        bus.peripherals_updated.connect(self.telemetry_card.update_peripherals)

    def _init_ui(
        self,
        deck_config_path: str,
        dispatcher: Optional[DeckActionDispatcher],
    ) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.dashboard_root = QFrame(self)
        self.dashboard_root.setObjectName("dashboard_root")
        self.dashboard_root.setFocusPolicy(Qt.NoFocus)
        self.dashboard_root.setAttribute(Qt.WA_AcceptTouchEvents, True)
        outer.addWidget(self.dashboard_root)

        split = QHBoxLayout(self.dashboard_root)
        split.setContentsMargins(20, 20, 20, 20)
        split.setSpacing(16)

        # Левая колонка (~55%): Now Playing
        self.now_playing_card = NowPlayingCard(self.dashboard_root)
        self.now_playing_card.open_requested.connect(lambda: bus.open_app_requested.emit("media"))
        split.addWidget(self.now_playing_card, stretch=55)

        # Правая колонка (~45%): Quick Deck (верх) + Telemetry & Peripherals (низ)
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(16)

        self.quick_deck_card = QuickDeckCard(
            deck_config_path=deck_config_path,
            dispatcher=dispatcher,
            parent=self.dashboard_root,
        )
        self.quick_deck_card.open_requested.connect(lambda: bus.open_app_requested.emit("deck"))
        right_col.addWidget(self.quick_deck_card, stretch=1)

        self.telemetry_card = TelemetryPeripheralsCard(self.dashboard_root)
        self.telemetry_card.open_requested.connect(lambda: bus.open_app_requested.emit("telemetry"))
        right_col.addWidget(self.telemetry_card, stretch=1)

        split.addLayout(right_col, stretch=45)

    def _install_swipe_filters(self) -> None:
        targets: List[QWidget] = [
            self.dashboard_root,
            self.now_playing_card,
            self.quick_deck_card,
            self.telemetry_card,
        ]
        targets.extend(self.findChildren(QPushButton))
        for w in targets:
            w.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        etype = event.type()
        if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._swipe_start_pos = QPointF(event.globalPosition())
        elif etype == QEvent.MouseButtonRelease and self._swipe_start_pos is not None:
            delta = QPointF(event.globalPosition()) - self._swipe_start_pos
            self._swipe_start_pos = None
            if abs(delta.x()) >= SWIPE_THRESHOLD_PX and abs(delta.x()) > abs(delta.y()):
                if isinstance(watched, QPushButton):
                    watched.setDown(False)
                if delta.x() < 0:
                    bus.home_requested.emit()
                return True
        return super().eventFilter(watched, event)

    def _on_theme_changed(self, theme_name: str) -> None:
        self.apply_theme(theme_name)

    def apply_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        qss = build_dashboard_card_qss(theme_name) + _build_dashboard_extra_qss(theme_name)
        self.dashboard_root.setStyleSheet(qss)

    def retranslate_ui(self) -> None:
        self.now_playing_card.retranslate_ui()
        self.quick_deck_card.retranslate_ui()
        self.telemetry_card.retranslate_ui()

    def cleanup(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True

        self.quick_deck_card.cleanup()

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.theme_changed, self._on_theme_changed),
                (bus.media_state_changed, self.now_playing_card.update_media_state),
                (bus.playback_device_changed, self.now_playing_card.update_playback_device),
                (bus.master_volume_changed, self.now_playing_card.update_master_volume),
                (bus.deck_config_updated, self.quick_deck_card.reload_config),
                (bus.deck_page_changed, self.quick_deck_card.set_active_page),
                (bus.sensors_updated, self.telemetry_card.update_sensors),
                (bus.peripherals_updated, self.telemetry_card.update_peripherals),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

        super().cleanup()
