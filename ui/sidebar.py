"""
Сайдбар управления DuckDock (80x600) с крупными кнопками под касания пальцем
и сквозным сенсорным Mini Media Bar для управления воспроизведением.
"""
import os
import warnings
from typing import Iterable, Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.i18n import t
from core.module_registry import (
    SIDEBAR_MODULES,
    get_settings_module_id_for_sidebar_index,
    is_module_enabled,
    resolve_resource_path,
)

from core.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_GLOW,
    ACCENT_BLUE_LIGHT,
    ACCENT_BLUE_PRESSED,
    BORDER_HOVER,
    BORDER_SURFACE_1,
    BORDER_SURFACE_2,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SM,
    STATUS_DANGER,
    STATUS_DANGER_DARK,
    SURFACE_1_PANEL,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
    TOUCH_MIN_SIZE,
)

__all__ = ["SidebarDock"]

SIDEBAR_QSS = f"""
QFrame#sidebar {{
    background-color: {SURFACE_1_PANEL};
    border-right: 1px solid {BORDER_SURFACE_1};
}}

QScrollArea#sidebar_scroll,
QWidget#sidebar_nav_container {{
    background: transparent;
    border: none;
}}

QPushButton.sidebar-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_LG}px;
    font-size: 20px;
    font-weight: bold;
}}

QPushButton.sidebar-btn:pressed {{
    background-color: {ACCENT_BLUE_PRESSED};
    color: #ffffff;
    border-color: {ACCENT_BLUE_LIGHT};
}}

QPushButton.sidebar-btn[active="true"] {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

/* Сквозной Mini Media Bar */
QFrame#mini_media_bar {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_MD}px;
}}

QLabel#media_title {{
    color: {ACCENT_BLUE_GLOW};
    font-size: 10px;
    font-weight: bold;
    padding: 2px;
}}

QPushButton.mini-media-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_PRIMARY_HIGH};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_SM}px;
    font-size: 11px;
}}

QPushButton.mini-media-btn:pressed {{
    background-color: {ACCENT_BLUE};
    color: #ffffff;
    border-color: {ACCENT_BLUE_GLOW};
}}

QPushButton.action-btn {{
    background-color: {SURFACE_2_CARD};
    color: {TEXT_SECONDARY_MED};
    border: 1px solid {BORDER_HOVER};
    border-radius: {RADIUS_LG}px;
    font-size: 16px;
}}

QPushButton.action-btn:pressed {{
    background-color: {SURFACE_3_HOVER};
    color: {TEXT_PRIMARY_HIGH};
}}

QPushButton.action-btn[toggled_state="true"] {{
    background-color: {STATUS_DANGER_DARK};
    color: #ffffff;
    border-color: {STATUS_DANGER};
}}
"""


class SidebarDock(QFrame):
    """Сайдбар для сенсорного экрана 80x600."""

    def __init__(self, parent=None, disabled_modules: Optional[Iterable[str]] = None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(80)
        self.setStyleSheet(SIDEBAR_QSS)

        self._active_tab = 0
        self._buttons = []
        self._dynamic_buttons = []
        if disabled_modules is not None:
            self._disabled_modules: set[str] = set(disabled_modules)
        elif parent is not None and hasattr(parent, "config") and hasattr(parent.config, "disabled_modules"):
            self._disabled_modules = set(parent.config.disabled_modules or ())
        else:
            self._disabled_modules = set()

        self._init_ui()
        self._apply_visibility_and_layout()
        self._is_i18n_connected = True
        bus.tab_changed.connect(self._sync_tab)
        bus.language_changed.connect(self._on_language_changed)
        bus.app_config_updated.connect(self._on_app_config_updated)
        self.destroyed.connect(self._on_destroyed)

    def _on_destroyed(self, *args):
        self.cleanup()

    def cleanup(self):
        """Безопасная отписка от шины EventBus при закрытии или уничтожении."""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.tab_changed, self._sync_tab),
                (bus.app_config_updated, self._on_app_config_updated),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
            if getattr(self, "_is_i18n_connected", False):
                self._is_i18n_connected = False
                try:
                    bus.language_changed.disconnect(self._on_language_changed)
                except Exception:
                    pass

    def _on_language_changed(self, lang_code: str):
        self.retranslate_ui()

    def _on_app_config_updated(self, config_data: dict) -> None:
        if isinstance(config_data, dict) and "disabled_modules" in config_data:
            self.set_disabled_modules(config_data.get("disabled_modules") or ())

    def set_disabled_modules(self, disabled_modules: Optional[Iterable[str]]) -> None:
        """Обновить список отключённых модулей и перестроить видимость/компоновку кнопок."""
        self._disabled_modules = set(disabled_modules or ())
        self._apply_visibility_and_layout()

    def retranslate_ui(self):
        """Динамическое обновление локализованных подсказок кнопок сайдбара."""
        for desc in SIDEBAR_MODULES:
            btn = self._nav_buttons_by_id.get(desc.module_id)
            if btn is not None:
                btn.setToolTip(t(desc.sidebar_title_key))
        self.btn_settings.setToolTip(t("sidebar.tabs.settings"))

    def _sync_tab(self, index: int):
        if self._active_tab != index:
            self._active_tab = index
            self._update_button_states()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.nav_scroll_area = QScrollArea(self)
        self.nav_scroll_area.setObjectName("sidebar_scroll")
        self.nav_scroll_area.setFocusPolicy(Qt.NoFocus)
        self.nav_scroll_area.viewport().setFocusPolicy(Qt.NoFocus)
        self.nav_scroll_area.setWidgetResizable(True)
        self.nav_scroll_area.setFrameShape(QFrame.NoFrame)
        self.nav_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_scroll_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._nav_container = QWidget(self.nav_scroll_area)
        self._nav_container.setObjectName("sidebar_nav_container")
        self._nav_container.setFocusPolicy(Qt.NoFocus)

        self._nav_layout = QVBoxLayout(self._nav_container)
        self._nav_layout.setContentsMargins(0, 0, 0, 0)
        self._nav_layout.setSpacing(6)

        self._nav_buttons_by_id = {}
        for desc in SIDEBAR_MODULES:
            idx = int(desc.sidebar_index)  # type: ignore[arg-type]
            btn = self._create_nav_button(desc.icon, t(desc.sidebar_title_key), idx)
            self._nav_buttons_by_id[desc.module_id] = btn
            self._nav_layout.addWidget(btn)

        # Обратная совместимость атрибутов кнопок для тестов
        self.btn_yt = self._nav_buttons_by_id["youtube"]
        self.btn_youtube_music = self._nav_buttons_by_id["youtube_music"]
        self.btn_twitch = self._nav_buttons_by_id["twitch"]
        self.btn_sensors = self._nav_buttons_by_id["telemetry"]
        self.btn_deck = self._nav_buttons_by_id["deck"]
        self.btn_audio = self._nav_buttons_by_id["audio"]
        self.btn_showcase = self._nav_buttons_by_id["showcase"]

        # Распорка внутри скролл-области после встроенных и динамических вкладок
        self._dynamic_insert_index = self._nav_layout.count()
        self._nav_layout.addStretch(1)
        self.nav_scroll_area.setWidget(self._nav_container)
        layout.addWidget(self.nav_scroll_area, stretch=1)

        # Settings Center (Открытие полного центра настроек на 27" экране)
        self.btn_settings = QPushButton("⚙")
        self.btn_settings.setObjectName("settings_toolB")
        self.btn_settings.setProperty("class", "action-btn")
        self.btn_settings.setFixedSize(QSize(64, 48))
        self.btn_settings.setFocusPolicy(Qt.NoFocus)
        self.btn_settings.setToolTip(t("sidebar.tabs.settings"))
        self.btn_settings.clicked.connect(self._open_settings_center)
        layout.addWidget(self.btn_settings)

        self._update_button_states()

    def _apply_visibility_and_layout(self) -> None:
        """Применить фильтр disabled_modules и адаптировать высоту кнопок под высоту сайдбара (600 px)."""
        for desc in SIDEBAR_MODULES:
            btn = self._nav_buttons_by_id.get(desc.module_id)
            if btn is not None:
                btn.setVisible(is_module_enabled(desc.module_id, self._disabled_modules))

        visible_count = sum(1 for btn, _ in self._buttons if not btn.isHidden())
        total_h = self.height() if self.height() > 0 else 600
        # 16 px вертикальные отступы (8+8), 48 px кнопка настроек, 6 px отступ над ней
        available_h = max(200, total_h - 16 - 48 - 6)
        spacing = 6
        if visible_count > 0:
            target_h = (available_h - max(0, visible_count - 1) * spacing) // visible_count
            btn_h = max(TOUCH_MIN_SIZE, min(60, target_h))
        else:
            btn_h = 60

        for btn, _ in self._buttons:
            btn.setFixedSize(QSize(64, btn_h))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_visibility_and_layout()

    def set_dynamic_tabs(self, tabs: list[tuple]) -> None:
        """
        Динамически добавляет/обновляет кнопки вкладок для пользовательских веб-модулей
        и отслеживаемых приложений (tab_index >= len(SIDEBAR_MODULES)).
        tabs: список кортежей (tab_index, app_name) или (tab_index, app_name, icon_path).
        """
        for btn, idx in self._dynamic_buttons:
            if (btn, idx) in self._buttons:
                self._buttons.remove((btn, idx))
            self._nav_layout.removeWidget(btn)
            btn.deleteLater()
        self._dynamic_buttons.clear()

        insert_pos = self._dynamic_insert_index
        for item in sorted(tabs, key=lambda it: it[0]):
            tab_index = item[0]
            app_name = item[1] if len(item) > 1 else ""
            icon_path = item[2] if len(item) > 2 else None
            resolved = resolve_resource_path(icon_path) if icon_path else None
            if resolved and os.path.isfile(resolved):
                btn = self._create_nav_button("", app_name or f"Tab {tab_index}", tab_index)
                btn.setIcon(QIcon(resolved))
                btn.setIconSize(QSize(28, 28))
            else:
                label = (app_name.strip()[:2].upper() if app_name and app_name.strip() else "🖥")
                btn = self._create_nav_button(label, app_name or f"Tab {tab_index}", tab_index)
            self._nav_layout.insertWidget(insert_pos, btn)
            self._dynamic_buttons.append((btn, tab_index))
            insert_pos += 1

        self._apply_visibility_and_layout()
        self._update_button_states()

    def _create_nav_button(self, icon: str, tooltip: str, tab_index: int) -> QPushButton:
        btn = QPushButton(icon)
        btn.setProperty("class", "sidebar-btn")
        btn.setFixedSize(QSize(64, 60))
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setToolTip(tooltip)
        btn.clicked.connect(lambda: self._on_tab_clicked(tab_index))
        self._buttons.append((btn, tab_index))
        return btn

    def _on_tab_clicked(self, index: int):
        self._active_tab = index
        self._update_button_states()
        bus.tab_changed.emit(index)

    def _update_button_states(self):
        for btn, idx in self._buttons:
            is_active = (idx == self._active_tab)
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _open_settings_center(self):
        from modules.settings.center.manager import SettingsCenterManager

        target_module_id = get_settings_module_id_for_sidebar_index(self._active_tab)
        SettingsCenterManager.open_settings(module_id=target_module_id)
