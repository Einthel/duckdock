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

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.color_utils import CoverPalette, default_cover_palette, extract_cover_palette
from core.config_schema import AppConfig
from core.event_bus import bus
from core.i18n import t
from core.theme import (
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SQUIRCLE,
    RADIUS_XL,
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
    background-color: rgba(255, 255, 255, 0.06);
    color: rgba(248, 250, 252, 0.65);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: {RADIUS_XL}px;
    font-size: 52px;
}}
QLabel#dash_track_title {{
    color: #f8fafc;
    font-size: 18px;
    font-weight: 700;
    background: transparent;
}}
QLabel#dash_track_artist {{
    color: rgba(248, 250, 252, 0.72);
    font-size: 13px;
    font-weight: 500;
    background: transparent;
}}
QPushButton[dashTransport="true"] {{
    background: transparent;
    border: none;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
}}
QPushButton[dashTransportBig="true"] {{
    background: transparent;
    border: none;
    min-width: 92px;
    min-height: 76px;
}}
QPushButton#dash_play_pause_btn {{
    background: transparent;
    border: none;
    min-width: 88px;
    min-height: 76px;
}}
QPushButton#dash_audio_btn {{
    background-color: rgba(0, 0, 0, 0.24);
    color: #f8fafc;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 12px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: 34px;
    max-height: 36px;
}}
QPushButton#dash_audio_btn:pressed {{
    background-color: rgba(255, 255, 255, 0.18);
    border-color: rgba(255, 255, 255, 0.35);
}}
QPushButton[dashHeaderBtn="true"]:pressed {{
    background-color: rgba(255, 255, 255, 0.18);
    border-color: rgba(255, 255, 255, 0.35);
}}
QPushButton#dash_vol_mute_btn {{
    background-color: rgba(255, 255, 255, 0.08);
    color: #f8fafc;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: {RADIUS_LG}px;
    min-width: {TOUCH_MIN_SIZE}px;
    min-height: {TOUCH_MIN_SIZE}px;
    font-size: 16px;
}}
QPushButton#dash_vol_mute_btn:pressed {{
    background-color: rgba(255, 255, 255, 0.22);
}}
QLabel#dash_vol_percent {{
    color: rgba(248, 250, 252, 0.85);
    font-size: 12px;
    font-weight: 600;
    background: transparent;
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


def _lerp_color(c1: QColor, c2: QColor, t_val: float) -> QColor:
    t_clamped = max(0.0, min(1.0, float(t_val)))
    return QColor(
        int(round(c1.red() + (c2.red() - c1.red()) * t_clamped)),
        int(round(c1.green() + (c2.green() - c1.green()) * t_clamped)),
        int(round(c1.blue() + (c2.blue() - c1.blue()) * t_clamped)),
        int(round(c1.alpha() + (c2.alpha() - c1.alpha()) * t_clamped)),
    )


def _set_btn_available(btn: QPushButton, available: bool) -> None:
    btn.setEnabled(available)
    eff = btn.graphicsEffect()
    if not isinstance(eff, QGraphicsOpacityEffect):
        eff = QGraphicsOpacityEffect(btn)
        btn.setGraphicsEffect(eff)
    eff.setOpacity(1.0 if available else 0.25)


class _MediaProgressBar(QWidget):
    """Интерактивный тач-прогресс-бар трека (30 px тач-зона, 4 px / 8 px линия + ручка при драге)."""

    seek_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_media_progress")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setFixedHeight(30)

        self._position_ms: int = 0
        self._duration_ms: int = 0
        self._can_seek: bool = False
        self._is_playing: bool = False
        self._has_title: bool = False
        self._is_dragging: bool = False
        self._drag_ratio: float = 0.0

    def set_timeline(
        self,
        position_ms: int,
        duration_ms: int,
        can_seek: bool,
        is_playing: bool,
        has_title: bool,
    ) -> None:
        self._duration_ms = max(0, int(duration_ms))
        self._can_seek = bool(can_seek)
        self._is_playing = bool(is_playing)
        self._has_title = bool(has_title)
        if not self._is_dragging:
            self._position_ms = max(0, min(self._duration_ms, int(position_ms))) if self._duration_ms > 0 else 0
            self.update()

    def advance_second(self) -> None:
        if self._is_dragging or not self._is_playing or self._duration_ms <= 0:
            return
        if self._position_ms < self._duration_ms:
            self._position_ms = min(self._duration_ms, self._position_ms + 1000)
            self.update()

    def _current_ratio(self) -> float:
        if self._is_dragging:
            return self._drag_ratio
        if self._duration_ms > 0:
            return max(0.0, min(1.0, self._position_ms / self._duration_ms))
        if self._is_playing:
            return 0.62
        return 0.25 if self._has_title else 0.0

    def _ratio_from_x(self, x: float) -> float:
        pad = 8.0
        usable = max(1.0, float(self.width()) - 2.0 * pad)
        return max(0.0, min(1.0, (x - pad) / usable))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._can_seek and self._duration_ms > 0:
            self._is_dragging = True
            self._drag_ratio = self._ratio_from_x(event.position().x())
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._is_dragging:
            self._drag_ratio = self._ratio_from_x(event.position().x())
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._is_dragging:
            self._drag_ratio = self._ratio_from_x(event.position().x())
            target_ms = int(round(self._drag_ratio * self._duration_ms))
            self._position_ms = target_ms
            self._is_dragging = False
            self.update()
            self.seek_requested.emit(target_ms)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        pad = 8.0
        track_w = max(1.0, float(self.width()) - 2.0 * pad)
        track_h = 8.0 if self._is_dragging else 4.0
        cy = float(self.height()) / 2.0
        y = cy - track_h / 2.0
        radius = track_h / 2.0

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 56))
        painter.drawRoundedRect(QRectF(pad, y, track_w, track_h), radius, radius)

        ratio = self._current_ratio()
        fill_w = track_w * ratio
        if fill_w > 0.5:
            painter.setBrush(QColor(255, 255, 255, 235))
            painter.drawRoundedRect(QRectF(pad, y, fill_w, track_h), radius, radius)

        if self._is_dragging:
            knob_x = pad + fill_w
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QPointF(knob_x, cy), 7.0, 7.0)


class _MediaVolumeSlider(QWidget):
    """Тач-слайдер громкости активной аудиосессии плеера с защитой от джиттера."""

    volume_changed = Signal(float)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_media_volume_slider")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setFixedHeight(TOUCH_MIN_SIZE)

        self._level: float = 1.0
        self._is_muted: bool = False
        self._is_dragging: bool = False

    def set_level(self, level: float, is_muted: bool) -> None:
        if self._is_dragging:
            return
        self._level = max(0.0, min(1.0, float(level)))
        self._is_muted = bool(is_muted)
        self.update()

    def _level_from_x(self, x: float) -> float:
        pad = 10.0
        usable = max(1.0, float(self.width()) - 2.0 * pad)
        return max(0.0, min(1.0, (x - pad) / usable))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._is_dragging = True
            self._level = self._level_from_x(event.position().x())
            self.update()
            self.volume_changed.emit(self._level)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._is_dragging:
            self._level = self._level_from_x(event.position().x())
            self.update()
            self.volume_changed.emit(self._level)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._is_dragging:
            self._level = self._level_from_x(event.position().x())
            self._is_dragging = False
            self.update()
            self.volume_changed.emit(self._level)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        pad = 10.0
        track_w = max(1.0, float(self.width()) - 2.0 * pad)
        track_h = 4.0
        cy = float(self.height()) / 2.0
        y = cy - track_h / 2.0

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 56))
        painter.drawRoundedRect(QRectF(pad, y, track_w, track_h), 2.0, 2.0)

        effective_level = 0.0 if (self._is_muted and not self._is_dragging) else self._level
        fill_w = track_w * effective_level
        if fill_w > 0.5:
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(QRectF(pad, y, fill_w, track_h), 2.0, 2.0)

        knob_x = pad + fill_w
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QPointF(knob_x, cy), 8.0, 8.0)


class _TransportIconButton(QPushButton):
    """Векторная кнопка управления плеером с плавным увеличением при наведении/нажатии."""

    def __init__(
        self,
        kind: str,
        size: int = TOUCH_MIN_SIZE,
        parent: Optional[QWidget] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> None:
        super().__init__(parent)
        self._kind = kind
        self._active: bool = False
        self._is_playing: bool = False
        self._accent: QColor = QColor("#ffd626")
        self._accent_icon: QColor = QColor("#12141a")
        self._scale: float = 1.0
        self._hovered: bool = False
        self._pressed: bool = False

        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setFixedSize(QSize(width if width is not None else size, height if height is not None else size))

        self._scale_anim = QVariantAnimation(self)
        self._scale_anim.setDuration(120)
        self._scale_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._scale_anim.valueChanged.connect(self._on_scale_step)

    def _on_scale_step(self, val: float) -> None:
        self._scale = float(val)
        self.update()

    def _animate_scale(self, target: float) -> None:
        if abs(self._scale - target) < 0.005:
            return
        self._scale_anim.stop()
        self._scale_anim.setStartValue(self._scale)
        self._scale_anim.setEndValue(target)
        self._scale_anim.start()

    def _sync_target_scale(self) -> None:
        if self._pressed:
            self._animate_scale(1.16)
        elif self._hovered:
            self._animate_scale(1.08)
        else:
            self._animate_scale(1.0)

    def set_active(self, active: bool) -> None:
        if self._active != bool(active):
            self._active = bool(active)
            self.update()

    def set_playing(self, playing: bool) -> None:
        if self._is_playing != bool(playing):
            self._is_playing = bool(playing)
            self.update()

    def set_palette_colors(self, accent: QColor, icon_color: QColor) -> None:
        self._accent = QColor(accent)
        self._accent_icon = QColor(icon_color)
        self.update()

    def cleanup(self) -> None:
        self._scale_anim.stop()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._sync_target_scale()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._pressed = False
        self._sync_target_scale()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self._sync_target_scale()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self._sync_target_scale()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        painter.translate(w / 2.0, h / 2.0)
        painter.scale(self._scale, self._scale)

        if self._kind == "play_pause":
            r = min(w, h) * 0.41
            fill = self._accent.darker(112) if self._pressed else self._accent
            painter.setPen(Qt.NoPen)
            painter.setBrush(fill)
            painter.drawEllipse(QPointF(0.0, 0.0), r, r)

            painter.setBrush(self._accent_icon)
            if self._is_playing:
                bar_w = r * 0.22
                bar_h = r * 0.72
                gap = r * 0.16
                painter.drawRoundedRect(QRectF(-gap - bar_w, -bar_h / 2.0, bar_w, bar_h), 1.8, 1.8)
                painter.drawRoundedRect(QRectF(gap, -bar_h / 2.0, bar_w, bar_h), 1.8, 1.8)
            else:
                tri_r = r * 0.42
                poly = QPolygonF([
                    QPointF(-tri_r * 0.65, -tri_r * 0.92),
                    QPointF(tri_r * 1.05, 0.0),
                    QPointF(-tri_r * 0.65, tri_r * 0.92),
                ])
                painter.drawPolygon(poly)
            return

        color = QColor("#ffffff") if (self._active or self._pressed or self._hovered) else QColor(255, 255, 255, 195)
        if self._kind == "like" and self._active:
            color = QColor(self._accent)

        if self._kind in ("prev", "next"):
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            s = 14.0
            if self._kind == "prev":
                painter.drawRoundedRect(QRectF(-s, -s * 0.85, 3.2, s * 1.7), 1.4, 1.4)
                poly = QPolygonF([
                    QPointF(-s * 0.65, 0.0),
                    QPointF(s * 0.95, -s * 0.85),
                    QPointF(s * 0.95, s * 0.85),
                ])
                painter.drawPolygon(poly)
            else:
                poly = QPolygonF([
                    QPointF(-s * 0.95, -s * 0.85),
                    QPointF(s * 0.65, 0.0),
                    QPointF(-s * 0.95, s * 0.85),
                ])
                painter.drawPolygon(poly)
                painter.drawRoundedRect(QRectF(s - 3.2, -s * 0.85, 3.2, s * 1.7), 1.4, 1.4)
            return

        pen = QPen(color, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        if self._kind in ("like", "dislike"):
            heart = QPainterPath()
            heart.moveTo(0.0, 8.5)
            heart.cubicTo(-10.5, 1.5, -10.5, -7.5, -4.5, -7.5)
            heart.cubicTo(-1.8, -7.5, 0.0, -5.0, 0.0, -4.0)
            heart.cubicTo(0.0, -5.0, 1.8, -7.5, 4.5, -7.5)
            heart.cubicTo(10.5, -7.5, 10.5, 1.5, 0.0, 8.5)
            if self._kind == "like" and self._active:
                painter.setBrush(color)
            painter.drawPath(heart)
            if self._kind == "dislike":
                painter.drawLine(QPointF(-8.5, -8.5), QPointF(8.5, 8.5))


def _classify_media_source(source_app: str) -> str:
    low = (source_app or "").strip().lower()
    if any(k in low for k in ("yandex", "яндекс", "yamusic")):
        return "yandex"
    if any(k in low for k in ("youtube", "ytmusic", "youtubemusic", "chrome", "edge", "firefox", "browser")):
        return "youtube"
    if "spotify" in low:
        return "spotify"
    return "default"


def _is_headphones_device(device_name: str) -> bool:
    low = (device_name or "").strip().lower()
    return any(
        k in low
        for k in (
            "headphone",
            "headset",
            "earphone",
            "earbud",
            "airpods",
            "buds",
            "наушн",
            "гарнитур",
            "arctis",
            "hyperx",
            "steelseries",
            "logitech g",
            "razer",
        )
    )


class _SourceIconBadge(QWidget):
    """Компактная векторная иконка источника воспроизведения (Яндекс.Музыка, YouTube Music, Spotify, Авто)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_source_badge")
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(QSize(36, 36))
        self._source_kind: str = "default"
        self._source_name: str = ""

    def set_source(self, source_app: str) -> None:
        self._source_name = (source_app or "").strip()
        self._source_kind = _classify_media_source(self._source_name)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        painter.setBrush(QColor(0, 0, 0, 64))
        painter.drawRoundedRect(rect, 11.0, 11.0)

        cx = float(self.width()) / 2.0
        cy = float(self.height()) / 2.0
        painter.translate(cx, cy)

        if self._source_kind == "yandex":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#ffd626"))
            painter.drawEllipse(QPointF(0.0, 0.0), 10.5, 10.5)
            # Стилизованная нота / волна внутри жёлтого круга
            painter.setPen(QPen(QColor("#12141a"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(QColor("#12141a"))
            painter.drawEllipse(QPointF(-2.2, 3.5), 2.4, 2.0)
            painter.drawLine(QPointF(0.0, 3.5), QPointF(0.0, -4.8))
            painter.drawLine(QPointF(0.0, -4.8), QPointF(4.6, -3.2))
        elif self._source_kind == "youtube":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#ff0033"))
            painter.drawEllipse(QPointF(0.0, 0.0), 10.5, 10.5)
            painter.setBrush(QColor("#ffffff"))
            tri = QPolygonF([
                QPointF(-3.2, -4.6),
                QPointF(5.2, 0.0),
                QPointF(-3.2, 4.6),
            ])
            painter.drawPolygon(tri)
        elif self._source_kind == "spotify":
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#1db954"))
            painter.drawEllipse(QPointF(0.0, 0.0), 10.5, 10.5)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#12141a"), 1.9, Qt.SolidLine, Qt.RoundCap))
            for y_off, w_arc in ((-3.0, 6.2), (0.0, 5.0), (3.0, 3.8)):
                arc = QPainterPath()
                arc.moveTo(-w_arc, y_off)
                arc.quadTo(0.0, y_off - 2.2, w_arc, y_off + 0.4)
                painter.drawPath(arc)
        else:
            painter.setPen(QPen(QColor(248, 250, 252, 210), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(QColor(248, 250, 252, 210))
            painter.drawEllipse(QPointF(-2.5, 4.0), 2.5, 2.0)
            painter.drawLine(QPointF(-0.2, 4.0), QPointF(-0.2, -5.0))
            painter.drawLine(QPointF(-0.2, -5.0), QPointF(5.0, -3.2))


class _AudioOutputIconButton(QPushButton):
    """Кнопка переключения аудиовыхода с векторной иконкой наушников или колонок."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_audio_btn")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setFixedSize(QSize(TOUCH_MIN_SIZE, 36))
        self._is_headphones: bool = False

    def set_device_name(self, device_name: str) -> None:
        self._is_headphones = _is_headphones_device(device_name)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.translate(float(self.width()) / 2.0, float(self.height()) / 2.0)

        pen = QPen(QColor("#f8fafc"), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        if self._is_headphones:
            arc = QPainterPath()
            arc.moveTo(-7.5, 1.5)
            arc.cubicTo(-7.5, -8.5, 7.5, -8.5, 7.5, 1.5)
            painter.drawPath(arc)
            painter.setBrush(QColor("#f8fafc"))
            painter.drawRoundedRect(QRectF(-9.0, 0.5, 3.6, 6.8), 1.6, 1.6)
            painter.drawRoundedRect(QRectF(5.4, 0.5, 3.6, 6.8), 1.6, 1.6)
        else:
            # Колонка / динамик + звуковые волны
            speaker = QPolygonF([
                QPointF(-7.5, -2.5),
                QPointF(-4.0, -2.5),
                QPointF(0.5, -6.2),
                QPointF(0.5, 6.2),
                QPointF(-4.0, 2.5),
                QPointF(-7.5, 2.5),
            ])
            painter.setBrush(QColor("#f8fafc"))
            painter.drawPolygon(speaker)
            painter.setBrush(Qt.NoBrush)
            w1 = QPainterPath()
            w1.moveTo(3.5, -3.2)
            w1.quadTo(5.8, 0.0, 3.5, 3.2)
            painter.drawPath(w1)
            w2 = QPainterPath()
            w2.moveTo(6.0, -5.5)
            w2.quadTo(9.2, 0.0, 6.0, 5.5)
            painter.drawPath(w2)


class NowPlayingCard(QFrame):
    """Левая карточка Dashboard (~55%): адаптивный фон обложки, трек, 5 кнопок, seek и громкость сессии."""

    open_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("dash_now_playing_card")
        self.setProperty("dashboardCard", "true")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._media_state: Dict[str, Any] = {}
        self._device_name: str = ""
        self._source_app: str = ""
        self._last_source_app: str = ""
        self._selected_source: str = "auto"
        self._embedded_sources: List[Dict[str, Any]] = []
        self._smtc_sessions: List[Any] = []
        self._last_thumb_b64: Optional[str] = None
        self._volume_level: float = 1.0
        self._is_muted: bool = False
        self._press_pos: Optional[QPointF] = None

        default_pal = default_cover_palette()
        self._from_palette: CoverPalette = default_pal
        self._to_palette: CoverPalette = default_pal
        self._curr_bg_start: QColor = default_pal.bg_start
        self._curr_bg_end: QColor = default_pal.bg_end
        self._curr_accent: QColor = default_pal.accent
        self._curr_accent_icon: QColor = default_pal.accent_icon

        self._palette_anim = QVariantAnimation(self)
        self._palette_anim.setDuration(280)
        self._palette_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._palette_anim.setStartValue(0.0)
        self._palette_anim.setEndValue(1.0)
        self._palette_anim.valueChanged.connect(self._on_palette_anim_step)

        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(1000)
        self._progress_timer.timeout.connect(self._on_progress_tick)

        self._init_ui()
        self._apply_play_button_palette(self._curr_accent, self._curr_accent_icon)
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 8, 16, 8)
        root.setSpacing(2)

        # 1. Верхняя панель: иконка источника слева + иконка аудиовыхода (наушники/колонки) справа
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.lbl_source = _SourceIconBadge(self)
        header.addWidget(self.lbl_source)

        self.btn_source_chip = QPushButton(t("duckmain.dashboard.source_auto"), self)
        self.btn_source_chip.setObjectName("dash_source_chip")
        self.btn_source_chip.setFocusPolicy(Qt.NoFocus)
        self.btn_source_chip.setMinimumSize(TOUCH_MIN_SIZE, 36)
        self.btn_source_chip.setStyleSheet(
            "QPushButton#dash_source_chip {"
            " background: rgba(255,255,255,0.08); color: #e2e8f0;"
            " border: 1px solid rgba(255,255,255,0.14); border-radius: 10px;"
            " padding: 0 10px; font-size: 12px; font-weight: 600;"
            "}"
            "QPushButton#dash_source_chip:pressed { background: rgba(255,255,255,0.18); }"
        )
        self.btn_source_chip.clicked.connect(self._on_cycle_source_clicked)
        header.addWidget(self.btn_source_chip)

        header.addStretch(1)

        self.btn_audio_output = _AudioOutputIconButton(self)
        self.btn_audio_output.clicked.connect(self._on_audio_switch_clicked)
        header.addWidget(self.btn_audio_output)

        root.addLayout(header)

        # 2. Обложка 300x300 + Метаданные
        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(2)
        center.setAlignment(Qt.AlignCenter)

        self.lbl_cover = QLabel("🎵", self)
        self.lbl_cover.setObjectName("dash_cover_art")
        self.lbl_cover.setFixedSize(QSize(300, 300))
        self.lbl_cover.setAlignment(Qt.AlignCenter)
        self.lbl_cover.setFocusPolicy(Qt.NoFocus)
        center.addWidget(self.lbl_cover, alignment=Qt.AlignHCenter)

        self.lbl_title = QLabel(self)
        self.lbl_title.setObjectName("dash_track_title")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(False)
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        center.addWidget(self.lbl_title)

        self.lbl_artist = QLabel(self)
        self.lbl_artist.setObjectName("dash_track_artist")
        self.lbl_artist.setAlignment(Qt.AlignCenter)
        self.lbl_artist.setWordWrap(False)
        self.lbl_artist.setFocusPolicy(Qt.NoFocus)
        center.addWidget(self.lbl_artist)

        root.addLayout(center, stretch=1)

        # 3. Интерактивный прогресс-бар с seek
        self.progress_bar = _MediaProgressBar(self)
        self.progress_bar.setFixedHeight(24)
        self.progress_bar.seek_requested.connect(bus.media_seek_requested.emit)
        root.addWidget(self.progress_bar)

        # 4. Ряд из 5 векторных кнопок управления
        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(8)
        controls.setAlignment(Qt.AlignCenter)

        self.btn_dislike = self._make_transport_btn("dislike", "dislike")
        self.btn_prev = self._make_transport_btn("prev", "prev", width=92, height=76, big=True)

        self.btn_play_pause = _TransportIconButton("play_pause", width=88, height=76, parent=self)
        self.btn_play_pause.setObjectName("dash_play_pause_btn")
        self.btn_play_pause.clicked.connect(lambda: bus.media_action_requested.emit("toggle_play"))

        self.btn_next = self._make_transport_btn("next", "next", width=92, height=76, big=True)
        self.btn_like = self._make_transport_btn("like", "like")

        for btn in (
            self.btn_dislike,
            self.btn_prev,
            self.btn_play_pause,
            self.btn_next,
            self.btn_like,
        ):
            controls.addWidget(btn)

        root.addLayout(controls)

        # 5. Нижний блок громкости музыки (44 px)
        vol_row = QHBoxLayout()
        vol_row.setContentsMargins(0, 0, 0, 0)
        vol_row.setSpacing(8)

        self.btn_vol_mute = QPushButton("🔊", self)
        self.btn_vol_mute.setObjectName("dash_vol_mute_btn")
        self.btn_vol_mute.setFocusPolicy(Qt.NoFocus)
        self.btn_vol_mute.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_vol_mute.setFixedSize(QSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE))
        self.btn_vol_mute.clicked.connect(self._on_media_mute_clicked)
        vol_row.addWidget(self.btn_vol_mute)

        self.volume_slider = _MediaVolumeSlider(self)
        self.volume_slider.volume_changed.connect(self._on_media_volume_slider_changed)
        vol_row.addWidget(self.volume_slider, stretch=1)

        self.lbl_vol_percent = QLabel("100%", self)
        self.lbl_vol_percent.setObjectName("dash_vol_percent")
        self.lbl_vol_percent.setFixedWidth(42)
        self.lbl_vol_percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_vol_percent.setFocusPolicy(Qt.NoFocus)
        vol_row.addWidget(self.lbl_vol_percent)

        root.addLayout(vol_row)

    def _make_transport_btn(
        self,
        kind: str,
        action: str,
        size: int = TOUCH_MIN_SIZE,
        big: bool = False,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> _TransportIconButton:
        btn = _TransportIconButton(kind, size=size, parent=self, width=width, height=height)
        btn.setProperty("dashTransportBig" if big else "dashTransport", "true")
        btn.clicked.connect(lambda: bus.media_action_requested.emit(action))
        return btn

    def _on_audio_switch_clicked(self) -> None:
        bus.audio_command_requested.emit(
            {"target": "device", "command": "toggle_device", "result": {}}
        )

    def _on_media_mute_clicked(self) -> None:
        bus.audio_command_requested.emit(
            {
                "target": "media_session",
                "command": "toggle_mute",
                "source_app": self._source_app,
                "result": {},
            }
        )

    def _on_media_volume_slider_changed(self, level: float) -> None:
        self._volume_level = max(0.0, min(1.0, float(level)))
        self._is_muted = False
        self._render_volume_block()
        bus.audio_command_requested.emit(
            {
                "target": "media_session",
                "command": "set_volume",
                "source_app": self._source_app,
                "level": self._volume_level,
            }
        )

    def _on_progress_tick(self) -> None:
        self.progress_bar.advance_second()

    def _on_palette_anim_step(self, progress: float) -> None:
        self._curr_bg_start = _lerp_color(self._from_palette.bg_start, self._to_palette.bg_start, progress)
        self._curr_bg_end = _lerp_color(self._from_palette.bg_end, self._to_palette.bg_end, progress)
        self._curr_accent = _lerp_color(self._from_palette.accent, self._to_palette.accent, progress)
        self._curr_accent_icon = _lerp_color(self._from_palette.accent_icon, self._to_palette.accent_icon, progress)
        self._apply_play_button_palette(self._curr_accent, self._curr_accent_icon)
        self.update()

    def _apply_play_button_palette(self, accent: QColor, icon_color: QColor) -> None:
        self.btn_play_pause.set_palette_colors(accent, icon_color)
        self.btn_like.set_palette_colors(accent, icon_color)

    def _animate_to_palette(self, target: CoverPalette) -> None:
        self._palette_anim.stop()
        self._from_palette = CoverPalette(
            bg_start=QColor(self._curr_bg_start),
            bg_end=QColor(self._curr_bg_end),
            accent=QColor(self._curr_accent),
            accent_icon=QColor(self._curr_accent_icon),
            is_fallback=False,
        )
        self._to_palette = target
        self._palette_anim.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, RADIUS_SQUIRCLE, RADIUS_SQUIRCLE)

        grad = QLinearGradient(0.0, 0.0, float(self.width()), float(self.height()))
        grad.setColorAt(0.0, self._curr_bg_start)
        grad.setColorAt(1.0, self._curr_bg_end)

        painter.fillPath(path, grad)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawPath(path)

    def update_media_state(self, state: dict) -> None:
        if not isinstance(state, dict):
            return
        self._media_state = dict(state)
        self._render_media()

    def update_embedded_sources(self, sources: list) -> None:
        self._embedded_sources = [dict(s) for s in (sources or []) if isinstance(s, dict)]
        self._render_source_chip()

    def update_smtc_sessions(self, sessions: list) -> None:
        self._smtc_sessions = list(sessions) if sessions else []
        self._render_source_chip()

    def update_selected_source(self, source_id: str) -> None:
        if isinstance(source_id, str) and source_id:
            self._selected_source = source_id
            self._render_source_chip()

    def _available_source_ids(self) -> List[tuple[str, str]]:
        items: List[tuple[str, str]] = [("auto", t("duckmain.dashboard.source_auto"))]
        for emb in self._embedded_sources:
            emb_id = str(emb.get("id") or "").strip()
            if emb_id:
                src = str(emb.get("source_id") or f"embedded:{emb_id}")
                items.append((src, str(emb.get("name") or emb_id)))
        for sess in self._smtc_sessions:
            if isinstance(sess, dict):
                sid = str(sess.get("session_id") or "")
                name = str(sess.get("display_name") or sid)
            else:
                sid = str(getattr(sess, "session_id", "") or "")
                name = str(getattr(sess, "display_name", sid) or sid)
            if sid:
                items.append((f"smtc:{sid}", name))
        return items

    def _on_cycle_source_clicked(self) -> None:
        choices = self._available_source_ids()
        if len(choices) <= 1:
            bus.media_source_selected.emit("auto")
            return
        ids = [c[0] for c in choices]
        if self._selected_source in ids:
            next_idx = (ids.index(self._selected_source) + 1) % len(ids)
        else:
            next_idx = 1
        next_src = ids[next_idx]
        self._selected_source = next_src
        self._render_source_chip()
        bus.media_source_selected.emit(next_src)

    def _render_source_chip(self) -> None:
        choices = dict(self._available_source_ids())
        if self._selected_source != "auto" and self._selected_source in choices:
            label = choices[self._selected_source]
        elif self._source_app:
            label = self._source_app
        else:
            label = t("duckmain.dashboard.source_auto")
        self.btn_source_chip.setText(label)

    def update_playback_device(self, device_name: str, _device_id: str = "") -> None:
        self._device_name = (device_name or "").strip()
        self._render_audio_button()

    def update_master_volume(self, level: float, is_muted: bool) -> None:
        # Совместимость со старым контрактом: если нет активной сессии, обновляем только при неактивном драге
        if not self._source_app:
            self.update_media_session_volume(level, is_muted)

    def update_media_session_volume(self, level: float, is_muted: bool) -> None:
        if not self.volume_slider._is_dragging:
            self._volume_level = max(0.0, min(1.0, float(level)))
            self._is_muted = bool(is_muted)
            self.volume_slider.set_level(self._volume_level, self._is_muted)
            self._render_volume_block()

    def _render_media(self) -> None:
        title = str(self._media_state.get("title") or "").strip()
        artist = str(self._media_state.get("artist") or "").strip()
        source_app = str(self._media_state.get("source_app") or "").strip()
        is_playing = bool(self._media_state.get("is_playing", False))
        thumb_b64 = self._media_state.get("thumbnail_b64") or ""

        self._source_app = source_app
        if source_app != self._last_source_app:
            self._last_source_app = source_app
            if source_app:
                bus.audio_command_requested.emit(
                    {
                        "target": "media_session",
                        "command": "get_volume",
                        "source_app": source_app,
                        "result": {},
                    }
                )

        if title:
            self.lbl_title.setText(title)
            self.lbl_artist.setText(
                artist or (t("duckmain.dashboard.playing") if is_playing else t("duckmain.dashboard.paused"))
            )
        else:
            self.lbl_title.setText(t("duckmain.dashboard.no_media"))
            self.lbl_artist.setText(t("duckmain.dashboard.no_media_hint"))

        src_label = source_app if source_app else t("duckmain.dashboard.source_auto")
        self.lbl_source.set_source(source_app)
        self.lbl_source.setToolTip(t("duckmain.dashboard.source_badge", source=src_label))
        self._render_source_chip()

        self.btn_play_pause.set_playing(is_playing)

        position_ms = int(self._media_state.get("position_ms", 0) or 0)
        duration_ms = int(self._media_state.get("duration_ms", 0) or 0)
        can_seek = bool(self._media_state.get("can_seek", False))
        self.progress_bar.set_timeline(position_ms, duration_ms, can_seek, is_playing, bool(title))

        if is_playing and duration_ms > 0:
            if not self._progress_timer.isActive():
                self._progress_timer.start()
        else:
            self._progress_timer.stop()

        can_like = bool(self._media_state.get("can_like", False))
        like_state = str(self._media_state.get("like_state") or "none")

        _set_btn_available(self.btn_dislike, can_like)
        _set_btn_available(self.btn_prev, True)
        _set_btn_available(self.btn_next, True)
        _set_btn_available(self.btn_like, can_like)

        self.btn_like.set_active(like_state == "like")
        self.btn_dislike.set_active(like_state == "dislike")

        if thumb_b64 != self._last_thumb_b64:
            self._last_thumb_b64 = thumb_b64
            self._render_cover(thumb_b64)

    def _render_cover(self, thumb_b64: str) -> None:
        if thumb_b64:
            try:
                raw = base64.b64decode(thumb_b64)
                pix = QPixmap()
                if pix.loadFromData(raw) and not pix.isNull():
                    size = self.lbl_cover.size()
                    dpr = max(1.0, float(self.lbl_cover.devicePixelRatioF()))
                    target_px = QSize(
                        int(round(size.width() * dpr)),
                        int(round(size.height() * dpr)),
                    )
                    scaled = pix.scaled(
                        target_px,
                        Qt.KeepAspectRatioByExpanding,
                        Qt.SmoothTransformation,
                    )
                    x_off = max(0, (scaled.width() - target_px.width()) // 2)
                    y_off = max(0, (scaled.height() - target_px.height()) // 2)
                    cropped = scaled.copy(x_off, y_off, target_px.width(), target_px.height())

                    rounded = QPixmap(target_px)
                    rounded.setDevicePixelRatio(dpr)
                    rounded.fill(Qt.transparent)
                    p = QPainter(rounded)
                    p.setRenderHint(QPainter.Antialiasing, True)
                    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                    clip = QPainterPath()
                    clip.addRoundedRect(QRectF(0.0, 0.0, float(size.width()), float(size.height())), RADIUS_XL, RADIUS_XL)
                    p.setClipPath(clip)
                    p.drawPixmap(
                        QRectF(0.0, 0.0, float(size.width()), float(size.height())),
                        cropped,
                        QRectF(0.0, 0.0, float(cropped.width()), float(cropped.height())),
                    )
                    p.end()

                    self.lbl_cover.setPixmap(rounded)
                    self.lbl_cover.setText("")
                    self._animate_to_palette(extract_cover_palette(pix))
                    return
            except Exception:
                pass
        self.lbl_cover.setPixmap(QPixmap())
        self.lbl_cover.setText("🎵")
        self._animate_to_palette(default_cover_palette())

    def _render_audio_button(self) -> None:
        dev = self._device_name or t("duckmain.dashboard.audio_default")
        self.btn_audio_output.set_device_name(dev)
        self.btn_audio_output.setToolTip(
            f"{t('duckmain.dashboard.audio_switch_tooltip')}: {dev}"
        )

    def _render_volume_block(self) -> None:
        self.btn_vol_mute.setText("🔇" if self._is_muted else "🔊")
        pct = 0 if self._is_muted else int(round(self._volume_level * 100))
        self.lbl_vol_percent.setText(f"{pct}%")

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
        self.btn_dislike.setToolTip(t("duckmain.dashboard.dislike_tooltip"))
        self.btn_prev.setToolTip(t("duckmain.dashboard.prev_tooltip"))
        self.btn_play_pause.setToolTip(t("duckmain.dashboard.play_pause_tooltip"))
        self.btn_next.setToolTip(t("duckmain.dashboard.next_tooltip"))
        self.btn_like.setToolTip(t("duckmain.dashboard.like_tooltip"))
        self.progress_bar.setToolTip(t("duckmain.dashboard.progress_seek_tooltip"))
        self.btn_vol_mute.setToolTip(t("duckmain.dashboard.volume_mute_tooltip"))
        self.volume_slider.setToolTip(t("duckmain.dashboard.volume_slider_tooltip"))
        self.btn_audio_output.setToolTip(t("duckmain.dashboard.audio_switch_tooltip"))
        self._render_media()
        self._render_audio_button()
        self._render_volume_block()

    def cleanup(self) -> None:
        self._progress_timer.stop()
        self._palette_anim.stop()
        for btn in (
            self.btn_dislike,
            self.btn_prev,
            self.btn_play_pause,
            self.btn_next,
            self.btn_like,
        ):
            btn.cleanup()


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
        bus.embedded_sources_updated.connect(self.now_playing_card.update_embedded_sources)
        bus.media_sessions_updated.connect(self.now_playing_card.update_smtc_sessions)
        bus.media_source_selected.connect(self.now_playing_card.update_selected_source)
        bus.playback_device_changed.connect(self.now_playing_card.update_playback_device)
        bus.master_volume_changed.connect(self.now_playing_card.update_master_volume)
        bus.media_session_volume_changed.connect(self.now_playing_card.update_media_session_volume)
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
        self.now_playing_card.open_requested.connect(lambda: bus.open_app_requested.emit("music"))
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

        self.now_playing_card.cleanup()
        self.quick_deck_card.cleanup()

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.theme_changed, self._on_theme_changed),
                (bus.media_state_changed, self.now_playing_card.update_media_state),
                (bus.embedded_sources_updated, self.now_playing_card.update_embedded_sources),
                (bus.media_sessions_updated, self.now_playing_card.update_smtc_sessions),
                (bus.media_source_selected, self.now_playing_card.update_selected_source),
                (bus.playback_device_changed, self.now_playing_card.update_playback_device),
                (bus.master_volume_changed, self.now_playing_card.update_master_volume),
                (bus.media_session_volume_changed, self.now_playing_card.update_media_session_volume),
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
