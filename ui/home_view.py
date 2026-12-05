"""
Рабочий стол DuckMain (Home Screen Grid 4x2) для DuckDock.
Содержит сквирклы приложений 96x96 px (border-radius: 22px), Live Badges,
горизонтальный свайп-пейджер с Page Dots и поддержку Dual-Theme (Obsidian / DuckMain).
"""
from __future__ import annotations

import os
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QStackedWidget,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import AppConfig, TrackedAppConfig, resolve_wallpaper_path
from core.event_bus import bus
from core.i18n import t
from core.module_registry import (
    HOME_MODULES,
    ModuleDescriptor,
    get_active_home_modules,
    resolve_resource_path,
)
from core.theme import (
    RADIUS_SQUIRCLE,
    STATUS_DANGER,
    STATUS_WARNING,
    TOUCH_MIN_SIZE,
    build_home_qss,
    get_theme,
)
from core.ui_base import TouchModuleView

__all__ = ["AppSquircleTile", "HOME_ICON_PRESETS", "HomeView"]

GRID_COLS = 4
GRID_ROWS = 2
PAGE_SIZE = GRID_COLS * GRID_ROWS
SWIPE_THRESHOLD_PX = 50

HOME_ICON_PRESETS: Dict[str, Dict[str, object]] = {
    "compact": {
        "tile_size": (164, 156),
        "squircle_size": 96,
        "icon_size": 52,
        "glyph_font_px": 36,
        "label_max_w": 148,
        "spacing": 10,
        "grid_spacing": (28, 22),
        "margins": (48, 52, 48, 16),
    },
    "medium": {
        "tile_size": (164, 156),
        "squircle_size": 96,
        "icon_size": 68,
        "glyph_font_px": 44,
        "label_max_w": 148,
        "spacing": 10,
        "grid_spacing": (28, 22),
        "margins": (48, 52, 48, 16),
    },
    "large": {
        "tile_size": (176, 172),
        "squircle_size": 124,
        "icon_size": 84,
        "glyph_font_px": 56,
        "label_max_w": 164,
        "spacing": 8,
        "grid_spacing": (24, 24),
        "margins": (36, 36, 36, 12),
    },
}

_EXTERNAL_APP_GRADIENTS: Tuple[Tuple[str, str], ...] = (
    ("#10b981", "#059669"),
    ("#6366f1", "#4f46e5"),
    ("#0ea5e9", "#0284c7"),
    ("#ec4899", "#db2777"),
    ("#f97316", "#ea580c"),
    ("#14b8a6", "#0d9488"),
)


def _gradient_for_process(process_name: str) -> Tuple[str, str]:
    idx = sum(ord(ch) for ch in process_name.lower()) % len(_EXTERNAL_APP_GRADIENTS)
    return _EXTERNAL_APP_GRADIENTS[idx]


class AppSquircleTile(QWidget):
    """Плитка приложения со сквирклом 96x96 px (border-radius: 22px), Live Badge и подписью."""

    app_clicked = Signal(str)

    def __init__(
        self,
        app_id: str,
        title: str,
        icon_glyph: str,
        gradient: Tuple[str, str],
        accent_color: str,
        icon_path: Optional[str] = None,
        theme_name: str = "obsidian",
        size_preset: str = "large",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.app_id = app_id
        self._title = title
        self._icon_glyph = icon_glyph
        self._gradient = gradient
        self._accent_color = accent_color
        self._icon_path = icon_path
        self._theme_name = theme_name
        self._size_spec = HOME_ICON_PRESETS.get(size_preset, HOME_ICON_PRESETS["large"])
        self._badge_text: str = ""
        self._badge_color: str = accent_color

        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        tile_w, tile_h = self._size_spec["tile_size"]  # type: ignore[misc]
        squircle_px = int(self._size_spec["squircle_size"])  # type: ignore[arg-type]
        self.setFixedSize(tile_w, tile_h)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(int(self._size_spec["spacing"]))  # type: ignore[arg-type]
        layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

        self.btn_squircle = QPushButton(self)
        self.btn_squircle.setObjectName("home_squircle_btn")
        self.btn_squircle.setFixedSize(QSize(squircle_px, squircle_px))
        self.btn_squircle.setMinimumSize(QSize(max(squircle_px, TOUCH_MIN_SIZE), max(squircle_px, TOUCH_MIN_SIZE)))
        self.btn_squircle.setFocusPolicy(Qt.NoFocus)
        self.btn_squircle.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_squircle.clicked.connect(lambda: self.app_clicked.emit(self.app_id))

        self._apply_icon()

        # Live Badge в правом верхнем углу сквиркла
        self.lbl_badge = QLabel("", self.btn_squircle)
        self.lbl_badge.setObjectName("home_live_badge")
        self.lbl_badge.setFocusPolicy(Qt.NoFocus)
        self.lbl_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_badge.setAlignment(Qt.AlignCenter)
        self.lbl_badge.hide()

        layout.addWidget(self.btn_squircle, alignment=Qt.AlignHCenter)

        self.lbl_title = QLabel(title, self)
        self.lbl_title.setObjectName("home_tile_label")
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(False)
        self.lbl_title.setMaximumWidth(int(self._size_spec["label_max_w"]))  # type: ignore[arg-type]
        layout.addWidget(self.lbl_title, alignment=Qt.AlignHCenter)

        self.set_title(title)
        self.apply_theme(theme_name)

    def _apply_icon(self) -> None:
        if self._icon_path and os.path.isfile(self._icon_path):
            icon_px = int(self._size_spec["icon_size"])  # type: ignore[arg-type]
            self.btn_squircle.setText("")
            self.btn_squircle.setIcon(QIcon(self._icon_path))
            self.btn_squircle.setIconSize(QSize(icon_px, icon_px))
        else:
            self.btn_squircle.setIcon(QIcon())
            self.btn_squircle.setText(self._icon_glyph)

    def set_title(self, title: str) -> None:
        self._title = title
        self.lbl_title.setText(title)
        self.btn_squircle.setToolTip(t("duckmain.dock.app_tooltip", name=title))

    def set_badge(self, text: Optional[str], bg_color: Optional[str] = None) -> None:
        clean = (text or "").strip()
        self._badge_text = clean
        if bg_color:
            self._badge_color = bg_color
        if not clean:
            self.lbl_badge.hide()
            return
        self.lbl_badge.setText(clean)
        self.lbl_badge.adjustSize()
        bw = max(24, min(68, self.lbl_badge.sizeHint().width() + 12))
        bh = 20
        self.lbl_badge.setFixedSize(bw, bh)
        self.lbl_badge.move(self.btn_squircle.width() - bw - 4, 4)
        self.lbl_badge.setStyleSheet(
            f"QLabel#home_live_badge {{"
            f" background-color: {self._badge_color};"
            f" color: #ffffff;"
            f" border-radius: 10px;"
            f" padding: 1px 6px;"
            f" font-size: 11px;"
            f" font-weight: 700;"
            f"}}"
        )
        self.lbl_badge.show()
        self.lbl_badge.raise_()

    def apply_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        pal = get_theme(theme_name)
        if theme_name == "duckmain":
            c0, c1 = self._gradient
            bg_rule = (
                f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c0}, stop:1 {c1})"
            )
            border_rule = "1px solid rgba(255, 255, 255, 0.24)"
            pressed_border = f"2px solid {pal.text_primary}"
        else:
            bg_rule = pal.surface_2
            border_rule = f"1px solid {pal.border_2}"
            pressed_border = f"2px solid {self._accent_color}"

        self.btn_squircle.setStyleSheet(f"""
        QPushButton#home_squircle_btn {{
            background: {bg_rule};
            color: {pal.text_primary};
            border: {border_rule};
            border-radius: {RADIUS_SQUIRCLE}px;
            font-size: {int(self._size_spec["glyph_font_px"])}px;
        }}
        QPushButton#home_squircle_btn:pressed {{
            background-color: {pal.surface_pressed};
            border: {pressed_border};
        }}
        """)
        if self._badge_text:
            self.set_badge(self._badge_text, self._badge_color)


class HomeView(TouchModuleView):
    """Рабочий стол DuckMain с сеткой 4x2, свайп-пейджером и Live Badges."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        theme_name: Optional[str] = None,
        parent: Optional[QWidget] = None,
        config_path: Optional[Path | str] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("duckmain_home_view")
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._config: AppConfig = config or AppConfig()
        self._config_path: Optional[Path | str] = config_path
        self._theme_name: str = theme_name or self._config.ui_theme
        self._tiles: Dict[str, AppSquircleTile] = {}
        self._module_tiles: Dict[str, ModuleDescriptor] = {}
        self._page_dots: List[QFrame] = []
        self._is_cleaned_up: bool = False

        # Кэш обоев рабочего стола
        self._wallpaper_cached_key: Optional[str] = None
        self._wallpaper_source_pixmap: Optional[QPixmap] = None
        self._wallpaper_scaled_pixmap: Optional[QPixmap] = None

        # Состояние свайпа
        self._swipe_start_pos: Optional[QPointF] = None
        self._swipe_consumed: bool = False

        # Кэш последних значений для Live Badges при перестройке сетки
        self._badge_cache: Dict[str, Tuple[str, str]] = {}
        self._active_media_badge_id: Optional[str] = None

        self._init_ui()
        self._reload_wallpaper_source(force=True)
        self.apply_theme(self._theme_name)
        self.rebuild_tiles()
        self.retranslate_ui()

        bus.theme_changed.connect(self._on_theme_changed)
        bus.app_config_updated.connect(self._on_app_config_updated)
        bus.sensors_updated.connect(self._on_sensors_updated)
        bus.master_volume_changed.connect(self._on_master_volume_changed)
        bus.media_state_changed.connect(self._on_media_state_changed)
        bus.peripherals_updated.connect(self._on_peripherals_updated)

    def _init_ui(self) -> None:
        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(36, 36, 36, 12)
        self._root_layout.setSpacing(12)

        self.pager = QStackedWidget(self)
        self.pager.setObjectName("home_pager")
        self.pager.setFocusPolicy(Qt.NoFocus)
        self.pager.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.pager.installEventFilter(self)
        self.pager.currentChanged.connect(self._update_page_dots)
        self._root_layout.addWidget(self.pager, stretch=1)

        self.dots_container = QWidget(self)
        self.dots_container.setObjectName("home_dots_container")
        self.dots_container.setFocusPolicy(Qt.NoFocus)
        self.dots_container.setFixedHeight(24)

        self.dots_layout = QHBoxLayout(self.dots_container)
        self.dots_layout.setContentsMargins(0, 0, 0, 0)
        self.dots_layout.setSpacing(8)
        self.dots_layout.setAlignment(Qt.AlignCenter)
        self._root_layout.addWidget(self.dots_container)

        self.lbl_empty = QLabel("", self)
        self.lbl_empty.setObjectName("home_empty_label")
        self.lbl_empty.setFocusPolicy(Qt.NoFocus)
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.hide()
        self._root_layout.addWidget(self.lbl_empty)

    def set_config(self, config: AppConfig) -> None:
        self._config = config
        self._reload_wallpaper_source()
        self.rebuild_tiles()
        self.update()

    def _reload_wallpaper_source(self, force: bool = False) -> None:
        raw_path = self._config.duckmain.wallpaper_path
        if not force and raw_path == self._wallpaper_cached_key:
            return
        self._wallpaper_cached_key = raw_path
        resolved = resolve_wallpaper_path(raw_path, self._config_path)
        if resolved is not None and resolved.is_file():
            pm = QPixmap(str(resolved))
            self._wallpaper_source_pixmap = pm if not pm.isNull() else None
        else:
            self._wallpaper_source_pixmap = None
        self._update_scaled_wallpaper()

    def _update_scaled_wallpaper(self) -> None:
        if (
            self._wallpaper_source_pixmap is None
            or self._wallpaper_source_pixmap.isNull()
            or self.width() <= 0
            or self.height() <= 0
        ):
            self._wallpaper_scaled_pixmap = None
            return
        target_size = self.size()
        scaled = self._wallpaper_source_pixmap.scaled(
            target_size,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation,
        )
        x_off = max(0, (scaled.width() - target_size.width()) // 2)
        y_off = max(0, (scaled.height() - target_size.height()) // 2)
        self._wallpaper_scaled_pixmap = scaled.copy(
            x_off,
            y_off,
            target_size.width(),
            target_size.height(),
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_scaled_wallpaper()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        opt = QStyleOption()
        opt.initFrom(self)
        self.style().drawPrimitive(QStyle.PE_Widget, opt, painter, self)

        if self._wallpaper_scaled_pixmap is not None and not self._wallpaper_scaled_pixmap.isNull():
            painter.drawPixmap(self.rect(), self._wallpaper_scaled_pixmap)
            painter.fillRect(self.rect(), QColor(10, 14, 23, 85))

    def _collect_items(self) -> List[Tuple[str, str, str, Tuple[str, str], str, Optional[str]]]:
        """Собрать список элементов рабочего стола: модули DuckDock + tracked_apps."""
        items: List[Tuple[str, str, str, Tuple[str, str], str, Optional[str]]] = []
        hidden_modules = set(self._config.duckmain.hidden_home_modules)
        disabled_modules = set(self._config.disabled_modules)

        for desc in get_active_home_modules(disabled_modules):
            if desc.module_id in hidden_modules:
                continue
            items.append((
                desc.module_id,
                t(desc.sidebar_title_key),
                desc.icon,
                desc.icon_bg_gradient,
                desc.accent_color,
                resolve_resource_path(desc.icon_path),
            ))

        builtin_media_ids = {"youtube", "youtube_music", "twitch"}
        for svc in self._config.media.services:
            if not svc.register_as_module or not svc.enabled or svc.id in builtin_media_ids:
                continue
            mod_id = f"web:{svc.id}"
            if mod_id in hidden_modules or mod_id in disabled_modules:
                continue
            accent = svc.accent_color or "#38bdf8"
            glyph = (svc.label or svc.id or "W").strip()[:1].upper()
            items.append((
                mod_id,
                svc.label,
                glyph,
                (accent, "#0f172a"),
                accent,
                resolve_resource_path(svc.icon_path) if svc.icon_path else None,
            ))

        seen_procs = set()
        for app in self._config.tracked_apps:
            if not app.show_on_home:
                continue
            proc_key = app.process_name.lower()
            if proc_key in seen_procs:
                continue
            seen_procs.add(proc_key)
            grad = _gradient_for_process(app.process_name)
            items.append((
                f"app:{app.process_name}",
                app.name,
                self._glyph_for_tracked_app(app),
                grad,
                grad[0],
                resolve_resource_path(app.icon_path),
            ))
        return items

    @staticmethod
    def _glyph_for_tracked_app(app: TrackedAppConfig) -> str:
        name = (app.name or app.process_name or "?").strip()
        return name[:1].upper() if name else "🚀"

    def rebuild_tiles(self) -> None:
        """Перестроить страницы сетки 4x2 и Page Dots."""
        current_page = self.pager.currentIndex() if self.pager.count() > 0 else 0

        while self.pager.count() > 0:
            w = self.pager.widget(0)
            self.pager.removeWidget(w)
            w.deleteLater()

        self._tiles.clear()
        self._module_tiles.clear()
        mod_map = {m.module_id: m for m in HOME_MODULES}

        items = self._collect_items()
        if not items:
            self.pager.hide()
            self.dots_container.hide()
            self.lbl_empty.show()
            return

        self.lbl_empty.hide()
        self.pager.show()

        preset_key = self._config.duckmain.home_icon_size
        size_spec = HOME_ICON_PRESETS.get(preset_key, HOME_ICON_PRESETS["large"])
        self._root_layout.setContentsMargins(*size_spec["margins"])  # type: ignore[arg-type]
        grid_h_gap, grid_v_gap = size_spec["grid_spacing"]  # type: ignore[misc]
        tile_w, tile_h = size_spec["tile_size"]  # type: ignore[misc]

        for offset in range(0, len(items), PAGE_SIZE):
            chunk = items[offset:offset + PAGE_SIZE]
            page = QWidget(self.pager)
            page.setObjectName("home_pager_page")
            page.setFocusPolicy(Qt.NoFocus)
            page.setAttribute(Qt.WA_AcceptTouchEvents, True)
            page.installEventFilter(self)

            grid = QGridLayout(page)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(grid_h_gap)
            grid.setVerticalSpacing(grid_v_gap)

            for idx, (app_id, title, glyph, grad, accent, icon_path) in enumerate(chunk):
                row = idx // GRID_COLS
                col = idx % GRID_COLS
                tile = AppSquircleTile(
                    app_id=app_id,
                    title=title,
                    icon_glyph=glyph,
                    gradient=grad,
                    accent_color=accent,
                    icon_path=icon_path,
                    theme_name=self._theme_name,
                    size_preset=preset_key,
                    parent=page,
                )
                tile.app_clicked.connect(self._on_tile_clicked)
                tile.btn_squircle.installEventFilter(self)
                self._tiles[app_id] = tile
                if app_id in mod_map:
                    self._module_tiles[app_id] = mod_map[app_id]
                if app_id in self._badge_cache:
                    b_text, b_color = self._badge_cache[app_id]
                    tile.set_badge(b_text, b_color)
                grid.addWidget(tile, row, col, Qt.AlignCenter)

            # Заполняем пустые ячейки спейсерами, чтобы сетка 4x2 всегда сохраняла геометрию
            for empty_idx in range(len(chunk), PAGE_SIZE):
                row = empty_idx // GRID_COLS
                col = empty_idx % GRID_COLS
                grid.addItem(
                    QSpacerItem(tile_w, tile_h, QSizePolicy.Fixed, QSizePolicy.Fixed),
                    row,
                    col,
                )

            self.pager.addWidget(page)

        self._rebuild_page_dots()
        target_page = max(0, min(current_page, self.pager.count() - 1))
        self.pager.setCurrentIndex(target_page)
        self._update_page_dots(target_page)

    def _rebuild_page_dots(self) -> None:
        while self.dots_layout.count() > 0:
            item = self.dots_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        self._page_dots.clear()

        total = self.pager.count()
        if total <= 1:
            self.dots_container.hide()
            return
        self.dots_container.show()
        for _ in range(total):
            dot = QFrame(self.dots_container)
            dot.setProperty("pageDot", "true")
            dot.setProperty("active", "false")
            dot.setFocusPolicy(Qt.NoFocus)
            dot.setFixedSize(8, 8)
            self._page_dots.append(dot)
            self.dots_layout.addWidget(dot)

    def _update_page_dots(self, active_idx: int) -> None:
        for idx, dot in enumerate(self._page_dots):
            is_active = idx == active_idx
            dot.setProperty("active", "true" if is_active else "false")
            dot.setFixedSize(20 if is_active else 8, 8)
            dot.style().unpolish(dot)
            dot.style().polish(dot)

    def _on_tile_clicked(self, app_id: str) -> None:
        if self._swipe_consumed:
            self._swipe_consumed = False
            return
        bus.open_app_requested.emit(app_id)

    def switch_page(self, index: int) -> None:
        if 0 <= index < self.pager.count():
            self.pager.setCurrentIndex(index)

    def eventFilter(self, watched, event) -> bool:
        etype = event.type()
        if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._swipe_start_pos = QPointF(event.globalPosition())
            self._swipe_consumed = False
        elif etype == QEvent.MouseMove and self._swipe_start_pos is not None:
            delta = event.globalPosition() - self._swipe_start_pos
            if abs(delta.x()) >= SWIPE_THRESHOLD_PX and abs(delta.x()) > abs(delta.y()):
                self._swipe_consumed = True
        elif etype == QEvent.MouseButtonRelease and self._swipe_start_pos is not None:
            delta = QPointF(event.globalPosition()) - self._swipe_start_pos
            self._swipe_start_pos = None
            if abs(delta.x()) >= SWIPE_THRESHOLD_PX and abs(delta.x()) > abs(delta.y()):
                if isinstance(watched, QPushButton):
                    watched.setDown(False)
                self._swipe_consumed = False
                self._handle_horizontal_swipe(delta.x())
                return True
            self._swipe_consumed = False
        return super().eventFilter(watched, event)

    def _handle_horizontal_swipe(self, dx: float) -> None:
        cur = self.pager.currentIndex()
        total = self.pager.count()
        if dx < 0 and cur < total - 1:
            self.pager.setCurrentIndex(cur + 1)
        elif dx > 0:
            if cur > 0:
                self.pager.setCurrentIndex(cur - 1)
            else:
                bus.dashboard_toggle_requested.emit()

    def _set_live_badge(self, app_id: str, text: str, color: str) -> None:
        if text:
            self._badge_cache[app_id] = (text, color)
        else:
            self._badge_cache.pop(app_id, None)
        tile = self._tiles.get(app_id)
        if tile is not None:
            tile.set_badge(text, color)

    def _on_sensors_updated(self, data: dict) -> None:
        self._set_live_badge("telemetry", "", "")

    def _on_master_volume_changed(self, level: float, is_muted: bool) -> None:
        self._set_live_badge("audio", "", "")

    def _on_media_state_changed(self, state: dict) -> None:
        is_playing = isinstance(state, dict) and bool(state.get("is_playing"))
        target_id = state.get("module_id") if isinstance(state, dict) else None
        if not isinstance(target_id, str) or not target_id:
            target_id = None

        prev_id = getattr(self, "_active_media_badge_id", None)
        if prev_id and (not is_playing or prev_id != target_id):
            self._set_live_badge(prev_id, "", STATUS_DANGER)
            self._active_media_badge_id = None

        if is_playing and target_id:
            self._set_live_badge(target_id, "▶", STATUS_DANGER)
            self._active_media_badge_id = target_id

    def _on_peripherals_updated(self, devices: list) -> None:
        low_count = sum(1 for d in (devices or []) if isinstance(d, dict) and d.get("is_low_battery"))
        if low_count > 0:
            self._set_live_badge("showcase", f"🔋{low_count}", STATUS_WARNING)
        else:
            self._set_live_badge("showcase", "", STATUS_WARNING)

    def _on_theme_changed(self, theme_name: str) -> None:
        self.apply_theme(theme_name)

    def _on_app_config_updated(self, config_data: dict) -> None:
        try:
            new_cfg = AppConfig.model_validate(config_data)
        except Exception:
            return
        self._config = new_cfg
        self._reload_wallpaper_source()
        self.rebuild_tiles()
        self.update()

    def apply_theme(self, theme_name: str) -> None:
        self._theme_name = theme_name
        self.setStyleSheet(build_home_qss(theme_name))
        for tile in self._tiles.values():
            tile.apply_theme(theme_name)
        self._update_page_dots(self.pager.currentIndex() if self.pager.count() > 0 else 0)

    def retranslate_ui(self) -> None:
        self.lbl_empty.setText(t("duckmain.home.empty"))
        for app_id, desc in self._module_tiles.items():
            tile = self._tiles.get(app_id)
            if tile is not None:
                tile.set_title(t(desc.sidebar_title_key))

    def cleanup(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.theme_changed, self._on_theme_changed),
                (bus.app_config_updated, self._on_app_config_updated),
                (bus.sensors_updated, self._on_sensors_updated),
                (bus.master_volume_changed, self._on_master_volume_changed),
                (bus.media_state_changed, self._on_media_state_changed),
                (bus.peripherals_updated, self._on_peripherals_updated),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
        super().cleanup()
