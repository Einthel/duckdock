"""
Главное окно оболочки DuckDock (800x600 / 1024x600, Frameless, WS_EX_NOACTIVATE).
Размещается на вспомогательном сенсорном экране.
"""
import subprocess
from ctypes import wintypes
from typing import Dict, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QWidget,
)

from core.event_bus import bus
from core.focus_guardian import FocusGuardian
from core.i18n import I18nManager, t
from core.mouse_barrier import MouseBarrier
from core.touch_filter import TouchCursorFilter
from core.window_manager import ProcessWatcher, WindowManager
from modules.audio.settings_tab import AudioSettingsTab
from modules.audio.view import AudioMixerView
from modules.deck.editor.settings_tab import DeckSettingsTab
from modules.deck.view import DeckView
from modules.media.models import WebAppSpec
from modules.media.service import MediaService
from modules.media.settings_tab import MediaSettingsTab
from modules.media.view import WebAppView
from modules.peripherals.models import PeripheralsConfig as PeripheralsModuleConfig
from modules.peripherals.service import PeripheralsService
from modules.peripherals.settings_tab import PeripheralsSettingsTab
from modules.settings.center.duckmain_tab import DuckMainSettingsTab
from modules.settings.center.manager import SettingsCenterManager
from core.config_schema import AppConfig
from core.module_registry import (
    MODULES_BY_ID,
    SIDEBAR_MODULES,
    get_active_sidebar_modules,
    is_module_enabled,
)
from core.theme import (
    BORDER_HOVER,
    RADIUS_LG,
    SURFACE_0_CANVAS,
    SURFACE_2_CARD,
)
from modules.telemetry.settings_tab import TelemetrySettingsTab
from modules.telemetry.view import SensorsView
from ui.duckmain_dock import DuckMainDock
from ui.control_popover import ControlPopover
from ui.dashboard_view import DashboardView
from ui.dimmer_overlay import DimmerOverlay
from ui.home_view import HomeView
from ui.music_view import MusicView
from ui.showcase_view import ShowcaseView
from ui.sidebar import SidebarDock

MAIN_QSS = f"""
QMainWindow {{
    background-color: {SURFACE_0_CANVAS};
}}

QStackedWidget {{
    background-color: {SURFACE_0_CANVAS};
}}

QFrame.placeholder-card {{
    background-color: {SURFACE_2_CARD};
    border: 1px dashed {BORDER_HOVER};
    border-radius: {RADIUS_LG}px;
    padding: 24px;
}}
"""

class MainWindow(QMainWindow):
    """Главный контейнер оконного менеджера и дашборда второго экрана."""

    def __init__(self, config: AppConfig):
        super().__init__()
        self.config = config
        I18nManager().set_language(self.config.language, emit_signal=False)
        self.mouse_barrier = MouseBarrier()
        self.focus_guardian = FocusGuardian(
            subscreen_rect=self.config.display.fallback_geometry,
            restore_delay_ms=self.config.stealth.focus_restore_delay_ms,
            cursor_restore_delay_ms=self.config.stealth.cursor_restore_delay_ms,
            parent=self,
        )
        self.window_manager = WindowManager()

        self._init_window_flags()
        self._init_ui()
        self._connect_signals()
        SettingsCenterManager.register_tab_factory("media", lambda: MediaSettingsTab())
        SettingsCenterManager.register_tab_factory("telemetry", lambda: TelemetrySettingsTab())
        SettingsCenterManager.register_tab_factory(
            "deck",
            lambda: DeckSettingsTab(
                audio_manager=getattr(getattr(self, "page_audio", None), "audio_manager", None),
                audio_devices_provider=self._deck_audio_devices_provider,
            ),
        )
        SettingsCenterManager.register_tab_factory("audio", lambda: AudioSettingsTab())
        SettingsCenterManager.register_tab_factory("peripherals", lambda: PeripheralsSettingsTab())
        SettingsCenterManager.register_tab_factory("duckmain", lambda: DuckMainSettingsTab())

        # Позиционирование на второй монитор
        self.reposition_to_subscreen()

        # Фоновый наблюдатель за процессами сторонних приложений (Спринт 2)
        tracked_names = [app.process_name for app in self.config.tracked_apps if app.auto_tile]
        self.process_watcher = ProcessWatcher(
            window_manager=self.window_manager,
            tracked_apps=tracked_names,
            poll_interval_ms=1500,
            parent=self,
        )
        self.process_watcher.window_discovered.connect(self._on_external_window_discovered)
        self.process_watcher.window_lost.connect(self._on_external_window_lost)
        self.process_watcher.start()

        # Фоновый сервис мониторинга заряда беспроводной периферии
        self.peripherals_service = PeripheralsService(
            config=PeripheralsModuleConfig.model_validate(self.config.peripherals.model_dump()),
            parent=self,
        )
        self.peripherals_service.start()

        # 1. Запуск Focus Guardian hook
        if self.config.stealth.enable_stealth_focus:
            self.focus_guardian.start_hook()

        # 2. Инициализация Touch Event Filter & Swipe Engine
        qapp = QApplication.instance()
        if qapp:
            qapp.aboutToQuit.connect(self._cleanup)

        if self.config.stealth.anti_cursor_warp:
            self.touch_filter = TouchCursorFilter(self.focus_guardian, self)
            if qapp:
                qapp.installEventFilter(self.touch_filter)

        # 3. Таймер барьера мыши и трекера положения курсора (30 мс)
        self._barrier_timer = QTimer(self)
        self._barrier_timer.setInterval(30)
        self._barrier_timer.timeout.connect(self._on_barrier_tick)
        self._barrier_timer.start()

        # Активация аппаратного барьера мыши согласно конфигурации
        if self.config.stealth.mouse_barrier_enabled:
            self.mouse_barrier.enable()
        else:
            self.mouse_barrier.disable()

        # 4. Подписка на сигналы изменения состава мониторов
        qapp = QApplication.instance()
        if qapp:
            qapp.screenAdded.connect(self._on_screens_changed)
            qapp.screenRemoved.connect(self._on_screens_changed)

        # Применение WS_EX_NOACTIVATE после инициализации WinID
        QTimer.singleShot(100, self._apply_stealth_winapi)

    def _deck_audio_devices_provider(self) -> list[tuple[str, str]]:
        """Возвращает список (id, name) аудиоустройств вывода без импорта modules.audio в modules.deck."""
        page = getattr(self, "page_audio", None)
        mgr = getattr(page, "audio_manager", None) if page is not None else None
        if mgr is None or not hasattr(mgr, "get_playback_devices"):
            return []
        try:
            return [(getattr(d, "id", ""), getattr(d, "name", "")) for d in mgr.get_playback_devices()]
        except Exception:
            return []

    def _init_window_flags(self):
        self.setObjectName("duckdock_root")
        self.setWindowTitle(f"DuckDock - {t('common.app_subtitle')}")
        self.setWindowFlags(
            Qt.Window
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setFixedSize(self.config.display.width, self.config.display.height)
        self.setStyleSheet(MAIN_QSS)

    def _init_ui(self):
        self.central_widget = QWidget(self)
        self.central_widget.setFocusPolicy(Qt.NoFocus)
        self.central_widget.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.setCentralWidget(self.central_widget)

        self.root_layout = QHBoxLayout(self.central_widget)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)

        # 1. Левый док (dock_width x 600): Classic SidebarDock <-> DuckMainDock
        dock_width = self._resolve_dock_width(self.config)
        self.left_dock_stack = QStackedWidget(self)
        self.left_dock_stack.setObjectName("left_dock_stack")
        self.left_dock_stack.setFixedWidth(dock_width)
        self.left_dock_stack.setFocusPolicy(Qt.NoFocus)

        self.sidebar = SidebarDock(self)
        self.sidebar.setFixedWidth(dock_width)
        self.sidebar.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.left_dock_stack.addWidget(self.sidebar)

        self.duckmain_dock = DuckMainDock(
            theme_name=self.config.ui_theme,
            dock_width=dock_width,
            parent=self,
        )
        self.duckmain_dock.status_clicked.connect(self._on_duckmain_status_clicked)
        self.left_dock_stack.addWidget(self.duckmain_dock)

        self.root_layout.addWidget(self.left_dock_stack)

        # 2. Рабочая область (workspace_host: [workspace (модули 0..N), page_home])
        self.workspace_host = QStackedWidget(self)
        self.workspace_host.setFocusPolicy(Qt.NoFocus)
        self.workspace_host.setObjectName("workspace_host")
        self.workspace_host.setFixedSize(
            self.config.layout.workspace_width,
            self.config.display.height,
        )

        self.workspace = QStackedWidget(self.workspace_host)
        self.workspace.setFocusPolicy(Qt.NoFocus)
        self.workspace.setObjectName("workspace_stackedW")
        self.workspace.setFixedSize(
            self.config.layout.workspace_width,
            self.config.display.height
        )

        # Единый медиа-сервис (SmtcBridge + MediaCoordinator)
        self.media_service = MediaService(parent=self)

        # Страницы рабочей области (индексы синхронизированы с SIDEBAR_MODULES 0..6):
        service_urls = {svc.id: svc.url for svc in self.config.media.services if svc.url}
        # 0: YouTube
        self.page_youtube = WebAppView(
            spec=WebAppSpec(
                module_id="youtube",
                default_url=service_urls.get("youtube", "https://www.youtube.com"),
                title_key="media.header.youtube",
                source_name="YouTube",
            ),
            media_service=self.media_service,
            parent=self,
        )
        self.page_yt = self.page_youtube
        self.workspace.addWidget(self.page_youtube)

        # 1: YouTube Music
        self.page_youtube_music = WebAppView(
            spec=WebAppSpec(
                module_id="youtube_music",
                default_url=service_urls.get("youtube_music", "https://music.youtube.com"),
                title_key="media.header.youtube_music",
                source_name="YouTube Music",
            ),
            media_service=self.media_service,
            parent=self,
        )
        self.workspace.addWidget(self.page_youtube_music)

        # 2: Twitch
        self.page_twitch = WebAppView(
            spec=WebAppSpec(
                module_id="twitch",
                default_url=service_urls.get("twitch", "https://www.twitch.tv"),
                title_key="media.header.twitch",
                source_name="Twitch",
            ),
            media_service=self.media_service,
            parent=self,
        )
        self.workspace.addWidget(self.page_twitch)

        # 3: Sensors (AIDA64)
        self.page_sensors = SensorsView(self)
        self.workspace.addWidget(self.page_sensors)

        # 4: DuckDeck (Macro Panel & Controls)
        self.page_deck = DeckView(parent=self, workspace_width=self.config.layout.workspace_width)
        self.workspace.addWidget(self.page_deck)

        # 5: Audio Mixer (Windows Core Audio PyCaw)
        self.page_audio = AudioMixerView(self)
        self.workspace.addWidget(self.page_audio)

        # 6: Showcase & Diagnostics
        self.page_showcase = ShowcaseView(self.config, self)
        self.workspace.addWidget(self.page_showcase)

        self.workspace_host.addWidget(self.workspace)

        # Рабочий стол DuckMain (HomeView 4x2) и Dashboard (Split View)
        self.page_home = HomeView(config=self.config, theme_name=self.config.ui_theme, parent=self.workspace_host)
        self.workspace_host.addWidget(self.page_home)

        self.page_dashboard = DashboardView(
            config=self.config,
            theme_name=self.config.ui_theme,
            parent=self.workspace_host,
        )
        self.workspace_host.addWidget(self.page_dashboard)

        self.page_music = MusicView(
            theme_name=self.config.ui_theme,
            parent=self.workspace_host,
        )
        self.workspace_host.addWidget(self.page_music)

        self.root_layout.addWidget(self.workspace_host)

        # 3. Шторка быстрых действий DuckMain (над workspace, под dimmer)
        self.control_popover = ControlPopover(
            theme_name=self.config.ui_theme,
            dock_width=dock_width,
            parent=self,
        )

        # 4. Сквозной слой затемнения поверх всего окна
        self.dimmer = DimmerOverlay(self)
        self.dimmer.setGeometry(0, 0, self.config.display.width, self.config.display.height)
        self.dimmer.raise_()

        # 5. Первичная инициализация локализации, режима оболочки и динамических вкладок
        self._custom_web_pages: Dict[str, WebAppView] = {}
        self._custom_web_tab_indices: Dict[str, int] = {}
        self._tracked_app_tab_indices: Dict[str, int] = {}

        self.sidebar.set_disabled_modules(self.config.disabled_modules)
        self.duckmain_dock.set_disabled_modules(self.config.disabled_modules)
        self.duckmain_dock.set_custom_media_services(self.config.media.services)
        self.sidebar.retranslate_ui()
        self.duckmain_dock.retranslate_ui()
        self.control_popover.retranslate_ui()
        self._apply_duckmain_config(self.config)
        self.duckmain_dock.set_workspace_mode(self.config.duckmain.default_start_view)
        self._apply_shell_mode(self.config.ui_shell_mode)
        self._sync_dynamic_app_tabs()

    def _sync_dynamic_app_tabs(self) -> None:
        """
        Синхронизирует динамические страницы в workspace и кнопки в сайдбаре:
        0 .. len(SIDEBAR_MODULES)-1: встроенные модули;
        далее: пользовательские веб-модули web:<id>;
        далее: внешние приложения tracked_apps без пересечения индексов.
        """
        if not hasattr(self, "workspace") or not hasattr(self, "sidebar"):
            return

        web_base_idx = len(SIDEBAR_MODULES)
        builtin_media_ids = {"youtube", "youtube_music", "twitch"}
        custom_web_services = [
            svc
            for svc in self.config.media.services
            if svc.register_as_module
            and svc.enabled
            and svc.id not in builtin_media_ids
            and is_module_enabled(f"web:{svc.id}", self.config.disabled_modules)
        ]
        active_web_by_id = {svc.id: svc for svc in custom_web_services}

        surviving_pages: Dict[str, WebAppView] = {}
        for svc_id, page in list(self._custom_web_pages.items()):
            svc = active_web_by_id.get(svc_id)
            if svc is not None and page._spec.default_url == svc.url:
                page._spec.custom_title = svc.label
                page._spec.source_name = svc.label
                page.retranslate_ui()
                surviving_pages[svc_id] = page
            else:
                if hasattr(page, "cleanup"):
                    page.cleanup()
                page.deleteLater()

        surviving_widgets = set(surviving_pages.values())
        while self.workspace.count() > web_base_idx:
            w = self.workspace.widget(self.workspace.count() - 1)
            self.workspace.removeWidget(w)
            if w not in surviving_widgets:
                w.deleteLater()

        self._custom_web_pages.clear()
        self._custom_web_tab_indices.clear()
        self._tracked_app_tab_indices.clear()
        dynamic_tabs: list[tuple] = []

        for offset, svc in enumerate(custom_web_services):
            tab_idx = web_base_idx + offset
            mod_id = f"web:{svc.id}"
            page = surviving_pages.get(svc.id)
            if page is None:
                page = WebAppView(
                    spec=WebAppSpec(
                        module_id=mod_id,
                        default_url=svc.url,
                        title_key="media.header.youtube",
                        source_name=svc.label,
                        custom_title=svc.label,
                    ),
                    media_service=self.media_service,
                    parent=self,
                )
            self.workspace.addWidget(page)
            self._custom_web_pages[svc.id] = page
            self._custom_web_tab_indices[mod_id] = tab_idx
            dynamic_tabs.append((tab_idx, svc.label, svc.icon_path))

        app_base_idx = web_base_idx + len(custom_web_services)
        dynamic_apps = [
            app for app in self.config.tracked_apps
            if app.auto_tile and app.tab_index >= web_base_idx
        ]
        used_app_indices: set[int] = set()
        seen_app_tabs: dict[int, str] = {}
        for app in dynamic_apps:
            target_idx = app.tab_index if app.tab_index >= app_base_idx else app_base_idx
            while target_idx in used_app_indices:
                target_idx += 1
            used_app_indices.add(target_idx)
            self._tracked_app_tab_indices[app.process_name.lower()] = target_idx
            if target_idx not in seen_app_tabs:
                seen_app_tabs[target_idx] = app.name
                dynamic_tabs.append((target_idx, app.name))

        max_idx = max(used_app_indices, default=app_base_idx - 1)
        while self.workspace.count() <= max_idx:
            container = QWidget(self.workspace)
            container.setFocusPolicy(Qt.NoFocus)
            container.setStyleSheet(f"background-color: {SURFACE_0_CANVAS};")
            self.workspace.addWidget(container)

        self.sidebar.set_dynamic_tabs(dynamic_tabs)
        if hasattr(self, "duckmain_dock") and hasattr(self.duckmain_dock, "set_custom_media_services"):
            self.duckmain_dock.set_custom_media_services(self.config.media.services)

    def _connect_signals(self):
        bus.tab_changed.connect(self._on_tab_changed)
        bus.dimmer_toggle_requested.connect(self._on_dimmer_toggle)
        bus.dimmer_preview_requested.connect(self._on_dimmer_preview)
        bus.input_lock_toggled.connect(self._on_input_lock_toggled)
        bus.language_changed.connect(self._on_language_changed)
        bus.app_config_updated.connect(self._on_app_config_updated)
        bus.shell_mode_changed.connect(self._on_shell_mode_changed)
        bus.theme_changed.connect(self._on_theme_changed)
        bus.open_app_requested.connect(self._on_open_app_requested)
        bus.home_requested.connect(self._on_home_requested)
        bus.dashboard_toggle_requested.connect(self._on_dashboard_toggle_requested)

    def switch_tab_by_offset(self, offset: int):
        """Переключение активной вкладки со смещением (+1: следующая, -1: предыдущая)."""
        if not hasattr(self, "workspace") or self.workspace.count() == 0:
            return
        total = self.workspace.count()
        current = self.workspace.currentIndex()
        new_tab = (current + offset) % total
        bus.tab_changed.emit(new_tab)

    def _on_tab_changed(self, index: int):
        if hasattr(self, "workspace_host"):
            self.workspace_host.setCurrentWidget(self.workspace)
        self.workspace.setCurrentIndex(index)
        if hasattr(self, "control_popover") and not self.control_popover.isHidden():
            self.control_popover.raise_()
        if hasattr(self, "dimmer"):
            self.dimmer.raise_()

        if hasattr(self, "duckmain_dock"):
            active_id: Optional[str] = None
            for desc in SIDEBAR_MODULES:
                if desc.sidebar_index == index:
                    active_id = desc.module_id
                    break
            if active_id is None:
                for mod_id, tab_idx in self._custom_web_tab_indices.items():
                    if tab_idx == index:
                        active_id = mod_id
                        break
            if active_id is None:
                for app in self.config.tracked_apps:
                    eff_idx = self._tracked_app_tab_indices.get(app.process_name.lower(), app.tab_index)
                    if app.auto_tile and eff_idx == index:
                        active_id = f"app:{app.process_name}"
                        break
            if active_id is not None:
                self.duckmain_dock.push_mru(active_id)
                self.duckmain_dock.set_active_app(active_id)
                self.duckmain_dock.set_workspace_mode("app")

        # Управление видимостью окон сторонних приложений (Спринт 2)
        for app in self.config.tracked_apps:
            if not app.auto_tile:
                continue

            eff_idx = self._tracked_app_tab_indices.get(app.process_name.lower(), app.tab_index)
            if eff_idx == index:
                self._tile_and_show_app(app.process_name)
            elif self.config.duckmain.auto_hide_inactive_windows:
                self._hide_app(app.process_name)

    def _tile_and_show_app(self, process_name: str):
        """Бесшовный тайлинг и отображение окна внешнего приложения без активации."""
        hwnd = self.window_manager.get_cached_hwnd(process_name) or self.window_manager.find_window_by_process_name(process_name)
        if hwnd and self.window_manager.is_window_valid(hwnd):
            if self.window_manager.is_minimized(hwnd):
                self.window_manager.restore_window(hwnd)

            if self.config.duckmain.strip_window_decorations:
                self.window_manager.strip_window_decorations(hwnd)
            dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
            sidebar_w = round(self._resolve_dock_width(self.config) * dpr)
            phys_rect = self.window_manager.get_window_rect(int(self.winId()))
            if phys_rect is not None:
                rx, ry, rw, rh = phys_rect
            else:
                rx, ry, rw, rh = self.x(), self.y(), self.width(), self.height()
            wx = rx + sidebar_w
            wy = ry
            ww = max(100, rw - sidebar_w)
            wh = rh
            self.window_manager.tile_window(hwnd, (wx, wy, ww, wh))
            self.window_manager.show_window_no_activate(hwnd)
            bus.external_window_tiled.emit(process_name, hwnd)

    def _hide_app(self, process_name: str):
        """Скрытие окна внешнего приложения при переходе на другую вкладку."""
        hwnd = self.window_manager.get_cached_hwnd(process_name)
        if hwnd and self.window_manager.is_window_valid(hwnd):
            self.window_manager.hide_window(hwnd)

    def _on_external_window_discovered(self, process_name: str, hwnd: int):
        """Реакция ProcessWatcher на появление нового окна в системе."""
        if not hasattr(self, "workspace"):
            return
        is_on_workspace = (
            not hasattr(self, "workspace_host")
            or self.workspace_host.currentWidget() is self.workspace
        )
        current_tab = self.workspace.currentIndex()
        for app in self.config.tracked_apps:
            if app.process_name.lower() == process_name.lower():
                if is_on_workspace and app.tab_index == current_tab and app.auto_tile:
                    self._tile_and_show_app(process_name)
                else:
                    # Окно найдено, но вкладка не активна — держим скрытым
                    self.window_manager.hide_window(hwnd)
                break

    def _on_external_window_lost(self, process_name: str, hwnd: int):
        """Реакция ProcessWatcher на закрытие процесса."""
        print(f"[-] Окно процесса {process_name} (HWND {hwnd}) закрыто.")

    def _on_dimmer_toggle(self):
        if hasattr(self, "dimmer"):
            self.dimmer.toggle(self.config.dimmer.night_mode_opacity)
            self.dimmer.raise_()

    def _on_dimmer_preview(self, level: float):
        if hasattr(self, "dimmer"):
            self.dimmer.set_dimmer_level(level, animated=True)
            self.dimmer.raise_()

    def _on_input_lock_toggled(self, locked: bool):
        self.focus_guardian.input_lock_mode = locked

    def _on_language_changed(self, lang_code: str):
        self.setWindowTitle(f"DuckDock - {t('common.app_subtitle')}")

    def _on_app_config_updated(self, config_data: dict):
        """Горячее применение обновлённой AppConfig без перезапуска приложения."""
        try:
            new_cfg = AppConfig.model_validate(config_data)
        except Exception:
            return

        prev_dimmer = self.config.dimmer
        self.config = new_cfg
        self.focus_guardian.restore_delay_ms = new_cfg.stealth.focus_restore_delay_ms
        self.focus_guardian.cursor_restore_delay_ms = new_cfg.stealth.cursor_restore_delay_ms
        self.focus_guardian.input_lock_mode = new_cfg.stealth.lock_input_mode

        if hasattr(self, "mouse_barrier"):
            if new_cfg.stealth.mouse_barrier_enabled:
                self.mouse_barrier.enable()
            else:
                self.mouse_barrier.disable()

        if hasattr(self, "dimmer"):
            if self.dimmer.opacity > 0.05:
                if new_cfg.dimmer.night_mode_opacity != prev_dimmer.night_mode_opacity:
                    self.dimmer.set_dimmer_level(new_cfg.dimmer.night_mode_opacity, animated=False)
            elif new_cfg.dimmer.default_opacity != prev_dimmer.default_opacity:
                self.dimmer.set_dimmer_level(new_cfg.dimmer.default_opacity, animated=False)

        if hasattr(self, "process_watcher"):
            self.process_watcher.tracked_apps = [
                app.process_name for app in new_cfg.tracked_apps if app.auto_tile
            ]
            self.process_watcher.scan()
        self._sync_dynamic_app_tabs()
        if hasattr(self, "sidebar") and hasattr(self.sidebar, "set_disabled_modules"):
            self.sidebar.set_disabled_modules(new_cfg.disabled_modules)
        if hasattr(self, "duckmain_dock") and hasattr(self.duckmain_dock, "set_disabled_modules"):
            self.duckmain_dock.set_disabled_modules(new_cfg.disabled_modules)
        if hasattr(self, "workspace"):
            current_idx = self.workspace.currentIndex()
            current_disabled = any(
                desc.sidebar_index == current_idx
                and not is_module_enabled(desc.module_id, new_cfg.disabled_modules)
                for desc in SIDEBAR_MODULES
            )
            if current_disabled or current_idx < 0 or current_idx >= self.workspace.count():
                if new_cfg.ui_shell_mode == "duckmain" and hasattr(self, "page_home"):
                    self._on_home_requested()
                else:
                    active_mods = get_active_sidebar_modules(new_cfg.disabled_modules)
                    if active_mods and active_mods[0].sidebar_index is not None:
                        bus.tab_changed.emit(int(active_mods[0].sidebar_index))
        if hasattr(self, "page_home"):
            self.page_home.set_config(new_cfg)
        self._apply_duckmain_config(new_cfg)
        self._on_shell_mode_changed(new_cfg.ui_shell_mode)
        self._on_theme_changed(new_cfg.ui_theme)

        self.reposition_to_subscreen()

    @staticmethod
    def _resolve_dock_width(cfg: AppConfig) -> int:
        if cfg.duckmain.dock_size_preset == "compact":
            return 80
        return max(80, int(cfg.layout.sidebar_width))

    def _apply_duckmain_config(self, cfg: AppConfig) -> None:
        if not hasattr(self, "duckmain_dock"):
            return
        pinned: list[str] = []
        for aid in cfg.duckmain.pinned_dock_apps:
            if aid and aid not in pinned:
                pinned.append(aid)
        for app in cfg.tracked_apps:
            if app.pin_to_dock:
                aid = f"app:{app.process_name}"
                if aid not in pinned:
                    pinned.append(aid)
        self.duckmain_dock.set_pinned_apps(pinned)
        for aid in pinned:
            if aid not in self.duckmain_dock._mru_apps:
                self.duckmain_dock.push_mru(aid)
        self.duckmain_dock.set_dock_width(self._resolve_dock_width(cfg))

    def _on_duckmain_status_clicked(self):
        if hasattr(self, "control_popover"):
            self.control_popover.toggle_popover()
            if not self.control_popover.isHidden() and hasattr(self, "dimmer"):
                self.dimmer.raise_()

    def _apply_shell_mode(self, mode: str):
        is_duckmain = mode == "duckmain"
        if hasattr(self, "left_dock_stack"):
            self.left_dock_stack.setCurrentIndex(1 if is_duckmain else 0)
        if hasattr(self, "workspace_host"):
            if not is_duckmain:
                self.workspace_host.setCurrentWidget(self.workspace)
            elif hasattr(self, "duckmain_dock") and self.duckmain_dock._workspace_mode in ("home", "dashboard"):
                self._hide_all_tracked_apps()
                if self.duckmain_dock._workspace_mode == "dashboard" and hasattr(self, "page_dashboard"):
                    self.workspace_host.setCurrentWidget(self.page_dashboard)
                else:
                    self.workspace_host.setCurrentWidget(self.page_home)
        if not is_duckmain and hasattr(self, "control_popover"):
            self.control_popover.hide_popover()

    def _on_shell_mode_changed(self, mode: str):
        if mode in ("classic", "duckmain"):
            self.config.ui_shell_mode = mode
        self._apply_shell_mode(mode)

    def _on_theme_changed(self, theme_name: str):
        if theme_name in ("obsidian", "duckmain"):
            self.config.ui_theme = theme_name
        if hasattr(self, "duckmain_dock"):
            self.duckmain_dock.apply_theme(theme_name)
        if hasattr(self, "control_popover"):
            self.control_popover.apply_theme(theme_name)
        if hasattr(self, "page_home"):
            self.page_home.apply_theme(theme_name)
        if hasattr(self, "page_dashboard"):
            self.page_dashboard.apply_theme(theme_name)

    def _hide_all_tracked_apps(self) -> None:
        """Скрыть все активные окна внешних приложений при возврате на Home/Dashboard."""
        if not self.config.duckmain.auto_hide_inactive_windows:
            return
        for app in self.config.tracked_apps:
            if app.auto_tile or app.show_on_home:
                self._hide_app(app.process_name)

    def _on_open_app_requested(self, app_id: str):
        if not app_id:
            return
        if app_id == "media":
            app_id = "youtube"
        if not is_module_enabled(app_id, self.config.disabled_modules):
            return
        if app_id == "general":
            bus.open_settings_requested.emit("general", {})
            return
        if app_id == "music":
            self._hide_all_tracked_apps()
            if hasattr(self, "workspace_host") and hasattr(self, "page_music"):
                self.workspace_host.setCurrentWidget(self.page_music)
            if hasattr(self, "duckmain_dock"):
                self.duckmain_dock.push_mru("music")
                self.duckmain_dock.set_active_app("music")
                self.duckmain_dock.set_workspace_mode("app")
            bus.media_refresh_requested.emit()
            return
        desc = MODULES_BY_ID.get(app_id)
        if desc is not None and desc.sidebar_index is not None:
            if hasattr(self, "workspace_host"):
                self.workspace_host.setCurrentWidget(self.workspace)
            if hasattr(self, "duckmain_dock"):
                self.duckmain_dock.push_mru(app_id)
                self.duckmain_dock.set_active_app(app_id)
                self.duckmain_dock.set_workspace_mode("app")
            bus.tab_changed.emit(int(desc.sidebar_index))
            return

        if app_id.startswith("web:"):
            tab_idx = self._custom_web_tab_indices.get(app_id)
            if tab_idx is not None and 0 <= tab_idx < self.workspace.count():
                if hasattr(self, "workspace_host"):
                    self.workspace_host.setCurrentWidget(self.workspace)
                svc_id = app_id[4:]
                page = self._custom_web_pages.get(svc_id)
                title = page._spec.source_name if page is not None else svc_id
                if hasattr(self, "duckmain_dock"):
                    self.duckmain_dock.push_mru(app_id, title=title)
                    self.duckmain_dock.set_active_app(app_id)
                    self.duckmain_dock.set_workspace_mode("app")
                bus.tab_changed.emit(int(tab_idx))
            return

        if app_id.startswith("app:"):
            proc_name = app_id[4:].strip().lower()
            for app in self.config.tracked_apps:
                if app.process_name.lower() == proc_name:
                    eff_idx = self._tracked_app_tab_indices.get(proc_name, app.tab_index)
                    if hasattr(self, "workspace_host"):
                        self.workspace_host.setCurrentWidget(self.workspace)
                    if hasattr(self, "duckmain_dock"):
                        self.duckmain_dock.push_mru(app_id, title=app.name)
                        self.duckmain_dock.set_active_app(app_id)
                        self.duckmain_dock.set_workspace_mode("app")
                    if 0 <= eff_idx < self.workspace.count():
                        bus.tab_changed.emit(int(eff_idx))
                    hwnd = (
                        self.window_manager.get_cached_hwnd(app.process_name)
                        or self.window_manager.find_window_by_process_name(app.process_name)
                    )
                    if hwnd and self.window_manager.is_window_valid(hwnd):
                        self._tile_and_show_app(app.process_name)
                    elif app.exe_path and app.launch_on_click:
                        try:
                            subprocess.Popen([app.exe_path])
                        except OSError as exc:
                            print(f"[!] Не удалось запустить {app.exe_path}: {exc}")
                        if hasattr(self, "process_watcher"):
                            QTimer.singleShot(800, self.process_watcher.scan)
                    break

    def _on_home_requested(self):
        self._hide_all_tracked_apps()
        if hasattr(self, "workspace_host") and hasattr(self, "page_home"):
            self.workspace_host.setCurrentWidget(self.page_home)
        if hasattr(self, "duckmain_dock"):
            self.duckmain_dock.set_active_app(None)
            self.duckmain_dock.set_workspace_mode("home")

    def _on_dashboard_toggle_requested(self):
        self._hide_all_tracked_apps()
        show_dashboard = (
            hasattr(self, "duckmain_dock")
            and self.duckmain_dock._workspace_mode != "dashboard"
        )
        if hasattr(self, "workspace_host"):
            if show_dashboard and hasattr(self, "page_dashboard"):
                self.workspace_host.setCurrentWidget(self.page_dashboard)
                bus.media_refresh_requested.emit()
            elif hasattr(self, "page_home"):
                self.workspace_host.setCurrentWidget(self.page_home)
        if hasattr(self, "duckmain_dock"):
            next_mode = "dashboard" if show_dashboard else "home"
            self.duckmain_dock.set_active_app(None)
            self.duckmain_dock.set_workspace_mode(next_mode)

    def _on_barrier_tick(self):
        """Периодическое обновление барьера мыши и трекера координат."""
        self.mouse_barrier.update()
        pos = self.mouse_barrier.get_cursor_pos()
        if pos is not None:
            self.focus_guardian.update_primary_cursor(pos[0], pos[1])

    def _on_screens_changed(self, screen=None):
        """Реакция на системное добавление/удаление дисплея."""
        print("[*] Обнаружено изменение конфигурации мониторов (Hotplug)...")
        QTimer.singleShot(300, self.reposition_to_subscreen)

    def nativeEvent(self, event_type, message):
        """Перехват Win32 событий, включая WM_DISPLAYCHANGE (0x007E)."""
        try:
            if event_type in (b"windows_generic_MSG", "windows_generic_MSG"):
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x007E:  # WM_DISPLAYCHANGE
                    print("[*] Перехвачено системное сообщение WM_DISPLAYCHANGE (0x007E)")
                    QTimer.singleShot(300, self.reposition_to_subscreen)
        except Exception as e:
            print(f"[!] Ошибка nativeEvent: {e}")

        return super().nativeEvent(event_type, message)

    def reposition_to_subscreen(self):
        """Определить координаты экрана и адаптировать размеры окна под целевой монитор."""
        screens = QGuiApplication.screens()
        target_screen: Optional[QScreen] = None
        primary_screen: Optional[QScreen] = None

        primary_screen = QGuiApplication.primaryScreen() or (screens[0] if screens else None)

        # 1. Поиск экрана по высоте 600 (800x600 или 1024x600)
        for s in screens:
            geom = s.geometry()
            if geom.height() == 600 and (geom.width() in (800, 1024)):
                target_screen = s
                break

        # 2. Если по разрешению не найден, используем индекс из конфига
        if not target_screen:
            target_idx = self.config.display.screen_index
            if len(screens) > target_idx:
                target_screen = screens[target_idx]
            elif len(screens) > 1:
                target_screen = screens[1]
            elif len(screens) == 1:
                target_screen = screens[0]

        if target_screen:
            geom = target_screen.geometry()
            target_x = geom.x()
            target_y = geom.y()
            target_w = geom.width()
            target_h = geom.height()
        else:
            fb = self.config.display.fallback_geometry
            target_x, target_y, target_w, target_h = fb

        # Обновляем геометрию барьера в физических пикселях основного монитора
        phys_rect = self.mouse_barrier.get_physical_primary_rect()
        if phys_rect is not None:
            self.mouse_barrier.set_primary_rect(phys_rect)
        elif primary_screen:
            p_geom = primary_screen.geometry()
            dpr = primary_screen.devicePixelRatio() or 1.0
            self.mouse_barrier.set_primary_rect((
                round(p_geom.x() * dpr),
                round(p_geom.y() * dpr),
                round(p_geom.width() * dpr),
                round(p_geom.height() * dpr),
            ))

        # Адаптируем размер окна и рабочей зоны
        # FocusGuardian работает с физическими координатами Win32 (GetCursorPos / GetWindowRect)
        if target_screen:
            t_dpr = target_screen.devicePixelRatio() or 1.0
            phys_sub_rect = (
                round(target_x * t_dpr),
                round(target_y * t_dpr),
                round(target_w * t_dpr),
                round(target_h * t_dpr),
            )
        else:
            phys_sub_rect = (target_x, target_y, target_w, target_h)
        self.focus_guardian.subscreen_rect = phys_sub_rect
        self.setFixedSize(target_w, target_h)
        self.move(target_x, target_y)

        # Рабочая зона занимает всю ширину за вычетом сайдбара
        sidebar_w = self._resolve_dock_width(self.config)
        workspace_w = max(100, target_w - sidebar_w)
        if hasattr(self, "left_dock_stack"):
            self.left_dock_stack.setFixedWidth(sidebar_w)
        if hasattr(self, "sidebar"):
            self.sidebar.setFixedWidth(sidebar_w)
        if hasattr(self, "duckmain_dock"):
            self.duckmain_dock.set_dock_width(sidebar_w)
        if hasattr(self, "control_popover"):
            self.control_popover.set_dock_width(sidebar_w)
        if hasattr(self, "workspace_host"):
            self.workspace_host.setFixedSize(workspace_w, target_h)
        self.workspace.setFixedSize(workspace_w, target_h)
        if hasattr(self, "page_deck") and hasattr(self.page_deck, "set_workspace_width"):
            self.page_deck.set_workspace_width(workspace_w)

        if hasattr(self, "dimmer"):
            self.dimmer.setGeometry(0, 0, target_w, target_h)
            self.dimmer.raise_()

        # Перепозиционируем активное внешнее приложение под новую геометрию
        if hasattr(self, "workspace"):
            is_on_workspace = (
                not hasattr(self, "workspace_host")
                or self.workspace_host.currentWidget() is self.workspace
            )
            if is_on_workspace:
                current_tab = self.workspace.currentIndex()
                for app in self.config.tracked_apps:
                    if app.tab_index == current_tab and app.auto_tile:
                        self._tile_and_show_app(app.process_name)

    def _apply_stealth_winapi(self):
        """Применить WS_EX_NOACTIVATE через WinAPI."""
        try:
            hwnd = int(self.winId())
            self.focus_guardian.enable_stealth_window_style(hwnd)
        except Exception as e:
            print(f"[!] Ошибка WinAPI стелс-стиля: {e}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "dimmer"):
            self.dimmer.setGeometry(0, 0, self.width(), self.height())
            self.dimmer.raise_()

    def _cleanup(self):
        """Освобождение системных ресурсов WinAPI при выходе."""
        if hasattr(self, "touch_filter"):
            qapp = QApplication.instance()
            if qapp:
                try:
                    qapp.removeEventFilter(self.touch_filter)
                except Exception:
                    pass
        for attr in ("page_youtube", "page_youtube_music", "page_twitch"):
            page = getattr(self, attr, None)
            if page is not None and hasattr(page, "cleanup"):
                page.cleanup()
        for page in getattr(self, "_custom_web_pages", {}).values():
            if hasattr(page, "cleanup"):
                page.cleanup()
        if hasattr(self, "media_service") and hasattr(self.media_service, "cleanup"):
            self.media_service.cleanup()
        if hasattr(self, "page_sensors") and hasattr(self.page_sensors, "cleanup"):
            self.page_sensors.cleanup()
        if hasattr(self, "page_deck") and hasattr(self.page_deck, "cleanup"):
            self.page_deck.cleanup()
        if hasattr(self, "page_audio") and hasattr(self.page_audio, "cleanup"):
            self.page_audio.cleanup()
        elif hasattr(self, "page_audio") and hasattr(self.page_audio, "poll_timer") and self.page_audio.poll_timer.isActive():
            self.page_audio.poll_timer.stop()
        if hasattr(self, "page_showcase") and hasattr(self.page_showcase, "cleanup"):
            self.page_showcase.cleanup()
        if hasattr(self, "page_home") and hasattr(self.page_home, "cleanup"):
            self.page_home.cleanup()
        if hasattr(self, "page_dashboard") and hasattr(self.page_dashboard, "cleanup"):
            self.page_dashboard.cleanup()
        if hasattr(self, "page_music") and hasattr(self.page_music, "cleanup"):
            self.page_music.cleanup()
        if hasattr(self, "sidebar") and hasattr(self.sidebar, "cleanup"):
            self.sidebar.cleanup()
        if hasattr(self, "duckmain_dock") and hasattr(self.duckmain_dock, "cleanup"):
            self.duckmain_dock.cleanup()
        if hasattr(self, "control_popover") and hasattr(self.control_popover, "cleanup"):
            self.control_popover.cleanup()
        if hasattr(self, "process_watcher"):
            self.process_watcher.stop()
        if hasattr(self, "peripherals_service"):
            self.peripherals_service.cleanup()
        if hasattr(self, "_barrier_timer") and self._barrier_timer.isActive():
            self._barrier_timer.stop()
        try:
            self.mouse_barrier.disable()
        except Exception:
            pass
        try:
            self.focus_guardian.stop_hook()
        except Exception:
            pass
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            try:
                bus.tab_changed.disconnect(self._on_tab_changed)
            except Exception:
                pass
            try:
                bus.dimmer_toggle_requested.disconnect(self._on_dimmer_toggle)
            except Exception:
                pass
            try:
                bus.dimmer_preview_requested.disconnect(self._on_dimmer_preview)
            except Exception:
                pass
            try:
                bus.input_lock_toggled.disconnect(self._on_input_lock_toggled)
            except Exception:
                pass
            try:
                bus.language_changed.disconnect(self._on_language_changed)
            except Exception:
                pass
            try:
                bus.app_config_updated.disconnect(self._on_app_config_updated)
            except Exception:
                pass
            try:
                bus.shell_mode_changed.disconnect(self._on_shell_mode_changed)
            except Exception:
                pass
            try:
                bus.theme_changed.disconnect(self._on_theme_changed)
            except Exception:
                pass
            try:
                bus.open_app_requested.disconnect(self._on_open_app_requested)
            except Exception:
                pass
            try:
                bus.home_requested.disconnect(self._on_home_requested)
            except Exception:
                pass
            try:
                bus.dashboard_toggle_requested.disconnect(self._on_dashboard_toggle_requested)
            except Exception:
                pass

    def close(self):
        self._cleanup()
        return super().close()

    def closeEvent(self, event):
        self._cleanup()
        super().closeEvent(event)
