"""
Карточка NowPlayingCard и связанные векторные виджеты для DuckMain Dashboard.
"""
from __future__ import annotations

import base64
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.color_utils import CoverPalette, default_cover_palette, extract_cover_palette
from core.event_bus import bus
from core.i18n import t
from core.theme import RADIUS_SQUIRCLE, RADIUS_XL, TOUCH_MIN_SIZE
from ui.dashboard.styles import (
    classify_media_source,
    is_headphones_device,
    lerp_color,
    set_btn_available,
)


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
        self._source_kind = classify_media_source(self._source_name)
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
        self._is_headphones = is_headphones_device(device_name)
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
        self._curr_bg_start = lerp_color(self._from_palette.bg_start, self._to_palette.bg_start, progress)
        self._curr_bg_end = lerp_color(self._from_palette.bg_end, self._to_palette.bg_end, progress)
        self._curr_accent = lerp_color(self._from_palette.accent, self._to_palette.accent, progress)
        self._curr_accent_icon = lerp_color(self._from_palette.accent_icon, self._to_palette.accent_icon, progress)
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

        set_btn_available(self.btn_dislike, can_like)
        set_btn_available(self.btn_prev, True)
        set_btn_available(self.btn_next, True)
        set_btn_available(self.btn_like, can_like)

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
