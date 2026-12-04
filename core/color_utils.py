"""
Утилиты извлечения адаптивной цветовой палитры из обложки трека (QPixmap -> HSV).
Используется в NowPlayingCard для расчёта тёмного градиента фона и акцентной кнопки.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap

from core.theme import ACCENT_BLUE, SURFACE_1_PANEL, SURFACE_2_CARD

__all__ = [
    "CoverPalette",
    "default_cover_palette",
    "extract_cover_palette",
]

_SAMPLE_SIZE = 24
_HUE_BINS = 36


@dataclass(frozen=True)
class CoverPalette:
    """Адаптивная палитра, извлечённая из обложки альбома."""

    bg_start: QColor
    bg_end: QColor
    accent: QColor
    accent_icon: QColor
    is_fallback: bool = False


def default_cover_palette() -> CoverPalette:
    """Возвращает палитру по умолчанию на базе токенов темы core/theme.py."""
    return CoverPalette(
        bg_start=QColor(SURFACE_2_CARD),
        bg_end=QColor(SURFACE_1_PANEL),
        accent=QColor(ACCENT_BLUE),
        accent_icon=QColor("#ffffff"),
        is_fallback=True,
    )


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _relative_luminance(color: QColor) -> float:
    """Вычисляет относительную яркость (0.0..1.0) цвета по sRGB."""
    return 0.2126 * color.redF() + 0.7152 * color.greenF() + 0.0722 * color.blueF()


def extract_cover_palette(pixmap: QPixmap) -> CoverPalette:
    """
    Извлекает доминантную тёмную палитру из QPixmap через уменьшение до 24x24 QImage в HSV.
    При пустой обложке или ахроматическом изображении возвращает default_cover_palette().
    """
    if pixmap is None or pixmap.isNull():
        return default_cover_palette()

    img = pixmap.toImage().scaled(
        _SAMPLE_SIZE,
        _SAMPLE_SIZE,
        Qt.IgnoreAspectRatio,
        Qt.FastTransformation,
    )
    if img.isNull():
        return default_cover_palette()
    if img.format() != QImage.Format_ARGB32:
        img = img.convertToFormat(QImage.Format_ARGB32)

    bins: List[List[Tuple[float, float, float, float]]] = [[] for _ in range(_HUE_BINS)]
    bin_weights: List[float] = [0.0] * _HUE_BINS

    width = img.width()
    height = img.height()
    for y in range(height):
        for x in range(width):
            c = img.pixelColor(x, y)
            if c.alphaF() < 0.2:
                continue
            h, s, v, _ = c.getHsvF()
            if h < 0.0:
                continue
            if v < 0.12:
                continue
            if v > 0.94 and s < 0.12:
                continue
            if s < 0.15:
                continue

            idx = int(h * _HUE_BINS) % _HUE_BINS
            weight = s
            bins[idx].append((h, s, v, weight))
            bin_weights[idx] += weight

    total_weight = sum(bin_weights)
    if total_weight <= 0.0:
        return default_cover_palette()

    best_idx = max(range(_HUE_BINS), key=lambda i: bin_weights[i])
    samples = bins[best_idx]
    if not samples:
        return default_cover_palette()

    # Усредняем оттенок с учётом цикличности около доминантного бина
    w_sum = sum(item[3] for item in samples)
    ref_h = samples[0][0]
    h_acc = 0.0
    s_acc = 0.0
    v_acc = 0.0
    for h, s, v, w in samples:
        dh = h - ref_h
        if dh > 0.5:
            dh -= 1.0
        elif dh < -0.5:
            dh += 1.0
        h_acc += (ref_h + dh) * w
        s_acc += s * w
        v_acc += v * w

    dom_h = (h_acc / w_sum) % 1.0
    dom_s = s_acc / w_sum
    dom_v = v_acc / w_sum

    # Градиент фона: S in [0.35, 0.55], V in [0.16, 0.24] для контраста > 12:1
    bg_start_s = _clamp(dom_s * 0.72, 0.35, 0.55)
    bg_start_v = _clamp(dom_v * 0.30, 0.18, 0.24)
    bg_end_h = (dom_h + 0.04) % 1.0
    bg_end_s = _clamp(dom_s * 0.65, 0.35, 0.50)
    bg_end_v = _clamp(bg_start_v * 0.80, 0.16, 0.20)

    bg_start = QColor.fromHsvF(dom_h, bg_start_s, bg_start_v)
    bg_end = QColor.fromHsvF(bg_end_h, bg_end_s, bg_end_v)

    # Акцентная кнопка Play/Pause: S in [0.65, 0.85], V in [0.80, 0.92]
    acc_s = _clamp(dom_s, 0.65, 0.85)
    acc_v = _clamp(max(dom_v, 0.80), 0.80, 0.92)
    accent = QColor.fromHsvF(dom_h, acc_s, acc_v)

    accent_icon = QColor("#12141a") if _relative_luminance(accent) > 0.35 else QColor("#ffffff")

    return CoverPalette(
        bg_start=bg_start,
        bg_end=bg_end,
        accent=accent,
        accent_icon=accent_icon,
        is_fallback=False,
    )
