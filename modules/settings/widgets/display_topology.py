"""
Интерактивная мини-карта топологии мониторов для настроек дисплея DuckDock.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from core.i18n import t
from core.theme import (
    BORDER_FOCUS_NEON,
    BORDER_HOVER,
    BORDER_SURFACE_1,
    BORDER_SURFACE_2,
    FONT_FAMILY_MONO,
    FONT_FAMILY_UI,
    SURFACE_0_CANVAS,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
)


class _DisplayTopologyPreview(QWidget):
    """2D-схема подключённых мониторов QGuiApplication.screens() с выбором кликом."""

    screen_selected = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("display_topology_preview")
        self.setMinimumHeight(132)
        self.setMaximumHeight(156)
        self.setMouseTracking(True)

        self._selected_index: int = 0
        self._hovered_index: Optional[int] = None
        self._screen_rects: list[tuple[int, QRectF]] = []
        self._signals_connected: bool = False

        self._empty_text: str = ""
        self._primary_badge: str = ""
        self._target_badge: str = ""
        self.retranslate_ui()

        app = QGuiApplication.instance()
        if app is not None:
            app.screenAdded.connect(self._on_screens_changed)
            app.screenRemoved.connect(self._on_screens_changed)
            self._signals_connected = True

    def selected_index(self) -> int:
        return self._selected_index

    def set_selected_index(self, index: int) -> None:
        if self._selected_index != index:
            self._selected_index = index
        self.update()

    def retranslate_ui(self) -> None:
        self._empty_text = t("settings.center.general.topology_empty")
        self._primary_badge = t("settings.center.general.topology_primary")
        self._target_badge = t("settings.center.general.topology_target")
        self.update()

    def _on_screens_changed(self, *_args) -> None:
        self.update()

    def cleanup(self) -> None:
        if self._signals_connected:
            app = QGuiApplication.instance()
            if app is not None:
                for sig in (app.screenAdded, app.screenRemoved):
                    try:
                        sig.disconnect(self._on_screens_changed)
                    except (RuntimeError, TypeError):
                        pass
            self._signals_connected = False

    def _compute_screen_rects(self) -> list[tuple[int, QRectF, object]]:
        screens = QGuiApplication.screens()
        if not screens:
            return []

        geos = []
        for scr in screens:
            g = scr.geometry()
            w = max(1, g.width())
            h = max(1, g.height())
            geos.append((g.x(), g.y(), w, h))

        min_x = min(x for x, _, _, _ in geos)
        min_y = min(y for _, y, _, _ in geos)
        max_x = max(x + w for x, _, w, _ in geos)
        max_y = max(y + h for _, y, _, h in geos)

        total_w = max(1, max_x - min_x)
        total_h = max(1, max_y - min_y)

        pad = 14.0
        avail_w = max(20.0, self.width() - 2.0 * pad)
        avail_h = max(20.0, self.height() - 2.0 * pad)
        scale = min(avail_w / total_w, avail_h / total_h)

        scaled_w = total_w * scale
        scaled_h = total_h * scale
        offset_x = pad + (avail_w - scaled_w) / 2.0
        offset_y = pad + (avail_h - scaled_h) / 2.0

        gap = 2.0 if len(screens) > 1 else 0.0
        result: list[tuple[int, QRectF, object]] = []
        for idx, (scr, (gx, gy, gw, gh)) in enumerate(zip(screens, geos)):
            rx = offset_x + (gx - min_x) * scale + gap
            ry = offset_y + (gy - min_y) * scale + gap
            rw = max(28.0, gw * scale - 2.0 * gap)
            rh = max(28.0, gh * scale - 2.0 * gap)
            result.append((idx, QRectF(rx, ry, rw, rh), scr))
        return result

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        bg_rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(BORDER_SURFACE_1), 1.0))
        painter.setBrush(QColor(SURFACE_0_CANVAS))
        painter.drawRoundedRect(bg_rect, 8.0, 8.0)

        items = self._compute_screen_rects()
        self._screen_rects = [(idx, rect) for idx, rect, _ in items]

        if not items:
            painter.setPen(QColor(TEXT_MUTED_SUBTLE))
            painter.setFont(QFont(FONT_FAMILY_UI.replace('"', "").split(",")[0].strip(), 10))
            painter.drawText(bg_rect, Qt.AlignCenter, self._empty_text)
            painter.end()
            return

        primary = QGuiApplication.primaryScreen()
        ui_font_name = FONT_FAMILY_UI.replace('"', "").split(",")[0].strip()
        mono_font_name = FONT_FAMILY_MONO.replace('"', "").split(",")[0].strip()

        for idx, rect, scr in items:
            is_selected = idx == self._selected_index
            is_hovered = idx == self._hovered_index
            is_primary = primary is not None and scr == primary

            if is_selected:
                fill_color = QColor(SURFACE_3_HOVER)
                border_color = QColor(BORDER_FOCUS_NEON)
                border_width = 2.0
            elif is_hovered:
                fill_color = QColor(SURFACE_2_CARD)
                border_color = QColor(BORDER_HOVER)
                border_width = 1.5
            else:
                fill_color = QColor(SURFACE_2_CARD)
                border_color = QColor(BORDER_SURFACE_2)
                border_width = 1.0

            painter.setPen(QPen(border_color, border_width))
            painter.setBrush(fill_color)
            painter.drawRoundedRect(rect, 6.0, 6.0)

            inner = rect.adjusted(6.0, 5.0, -6.0, -5.0)
            if inner.width() < 16 or inner.height() < 16:
                continue

            geo = scr.geometry()
            dpr_pct = int(round(scr.devicePixelRatio() * 100))

            badges: list[str] = []
            if is_primary:
                badges.append(self._primary_badge)
            if is_selected:
                badges.append(self._target_badge)
            badge_str = f" · {' / '.join(badges)}" if badges else ""

            title_font = QFont(ui_font_name, 9, QFont.Bold)
            painter.setFont(title_font)
            painter.setPen(QColor(BORDER_FOCUS_NEON if is_selected else TEXT_PRIMARY_HIGH))

            line_h = min(18.0, inner.height() / 3.0)
            top_rect = QRectF(inner.left(), inner.top(), inner.width(), line_h)
            painter.drawText(top_rect, Qt.AlignLeft | Qt.AlignVCenter, f"[{idx}]{badge_str}")

            if inner.height() >= 34:
                res_font = QFont(mono_font_name, 8)
                painter.setFont(res_font)
                painter.setPen(QColor(TEXT_SECONDARY_MED))
                mid_rect = QRectF(inner.left(), inner.top() + line_h, inner.width(), line_h)
                painter.drawText(mid_rect, Qt.AlignLeft | Qt.AlignVCenter, f"{geo.width()}×{geo.height()}")

            if inner.height() >= 50:
                dpr_font = QFont(mono_font_name, 8)
                painter.setFont(dpr_font)
                painter.setPen(QColor(TEXT_MUTED_SUBTLE))
                bot_rect = QRectF(inner.left(), inner.top() + 2.0 * line_h, inner.width(), line_h)
                painter.drawText(bot_rect, Qt.AlignLeft | Qt.AlignVCenter, f"DPR {dpr_pct}%")

        painter.end()

    def _hit_test(self, pos) -> Optional[int]:
        for idx, rect in self._screen_rects:
            if rect.contains(pos):
                return idx
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            idx = self._hit_test(event.position())
            if idx is not None:
                self.set_selected_index(idx)
                self.screen_selected.emit(idx)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        idx = self._hit_test(event.position())
        if idx != self._hovered_index:
            self._hovered_index = idx
            self.setCursor(Qt.PointingHandCursor if idx is not None else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hovered_index is not None:
            self._hovered_index = None
            self.setCursor(Qt.ArrowCursor)
            self.update()
        super().leaveEvent(event)


__all__ = ["_DisplayTopologyPreview"]
