"""
Левый док оболочки DuckMain Shell (80x600 / 104x600 px) с интерактивным статус-баром,
MRU-стеком последних приложений (3-4 слота) и кнопкой Home / Dashboard.
"""
from __future__ import annotations

import os
import warnings
from datetime import datetime
from typing import Dict, Iterable, List, Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
)

from core.event_bus import bus
from core.i18n import t
from core.module_registry import MODULES_BY_ID, is_module_enabled, resolve_resource_path
from core.theme import TOUCH_MIN_SIZE, build_dock_qss

__all__ = ["DuckMainDock"]

MAX_MRU_SLOTS = 4
DEFAULT_MRU_APPS: tuple[str, ...] = ("youtube", "youtube_music", "deck", "audio")


class DuckMainDock(QFrame):
    """Левый навигационный док DuckMain (80x600 / 104x600 px, Qt.NoFocus)."""

    status_clicked = Signal()

    def __init__(
        self,
        theme_name: str = "obsidian",
        dock_width: int = 104,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("duckmain_dock")
        self._dock_width: int = max(80, int(dock_width))
        self.setFixedWidth(self._dock_width)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._theme_name: str = theme_name
        self._mru_apps: List[str] = list(DEFAULT_MRU_APPS[:MAX_MRU_SLOTS])
        self._mru_order: List[str] = list(self._mru_apps)
        self._pinned_apps: List[str] = []
        self._custom_titles: Dict[str, str] = {}
        self._custom_media_services: Dict[str, object] = {}
        self._active_app_id: Optional[str] = None
        self._workspace_mode: str = "home"  # "home" | "dashboard" | "app"

        self._is_muted: bool = False
        self._has_low_battery: bool = False
        self._input_locked: bool = False

        self._slot_buttons: List[QPushButton] = []
        self._slot_app_ids: List[Optional[str]] = []
        self._disabled_modules: set[str] = set(
            getattr(getattr(parent, "config", None), "disabled_modules", ()) or ()
        )
        self._is_cleaned_up: bool = False

        self._init_ui()
        self.apply_theme(self._theme_name)
        self.retranslate_ui()
        self._update_clock()
        self._update_indicators()
        self._refresh_mru_slots()
        self._update_home_button()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(15000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()

        bus.master_volume_changed.connect(self._on_master_volume_changed)
        bus.peripherals_updated.connect(self._on_peripherals_updated)
        bus.input_lock_toggled.connect(self._on_input_lock_toggled)
        bus.language_changed.connect(self._on_language_changed)
        bus.theme_changed.connect(self._on_theme_changed)
        bus.app_config_updated.connect(self._on_app_config_updated)
        self.destroyed.connect(self._on_destroyed)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(8)

        # Зона 1 — Интерактивный Status Bar (верх, 88x86 px при ширине 104 px)
        is_large = self._dock_width >= 104
        status_size = QSize(88, 86) if is_large else QSize(64, 68)
        slot_size = QSize(76, 72) if is_large else QSize(56, 56)

        self.btn_status = QPushButton(self)
        self.btn_status.setObjectName("dock_status_btn")
        self.btn_status.setFixedSize(status_size)
        self.btn_status.setFocusPolicy(Qt.NoFocus)
        self.btn_status.clicked.connect(self.status_clicked.emit)

        status_layout = QVBoxLayout(self.btn_status)
        status_layout.setContentsMargins(2, 6, 2, 6)
        status_layout.setSpacing(2)

        self.lbl_clock = QLabel("00:00", self.btn_status)
        self.lbl_clock.setObjectName("dock_clock")
        self.lbl_clock.setAlignment(Qt.AlignCenter)
        self.lbl_clock.setFocusPolicy(Qt.NoFocus)
        self.lbl_clock.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.lbl_indicators = QLabel("🔊", self.btn_status)
        self.lbl_indicators.setObjectName("dock_indicators")
        self.lbl_indicators.setAlignment(Qt.AlignCenter)
        self.lbl_indicators.setFocusPolicy(Qt.NoFocus)
        self.lbl_indicators.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        status_layout.addWidget(self.lbl_clock)
        status_layout.addWidget(self.lbl_indicators)
        layout.addWidget(self.btn_status, alignment=Qt.AlignHCenter)

        layout.addSpacerItem(QSpacerItem(20, 8, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # Зона 2 — MRU / Active Apps Stack (до 4 слотов 76x72 px)
        for idx in range(MAX_MRU_SLOTS):
            btn = QPushButton("", self)
            btn.setObjectName(f"dock_mru_slot_{idx}")
            btn.setProperty("dockSlot", "true")
            btn.setProperty("active", "false")
            btn.setFixedSize(slot_size)
            btn.setMinimumSize(QSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE))
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _checked=False, slot_idx=idx: self._on_slot_clicked(slot_idx))
            self._slot_buttons.append(btn)
            self._slot_app_ids.append(None)
            layout.addWidget(btn, alignment=Qt.AlignHCenter)

        layout.addSpacerItem(QSpacerItem(20, 8, QSizePolicy.Minimum, QSizePolicy.Expanding))

        # Зона 3 — Кнопка Home / Dashboard (низ, 76x72 px)
        self.btn_home = QPushButton("⊞", self)
        self.btn_home.setObjectName("dock_home_btn")
        self.btn_home.setFixedSize(slot_size)
        self.btn_home.setMinimumSize(QSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE))
        self.btn_home.setFocusPolicy(Qt.NoFocus)
        self.btn_home.clicked.connect(self._on_home_clicked)
        layout.addWidget(self.btn_home, alignment=Qt.AlignHCenter)

    def set_dock_width(self, dock_width: int) -> None:
        """Обновить ширину дока и габариты тач-кнопок."""
        self._dock_width = max(80, int(dock_width))
        self.setFixedWidth(self._dock_width)
        is_large = self._dock_width >= 104
        status_size = QSize(88, 86) if is_large else QSize(64, 68)
        slot_size = QSize(76, 72) if is_large else QSize(56, 56)
        self.btn_status.setFixedSize(status_size)
        icon_size = self._dock_icon_size()
        for btn in self._slot_buttons:
            btn.setFixedSize(slot_size)
            btn.setIconSize(icon_size)
        self.btn_home.setFixedSize(slot_size)
        self.btn_home.setIconSize(icon_size)

    def _dock_icon_size(self) -> QSize:
        return QSize(42, 42) if self._dock_width >= 104 else QSize(34, 34)

    def _on_destroyed(self, *args) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        """Безопасная отписка от шины EventBus и остановка таймера."""
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True

        if hasattr(self, "_clock_timer") and self._clock_timer.isActive():
            self._clock_timer.stop()

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.master_volume_changed, self._on_master_volume_changed),
                (bus.peripherals_updated, self._on_peripherals_updated),
                (bus.input_lock_toggled, self._on_input_lock_toggled),
                (bus.language_changed, self._on_language_changed),
                (bus.theme_changed, self._on_theme_changed),
                (bus.app_config_updated, self._on_app_config_updated),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass

    def _on_language_changed(self, _lang_code: str) -> None:
        self.retranslate_ui()

    def _on_theme_changed(self, theme_name: str) -> None:
        self.apply_theme(theme_name)

    def _on_app_config_updated(self, config_data: dict) -> None:
        if isinstance(config_data, dict) and "disabled_modules" in config_data:
            self.set_disabled_modules(config_data.get("disabled_modules") or ())

    def set_disabled_modules(self, disabled_modules: Optional[Iterable[str]]) -> None:
        """Обновить фильтр отключённых модулей и перерисовать MRU-слоты."""
        self._disabled_modules = set(disabled_modules or ())
        self._refresh_mru_slots()

    def set_custom_media_services(self, services: Optional[Iterable[object]]) -> None:
        """Обновить реестр пользовательских веб-сервисов для отображения иконок и названий в MRU."""
        self._custom_media_services = {
            getattr(svc, "id", ""): svc
            for svc in (services or ())
            if getattr(svc, "id", "")
        }
        self._refresh_mru_slots()

    def apply_theme(self, theme_name: str) -> None:
        """Применить QSS выбранной темы ('obsidian' | 'duckmain')."""
        self._theme_name = theme_name
        self.setStyleSheet(build_dock_qss(theme_name))
        self._refresh_mru_slots()

    def retranslate_ui(self) -> None:
        """Обновить локализованные подсказки элементов дока."""
        self.btn_status.setToolTip(t("duckmain.dock.status_tooltip"))
        self._update_home_button()
        self._refresh_mru_slots()

    def _update_clock(self) -> None:
        self.lbl_clock.setText(datetime.now().strftime("%H:%M"))

    def _update_indicators(self) -> None:
        parts = ["🔇" if self._is_muted else "🔊"]
        if self._has_low_battery:
            parts.append("🪫")
        if self._input_locked:
            parts.append("🔒")
        self.lbl_indicators.setText(" ".join(parts))

    def _on_master_volume_changed(self, _level: float, is_muted: bool) -> None:
        self._is_muted = bool(is_muted)
        self._update_indicators()

    def _on_peripherals_updated(self, devices: list) -> None:
        low = False
        for item in devices or []:
            if not isinstance(item, dict):
                continue
            if item.get("is_low_battery"):
                low = True
                break
            pct = item.get("battery_percent")
            if isinstance(pct, (int, float)) and 0 <= pct <= 15:
                low = True
                break
        if self._has_low_battery != low:
            self._has_low_battery = low
            self._update_indicators()

    def _on_input_lock_toggled(self, locked: bool) -> None:
        self._input_locked = bool(locked)
        self._update_indicators()

    def _resolve_app_visual(self, app_id: str) -> tuple[str, str, Optional[str]]:
        """Вернуть (icon_text, display_title, icon_path) для module_id или 'app:<process>'."""
        desc = MODULES_BY_ID.get(app_id)
        if desc is not None:
            return desc.icon, t(desc.sidebar_title_key), resolve_resource_path(desc.icon_path)

        custom = self._custom_titles.get(app_id)
        if app_id.startswith("web:"):
            svc_id = app_id[4:].strip()
            svc = self._custom_media_services.get(svc_id)
            if svc is not None:
                title = getattr(svc, "label", None) or custom or svc_id
                icon_path = resolve_resource_path(getattr(svc, "icon_path", None))
                icon = title[:2].upper() if title else "🌐"
                return icon, title, icon_path

        if app_id.startswith("app:"):
            proc = app_id[4:].strip()
            title = custom or proc or app_id
            base = proc.removesuffix(".exe").strip()
            icon = base[:2].upper() if base else "🖥"
            return icon, title, None

        title = custom or app_id
        icon = title[:2].upper() if title else "•"
        return icon, title, None

    def _touch_mru_order(self, app_id: str) -> None:
        if app_id in self._mru_order:
            self._mru_order.remove(app_id)
        self._mru_order.append(app_id)

    def _find_eviction_candidate(self) -> Optional[str]:
        pinned = set(self._pinned_apps)
        for candidate in self._mru_order:
            if candidate in self._mru_apps and candidate != self._active_app_id and candidate not in pinned:
                return candidate
        for candidate in self._mru_apps:
            if candidate != self._active_app_id and candidate not in pinned:
                return candidate
        return None

    def push_mru(self, app_id: str, title: Optional[str] = None) -> None:
        """Добавить приложение в MRU-стек без сдвига уже добавленных слотов."""
        if not app_id or not is_module_enabled(app_id, self._disabled_modules):
            return
        if title:
            self._custom_titles[app_id] = title

        if app_id in self._mru_apps:
            self._touch_mru_order(app_id)
            self.set_active_app(app_id)
            return

        if len(self._mru_apps) < MAX_MRU_SLOTS:
            self._mru_apps.append(app_id)
            self._touch_mru_order(app_id)
        else:
            victim = self._find_eviction_candidate()
            if victim is None:
                return
            idx = self._mru_apps.index(victim)
            self._mru_apps[idx] = app_id
            if victim in self._mru_order:
                self._mru_order.remove(victim)
            self._touch_mru_order(app_id)

        self._refresh_mru_slots()

    def set_mru_apps(self, app_ids: List[str]) -> None:
        """Полностью обновить список MRU-слотов (до MAX_MRU_SLOTS)."""
        self._mru_apps = [aid for aid in app_ids if aid][:MAX_MRU_SLOTS]
        self._mru_order = list(self._mru_apps)
        self._refresh_mru_slots()

    def set_pinned_apps(self, app_ids: List[str]) -> None:
        """Задать список закреплённых app_id, не подлежащих вытеснению."""
        self._pinned_apps = [aid for aid in app_ids if aid][:MAX_MRU_SLOTS]

    def set_active_app(self, app_id: Optional[str]) -> None:
        """Подсветить активное приложение в MRU-стеке."""
        self._active_app_id = app_id
        self._refresh_mru_slots()

    def set_workspace_mode(self, mode: str) -> None:
        """Установить режим рабочей области: 'home' | 'dashboard' | 'app'."""
        if mode in ("home", "dashboard", "app"):
            self._workspace_mode = mode
            self._update_home_button()

    def _refresh_mru_slots(self) -> None:
        icon_size = self._dock_icon_size()
        visible_mru = [
            aid for aid in self._mru_apps
            if is_module_enabled(aid, self._disabled_modules)
        ]
        for idx, btn in enumerate(self._slot_buttons):
            if idx < len(visible_mru):
                app_id = visible_mru[idx]
                icon_text, title, icon_path = self._resolve_app_visual(app_id)
                is_active = app_id == self._active_app_id
                self._slot_app_ids[idx] = app_id
                if icon_path and os.path.isfile(icon_path):
                    btn.setText("")
                    btn.setIcon(QIcon(icon_path))
                    btn.setIconSize(icon_size)
                else:
                    btn.setIcon(QIcon())
                    btn.setText(icon_text)
                btn.setToolTip(t("duckmain.dock.app_tooltip", name=title))
                btn.setVisible(True)
                btn.setProperty("active", "true" if is_active else "false")
            else:
                self._slot_app_ids[idx] = None
                btn.setIcon(QIcon())
                btn.setText("")
                btn.setToolTip("")
                btn.setVisible(False)
                btn.setProperty("active", "false")

            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_slot_clicked(self, slot_idx: int) -> None:
        if 0 <= slot_idx < len(self._slot_app_ids):
            app_id = self._slot_app_ids[slot_idx]
            if app_id:
                bus.open_app_requested.emit(app_id)

    def _update_home_button(self) -> None:
        if self._workspace_mode == "home":
            rel_icon = "resources/icons/apple/dashboard.svg"
            fallback_text = "◫"
            tooltip_key = "duckmain.dock.dashboard_tooltip"
        else:
            rel_icon = "resources/icons/apple/home.svg"
            fallback_text = "⊞"
            tooltip_key = "duckmain.dock.home_tooltip"

        icon_path = resolve_resource_path(rel_icon)
        if icon_path and os.path.isfile(icon_path):
            self.btn_home.setText("")
            self.btn_home.setIcon(QIcon(icon_path))
            self.btn_home.setIconSize(self._dock_icon_size())
        else:
            self.btn_home.setIcon(QIcon())
            self.btn_home.setText(fallback_text)
        self.btn_home.setToolTip(t(tooltip_key))

    def _on_home_clicked(self) -> None:
        if self._workspace_mode == "app":
            bus.home_requested.emit()
        else:
            bus.dashboard_toggle_requested.emit()
