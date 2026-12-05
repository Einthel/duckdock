"""
Вкладка 7 Единого центра настроек: DuckMain (оболочка, левый док, окна и приложения).
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QFileInfo, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFileIconProvider,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import (
    AppConfig,
    TrackedAppConfig,
    load_config,
    resolve_config_dir,
    resolve_wallpaper_path,
    save_config,
)
from core.event_bus import bus
from core.i18n import t
from core.module_registry import HOME_MODULES, to_relative_resource_path
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.window_manager import VisibleWindowInfo, WindowManager

logger = logging.getLogger(__name__)

_COL_NAME = 0
_COL_PROCESS = 1
_COL_AUTO_TILE = 2
_COL_PIN_TO_DOCK = 3


class _RunningWindowsPickerDialog(QDialog):
    """Диалог выбора запущенного пользовательского окна из WindowManager."""

    def __init__(
        self,
        windows: List[VisibleWindowInfo],
        icon_provider: QFileIconProvider,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("running_windows_picker_dialog")
        self.setMinimumSize(560, 380)
        self.setWindowTitle(t("settings.center.duckmain.pick_window_title"))
        self.selected_window: Optional[VisibleWindowInfo] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        hint = QLabel(t("settings.center.duckmain.pick_window_hint"), self)
        layout.addWidget(hint)

        self.list_windows = QListWidget(self)
        self.list_windows.setAlternatingRowColors(False)
        for win in windows:
            label = f"{win.title}  —  {win.process_name}"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, win)
            if win.exe_path:
                item.setToolTip(win.exe_path)
                icon = icon_provider.icon(QFileInfo(win.exe_path))
                if not icon.isNull():
                    item.setIcon(icon)
            self.list_windows.addItem(item)

        if self.list_windows.count() > 0:
            self.list_windows.setCurrentRow(0)
        self.list_windows.itemDoubleClicked.connect(self._on_accept)
        layout.addWidget(self.list_windows, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            parent=self,
        )
        ok_btn = buttons.button(QDialogButtonBox.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.Cancel)
        if ok_btn is not None:
            ok_btn.setProperty("class", "center-action-btn")
            ok_btn.setProperty("primary", "true")
            ok_btn.setText(t("common.actions.select"))
        if cancel_btn is not None:
            cancel_btn.setProperty("class", "center-action-btn")
            cancel_btn.setText(t("common.actions.cancel"))
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_accept(self) -> None:
        item = self.list_windows.currentItem()
        if item is None:
            return
        win = item.data(Qt.UserRole)
        if isinstance(win, VisibleWindowInfo):
            self.selected_window = win
            self.accept()


class DuckMainSettingsTab(BaseSettingsTab):
    """Вкладка настроек оболочки DuckMain, левого дока, тайлинга окон и TrackedApps."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        config_path: Optional[Path | str] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._config_path = config_path
        self._config = config if config is not None else load_config(config_path)
        self._dirty: bool = False
        self._is_loading: bool = False
        self._home_module_checks: Dict[str, QCheckBox] = {}
        self._pinned_app_checks: Dict[str, QCheckBox] = {}
        self._extra_pinned_apps: List[str] = []
        self._wallpaper_path: Optional[str] = None
        self._pending_wallpaper_source: Optional[Path] = None
        self._icon_provider = QFileIconProvider()

        self._init_ui()
        self._load_from_config(self._config)
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        root.addWidget(scroll)

        container = QWidget(scroll)
        scroll.setWidget(container)
        self._main_layout = QVBoxLayout(container)
        self._main_layout.setContentsMargins(20, 20, 20, 20)
        self._main_layout.setSpacing(14)

        # 1. Оболочка и Левый док
        self.grp_shell = QGroupBox(container)
        shell_vbox = QVBoxLayout(self.grp_shell)
        shell_vbox.setSpacing(12)

        shell_cols = QHBoxLayout()
        shell_cols.setSpacing(24)

        shell_left = QFormLayout()
        shell_left.setSpacing(8)

        self.lbl_home_icon_size = QLabel(self.grp_shell)
        self.cmb_home_icon_size = QComboBox(self.grp_shell)
        self.cmb_home_icon_size.addItem("Compact (96 px / 52 px)", "compact")
        self.cmb_home_icon_size.addItem("Medium (96 px / 68 px)", "medium")
        self.cmb_home_icon_size.addItem("Large (124 px / 84 px)", "large")
        self.cmb_home_icon_size.currentIndexChanged.connect(self._mark_dirty)
        shell_left.addRow(self.lbl_home_icon_size, self.cmb_home_icon_size)

        shell_right = QFormLayout()
        shell_right.setSpacing(8)

        self.lbl_dock_size = QLabel(self.grp_shell)
        self.cmb_dock_size = QComboBox(self.grp_shell)
        self.cmb_dock_size.addItem("Large (104 px)", "large")
        self.cmb_dock_size.addItem("Compact (80 px)", "compact")
        self.cmb_dock_size.currentIndexChanged.connect(self._mark_dirty)
        shell_right.addRow(self.lbl_dock_size, self.cmb_dock_size)

        self.lbl_start_view = QLabel(self.grp_shell)
        self.cmb_start_view = QComboBox(self.grp_shell)
        self.cmb_start_view.addItem("Home", "home")
        self.cmb_start_view.addItem("Dashboard", "dashboard")
        self.cmb_start_view.currentIndexChanged.connect(self._mark_dirty)
        shell_right.addRow(self.lbl_start_view, self.cmb_start_view)

        shell_cols.addLayout(shell_left, 1)
        shell_cols.addLayout(shell_right, 1)
        shell_vbox.addLayout(shell_cols)

        # Закреплённые элементы дока (чекбоксы HOME_MODULES + tracked_apps)
        self.lbl_pinned_apps = QLabel(self.grp_shell)
        shell_vbox.addWidget(self.lbl_pinned_apps)

        self.pinned_apps_host = QWidget(self.grp_shell)
        self._pinned_apps_grid = QGridLayout(self.pinned_apps_host)
        self._pinned_apps_grid.setContentsMargins(0, 0, 0, 0)
        self._pinned_apps_grid.setSpacing(8)
        shell_vbox.addWidget(self.pinned_apps_host)

        self._main_layout.addWidget(self.grp_shell)

        # 2. Окна и тайлинг
        self.grp_windows = QGroupBox(container)
        win_vbox = QVBoxLayout(self.grp_windows)
        win_vbox.setSpacing(8)

        self.chk_auto_hide_inactive = QCheckBox(self.grp_windows)
        self.chk_auto_hide_inactive.toggled.connect(self._mark_dirty)
        win_vbox.addWidget(self.chk_auto_hide_inactive)

        self.chk_strip_decorations = QCheckBox(self.grp_windows)
        self.chk_strip_decorations.toggled.connect(self._mark_dirty)
        win_vbox.addWidget(self.chk_strip_decorations)

        self._main_layout.addWidget(self.grp_windows)

        # 2.1. Модули на главном экране
        self.grp_home_modules = QGroupBox(container)
        modules_grid = QGridLayout(self.grp_home_modules)
        modules_grid.setSpacing(8)
        for idx, desc in enumerate(HOME_MODULES):
            chk = QCheckBox(self.grp_home_modules)
            chk.toggled.connect(self._mark_dirty)
            self._home_module_checks[desc.module_id] = chk
            modules_grid.addWidget(chk, idx // 3, idx % 3)
        self._main_layout.addWidget(self.grp_home_modules)

        # 2.2. Обои рабочего стола (с мини-превью)
        self.grp_wallpaper = QGroupBox(container)
        wallpaper_row = QHBoxLayout(self.grp_wallpaper)
        wallpaper_row.setSpacing(12)

        self.lbl_wallpaper_preview = QLabel(self.grp_wallpaper)
        self.lbl_wallpaper_preview.setObjectName("duckmain_wallpaper_preview")
        self.lbl_wallpaper_preview.setFixedSize(128, 75)
        self.lbl_wallpaper_preview.setAlignment(Qt.AlignCenter)

        self.lbl_wallpaper = QLabel(self.grp_wallpaper)
        self.txt_wallpaper = QLineEdit(self.grp_wallpaper)
        self.txt_wallpaper.setReadOnly(True)

        self.btn_browse_wallpaper = QPushButton(self.grp_wallpaper)
        self.btn_browse_wallpaper.setProperty("class", "center-action-btn")
        self.btn_browse_wallpaper.clicked.connect(self._browse_wallpaper)

        self.btn_reset_wallpaper = QPushButton(self.grp_wallpaper)
        self.btn_reset_wallpaper.setProperty("class", "center-action-btn")
        self.btn_reset_wallpaper.clicked.connect(self._reset_wallpaper)

        wallpaper_row.addWidget(self.lbl_wallpaper_preview)
        wallpaper_row.addWidget(self.lbl_wallpaper)
        wallpaper_row.addWidget(self.txt_wallpaper, 1)
        wallpaper_row.addWidget(self.btn_browse_wallpaper)
        wallpaper_row.addWidget(self.btn_reset_wallpaper)
        self._main_layout.addWidget(self.grp_wallpaper)

        # 3. Отслеживаемые приложения (TrackedApps): 4 колонки + карточка деталей
        self.grp_tracked = QGroupBox(container)
        tracked_vbox = QVBoxLayout(self.grp_tracked)
        tracked_vbox.setSpacing(10)

        self.tbl_tracked = QTableWidget(0, 4, self.grp_tracked)
        self.tbl_tracked.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_tracked.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_tracked.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_tracked.setMinimumHeight(160)
        self.tbl_tracked.itemChanged.connect(self._on_tracked_item_changed)
        self.tbl_tracked.currentCellChanged.connect(self._on_tracked_selection_changed)
        tracked_vbox.addWidget(self.tbl_tracked)

        tracked_btns = QHBoxLayout()
        self.btn_add_app = QPushButton(self.grp_tracked)
        self.btn_add_app.setProperty("class", "center-action-btn")
        self.btn_add_app.clicked.connect(self._add_tracked_app_row)

        self.btn_pick_window = QPushButton(self.grp_tracked)
        self.btn_pick_window.setProperty("class", "center-action-btn")
        self.btn_pick_window.clicked.connect(self._pick_from_running_windows)

        self.btn_remove_app = QPushButton(self.grp_tracked)
        self.btn_remove_app.setProperty("class", "center-action-btn")
        self.btn_remove_app.clicked.connect(self._remove_tracked_app_row)

        self.btn_move_up = QPushButton("↑", self.grp_tracked)
        self.btn_move_up.setProperty("class", "center-action-btn")
        self.btn_move_up.clicked.connect(lambda: self._move_selected_row(-1))

        self.btn_move_down = QPushButton("↓", self.grp_tracked)
        self.btn_move_down.setProperty("class", "center-action-btn")
        self.btn_move_down.clicked.connect(lambda: self._move_selected_row(1))

        for btn in (
            self.btn_add_app,
            self.btn_pick_window,
            self.btn_remove_app,
            self.btn_move_up,
            self.btn_move_down,
        ):
            tracked_btns.addWidget(btn)
        tracked_btns.addStretch(1)
        tracked_vbox.addLayout(tracked_btns)

        # Карточка деталей выбранного приложения
        self.details_card = QFrame(self.grp_tracked)
        self.details_card.setObjectName("duckmain_tracked_details_card")
        details_outer = QHBoxLayout(self.details_card)
        details_outer.setContentsMargins(14, 12, 14, 12)
        details_outer.setSpacing(16)

        self.lbl_app_icon_preview = QLabel(self.details_card)
        self.lbl_app_icon_preview.setObjectName("duckmain_app_icon_preview")
        self.lbl_app_icon_preview.setFixedSize(48, 48)
        self.lbl_app_icon_preview.setAlignment(Qt.AlignCenter)
        details_outer.addWidget(self.lbl_app_icon_preview, 0, Qt.AlignTop)

        details_form = QFormLayout()
        details_form.setSpacing(8)

        self.lbl_detail_exe = QLabel(self.details_card)
        exe_row = QHBoxLayout()
        exe_row.setSpacing(6)
        self.txt_detail_exe = QLineEdit(self.details_card)
        self.txt_detail_exe.textChanged.connect(self._on_detail_field_changed)
        self.btn_browse_exe = QPushButton(self.details_card)
        self.btn_browse_exe.setProperty("class", "center-action-btn")
        self.btn_browse_exe.clicked.connect(self._browse_exe_for_selected_row)
        exe_row.addWidget(self.txt_detail_exe, 1)
        exe_row.addWidget(self.btn_browse_exe)
        details_form.addRow(self.lbl_detail_exe, exe_row)

        self.lbl_detail_icon = QLabel(self.details_card)
        icon_row = QHBoxLayout()
        icon_row.setSpacing(6)
        self.txt_detail_icon = QLineEdit(self.details_card)
        self.txt_detail_icon.textChanged.connect(self._on_detail_field_changed)
        self.btn_browse_icon = QPushButton(self.details_card)
        self.btn_browse_icon.setProperty("class", "center-action-btn")
        self.btn_browse_icon.clicked.connect(self._browse_icon_for_selected_row)
        icon_row.addWidget(self.txt_detail_icon, 1)
        icon_row.addWidget(self.btn_browse_icon)
        details_form.addRow(self.lbl_detail_icon, icon_row)

        flags_row = QHBoxLayout()
        flags_row.setSpacing(14)
        self.lbl_detail_tab = QLabel(self.details_card)
        self.spn_detail_tab = QSpinBox(self.details_card)
        self.spn_detail_tab.setRange(0, 99)
        self.spn_detail_tab.valueChanged.connect(self._on_detail_field_changed)

        self.chk_detail_auto_tile = QCheckBox(self.details_card)
        self.chk_detail_auto_tile.toggled.connect(self._on_detail_auto_tile_toggled)

        self.chk_detail_show_on_home = QCheckBox(self.details_card)
        self.chk_detail_show_on_home.toggled.connect(self._on_detail_field_changed)

        self.chk_detail_launch_on_click = QCheckBox(self.details_card)
        self.chk_detail_launch_on_click.toggled.connect(self._on_detail_field_changed)

        flags_row.addWidget(self.lbl_detail_tab)
        flags_row.addWidget(self.spn_detail_tab)
        flags_row.addWidget(self.chk_detail_auto_tile)
        flags_row.addWidget(self.chk_detail_show_on_home)
        flags_row.addWidget(self.chk_detail_launch_on_click)
        flags_row.addStretch(1)
        details_form.addRow("", flags_row)

        details_outer.addLayout(details_form, 1)
        tracked_vbox.addWidget(self.details_card)

        self._main_layout.addWidget(self.grp_tracked)
        self._main_layout.addStretch(1)
        disable_wheel_on_inputs(self)

    def _load_from_config(self, cfg: AppConfig) -> None:
        self._is_loading = True
        try:
            dm = cfg.duckmain
            size_idx = self.cmb_dock_size.findData(dm.dock_size_preset)
            if size_idx >= 0:
                self.cmb_dock_size.setCurrentIndex(size_idx)

            icon_size_idx = self.cmb_home_icon_size.findData(dm.home_icon_size)
            if icon_size_idx >= 0:
                self.cmb_home_icon_size.setCurrentIndex(icon_size_idx)

            view_idx = self.cmb_start_view.findData(dm.default_start_view)
            if view_idx >= 0:
                self.cmb_start_view.setCurrentIndex(view_idx)

            self.chk_auto_hide_inactive.setChecked(bool(dm.auto_hide_inactive_windows))
            self.chk_strip_decorations.setChecked(bool(dm.strip_window_decorations))

            hidden_modules = set(dm.hidden_home_modules)
            for desc in HOME_MODULES:
                chk = self._home_module_checks.get(desc.module_id)
                if chk is not None:
                    chk.setChecked(desc.module_id not in hidden_modules)

            self._wallpaper_path = dm.wallpaper_path
            self._pending_wallpaper_source = None
            self.txt_wallpaper.setText(dm.wallpaper_path or "")
            self._update_wallpaper_preview()

            self.tbl_tracked.setRowCount(0)
            for app in cfg.tracked_apps:
                self._insert_tracked_row(
                    app.name,
                    app.process_name,
                    app.tab_index,
                    app.auto_tile,
                    app.exe_path,
                    app.show_on_home,
                    app.icon_path,
                    app.pin_to_dock,
                    app.launch_on_click,
                )

            self._rebuild_pinned_app_checkboxes(initial_pinned=dm.pinned_dock_apps)
            if self.tbl_tracked.rowCount() > 0:
                self.tbl_tracked.selectRow(0)
            self._sync_details_from_selected_row()
            self._set_dirty(False)
        finally:
            self._is_loading = False

    def _rebuild_pinned_app_checkboxes(
        self,
        initial_pinned: Optional[List[str]] = None,
    ) -> None:
        """Перестроить чекбоксы закрепления в доке на базе HOME_MODULES + tracked_apps."""
        if initial_pinned is not None:
            checked_ids = set(initial_pinned)
        else:
            checked_ids = {
                aid for aid, chk in self._pinned_app_checks.items() if chk.isChecked()
            }
            checked_ids.update(self._extra_pinned_apps)

        for chk in self._pinned_app_checks.values():
            self._pinned_apps_grid.removeWidget(chk)
            chk.deleteLater()
        self._pinned_app_checks.clear()

        entries: List[tuple[str, str]] = []
        known_ids: set[str] = set()
        for desc in HOME_MODULES:
            entries.append((desc.module_id, t(desc.sidebar_title_key)))
            known_ids.add(desc.module_id)

        for row in range(self.tbl_tracked.rowCount()):
            name_item = self.tbl_tracked.item(row, _COL_NAME)
            proc_item = self.tbl_tracked.item(row, _COL_PROCESS)
            proc = proc_item.text().strip() if proc_item else ""
            if not proc:
                continue
            app_id = f"app:{proc}"
            if app_id in known_ids:
                continue
            known_ids.add(app_id)
            title = (name_item.text().strip() if name_item else "") or proc
            entries.append((app_id, title))

        self._extra_pinned_apps = [
            aid for aid in (initial_pinned or []) if aid and aid not in known_ids
        ]

        for idx, (aid, label) in enumerate(entries):
            chk = QCheckBox(label, self.pinned_apps_host)
            proc_bare = aid.removeprefix("app:")
            is_checked = aid in checked_ids or (
                aid.startswith("app:") and proc_bare in checked_ids
            )
            chk.setChecked(is_checked)
            chk.toggled.connect(self._mark_dirty)
            self._pinned_app_checks[aid] = chk
            self._pinned_apps_grid.addWidget(chk, idx // 3, idx % 3)

    def _get_row_meta(self, row: int) -> Dict[str, Any]:
        name_item = self.tbl_tracked.item(row, _COL_NAME)
        if name_item is None:
            return {
                "tab_index": 0,
                "exe_path": None,
                "icon_path": None,
                "show_on_home": True,
                "launch_on_click": True,
            }
        raw = name_item.data(Qt.UserRole)
        if isinstance(raw, dict):
            return dict(raw)
        return {
            "tab_index": 0,
            "exe_path": None,
            "icon_path": raw if isinstance(raw, str) else None,
            "show_on_home": True,
            "launch_on_click": True,
        }

    def _set_row_meta(self, row: int, meta: Dict[str, Any]) -> None:
        name_item = self.tbl_tracked.item(row, _COL_NAME)
        if name_item is not None:
            name_item.setData(Qt.UserRole, dict(meta))
            tip = meta.get("exe_path") or meta.get("icon_path") or ""
            name_item.setToolTip(str(tip))

    def _insert_tracked_row(
        self,
        name: str,
        proc: str,
        tab_idx: int,
        auto_tile: bool,
        exe_path: Optional[str] = None,
        show_on_home: bool = True,
        icon_path: Optional[str] = None,
        pin_to_dock: bool = False,
        launch_on_click: bool = True,
    ) -> None:
        row = self.tbl_tracked.rowCount()
        self.tbl_tracked.insertRow(row)

        name_item = QTableWidgetItem(name)
        meta: Dict[str, Any] = {
            "tab_index": tab_idx,
            "exe_path": exe_path,
            "icon_path": icon_path,
            "show_on_home": show_on_home,
            "launch_on_click": launch_on_click,
        }
        name_item.setData(Qt.UserRole, meta)
        if exe_path or icon_path:
            name_item.setToolTip(str(exe_path or icon_path))
        self.tbl_tracked.setItem(row, _COL_NAME, name_item)
        self.tbl_tracked.setItem(row, _COL_PROCESS, QTableWidgetItem(proc))

        for col_idx, checked in (
            (_COL_AUTO_TILE, auto_tile),
            (_COL_PIN_TO_DOCK, pin_to_dock),
        ):
            item = QTableWidgetItem()
            item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.tbl_tracked.setItem(row, col_idx, item)

    def _selected_or_last_row(self) -> int:
        row = self.tbl_tracked.currentRow()
        if row < 0 and self.tbl_tracked.rowCount() > 0:
            row = self.tbl_tracked.rowCount() - 1
        return row

    def _on_tracked_selection_changed(
        self,
        _current_row: int,
        _current_col: int,
        _prev_row: int,
        _prev_col: int,
    ) -> None:
        self._sync_details_from_selected_row()

    def _sync_details_from_selected_row(self) -> None:
        row = self.tbl_tracked.currentRow()
        has_row = 0 <= row < self.tbl_tracked.rowCount()
        self.details_card.setEnabled(has_row)

        prev_loading = self._is_loading
        self._is_loading = True
        try:
            if not has_row:
                self.txt_detail_exe.clear()
                self.txt_detail_icon.clear()
                self.spn_detail_tab.setValue(0)
                self.chk_detail_auto_tile.setChecked(False)
                self.chk_detail_show_on_home.setChecked(False)
                self.chk_detail_launch_on_click.setChecked(False)
                self._update_app_icon_preview(None, None)
                return

            meta = self._get_row_meta(row)
            tile_item = self.tbl_tracked.item(row, _COL_AUTO_TILE)
            auto_tile = tile_item.checkState() == Qt.Checked if tile_item else True

            self.txt_detail_exe.setText(meta.get("exe_path") or "")
            self.txt_detail_icon.setText(meta.get("icon_path") or "")
            self.spn_detail_tab.setValue(int(meta.get("tab_index") or 0))
            self.chk_detail_auto_tile.setChecked(auto_tile)
            self.chk_detail_show_on_home.setChecked(bool(meta.get("show_on_home", True)))
            self.chk_detail_launch_on_click.setChecked(bool(meta.get("launch_on_click", True)))
            self._update_app_icon_preview(meta.get("icon_path"), meta.get("exe_path"))
        finally:
            self._is_loading = prev_loading

    def _on_detail_auto_tile_toggled(self, checked: bool) -> None:
        if self._is_loading:
            return
        row = self.tbl_tracked.currentRow()
        if row < 0:
            return
        self._is_loading = True
        try:
            tile_item = self.tbl_tracked.item(row, _COL_AUTO_TILE)
            if tile_item is not None:
                tile_item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_detail_field_changed(self, *_args) -> None:
        if self._is_loading:
            return
        row = self.tbl_tracked.currentRow()
        if row < 0:
            return
        meta = self._get_row_meta(row)
        exe_text = self.txt_detail_exe.text().strip()
        icon_text = self.txt_detail_icon.text().strip()
        meta["exe_path"] = exe_text or None
        meta["icon_path"] = icon_text or None
        meta["tab_index"] = int(self.spn_detail_tab.value())
        meta["show_on_home"] = self.chk_detail_show_on_home.isChecked()
        meta["launch_on_click"] = self.chk_detail_launch_on_click.isChecked()
        self._set_row_meta(row, meta)
        self._update_app_icon_preview(meta["icon_path"], meta["exe_path"])
        self._mark_dirty()

    def _update_app_icon_preview(
        self,
        icon_path: Optional[str],
        exe_path: Optional[str],
    ) -> None:
        pixmap: Optional[QPixmap] = None
        if icon_path:
            resolved = Path(icon_path)
            if not resolved.is_absolute():
                resolved = resolve_config_dir(self._config_path) / resolved
            if resolved.is_file():
                pm = QPixmap(str(resolved))
                if not pm.isNull():
                    pixmap = pm

        if pixmap is None and exe_path and Path(exe_path).exists():
            ico: QIcon = self._icon_provider.icon(QFileInfo(exe_path))
            if not ico.isNull():
                pixmap = ico.pixmap(40, 40)

        if pixmap is not None and not pixmap.isNull():
            self.lbl_app_icon_preview.setPixmap(
                pixmap.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            self.lbl_app_icon_preview.setText("")
        else:
            self.lbl_app_icon_preview.setPixmap(QPixmap())
            self.lbl_app_icon_preview.setText("◻")

    def _update_wallpaper_preview(self) -> None:
        target: Optional[Path] = self._pending_wallpaper_source
        if target is None and self._wallpaper_path:
            target = resolve_wallpaper_path(self._wallpaper_path, self._config_path)

        if target is not None and target.is_file():
            pm = QPixmap(str(target))
            if not pm.isNull():
                scaled = pm.scaled(
                    self.lbl_wallpaper_preview.size(),
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                )
                self.lbl_wallpaper_preview.setPixmap(scaled)
                self.lbl_wallpaper_preview.setText("")
                return

        self.lbl_wallpaper_preview.setPixmap(QPixmap())
        self.lbl_wallpaper_preview.setText(t("settings.center.duckmain.no_wallpaper_preview"))

    def _add_tracked_app_row(self) -> None:
        self._is_loading = True
        try:
            next_tab = 5 + self.tbl_tracked.rowCount()
            self._insert_tracked_row("App", "app.exe", next_tab, True)
            new_row = self.tbl_tracked.rowCount() - 1
            self.tbl_tracked.selectRow(new_row)
            self._rebuild_pinned_app_checkboxes()
            self._sync_details_from_selected_row()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _pick_from_running_windows(self) -> None:
        windows = WindowManager().list_visible_windows()
        if not windows:
            QMessageBox.information(
                self,
                t("settings.center.duckmain.pick_window_title"),
                t("settings.center.duckmain.no_running_windows"),
            )
            return

        dlg = _RunningWindowsPickerDialog(windows, self._icon_provider, parent=self)
        if dlg.exec() != QDialog.Accepted or dlg.selected_window is None:
            return

        win = dlg.selected_window
        app_name = Path(win.exe_path).stem if win.exe_path else win.process_name.removesuffix(".exe")
        self._is_loading = True
        try:
            next_tab = 5 + self.tbl_tracked.rowCount()
            self._insert_tracked_row(
                name=app_name or win.title,
                proc=win.process_name,
                tab_idx=next_tab,
                auto_tile=True,
                exe_path=win.exe_path,
                show_on_home=True,
                icon_path=None,
                pin_to_dock=False,
                launch_on_click=True,
            )
            new_row = self.tbl_tracked.rowCount() - 1
            self.tbl_tracked.selectRow(new_row)
            self._rebuild_pinned_app_checkboxes()
            self._sync_details_from_selected_row()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _remove_tracked_app_row(self) -> None:
        row = self._selected_or_last_row()
        if row >= 0:
            self._is_loading = True
            try:
                self.tbl_tracked.removeRow(row)
                if self.tbl_tracked.rowCount() > 0:
                    self.tbl_tracked.selectRow(min(row, self.tbl_tracked.rowCount() - 1))
                self._rebuild_pinned_app_checkboxes()
                self._sync_details_from_selected_row()
            finally:
                self._is_loading = False
            self._mark_dirty()

    def _browse_exe_for_selected_row(self) -> None:
        row = self._selected_or_last_row()
        if row < 0:
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("settings.center.duckmain.select_exe_title"),
            "",
            "Executables (*.exe);;All Files (*.*)",
        )
        if not file_path:
            return
        self._is_loading = True
        try:
            meta = self._get_row_meta(row)
            meta["exe_path"] = file_path
            self._set_row_meta(row, meta)
            self.txt_detail_exe.setText(file_path)

            proc_item = self.tbl_tracked.item(row, _COL_PROCESS)
            if proc_item is not None and (
                not proc_item.text().strip() or proc_item.text().strip() == "app.exe"
            ):
                proc_item.setText(Path(file_path).name)
            name_item = self.tbl_tracked.item(row, _COL_NAME)
            if name_item is not None and (
                not name_item.text().strip() or name_item.text().strip() == "App"
            ):
                name_item.setText(Path(file_path).stem)
            self._rebuild_pinned_app_checkboxes()
            self._update_app_icon_preview(meta.get("icon_path"), file_path)
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _browse_icon_for_selected_row(self) -> None:
        row = self._selected_or_last_row()
        if row < 0:
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("settings.center.duckmain.select_icon_title"),
            "",
            "Icons (*.png *.ico *.svg);;All Files (*.*)",
        )
        if not file_path:
            return
        normalized_path = to_relative_resource_path(file_path) or file_path
        self._is_loading = True
        try:
            meta = self._get_row_meta(row)
            meta["icon_path"] = normalized_path
            self._set_row_meta(row, meta)
            self.txt_detail_icon.setText(normalized_path)
            self._update_app_icon_preview(normalized_path, meta.get("exe_path"))
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _move_selected_row(self, delta: int) -> None:
        row = self.tbl_tracked.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.tbl_tracked.rowCount():
            return
        self._is_loading = True
        try:
            cols = self.tbl_tracked.columnCount()
            row_items = [self.tbl_tracked.takeItem(row, c) for c in range(cols)]
            target_items = [self.tbl_tracked.takeItem(target, c) for c in range(cols)]
            for c in range(cols):
                if target_items[c] is not None:
                    self.tbl_tracked.setItem(row, c, target_items[c])
                if row_items[c] is not None:
                    self.tbl_tracked.setItem(target, c, row_items[c])
            self.tbl_tracked.selectRow(target)
            self._sync_details_from_selected_row()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _browse_wallpaper(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("settings.center.duckmain.select_wallpaper_title"),
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*.*)",
        )
        if not file_path:
            return
        self._pending_wallpaper_source = Path(file_path)
        self._is_loading = True
        try:
            self.txt_wallpaper.setText(file_path)
            self._update_wallpaper_preview()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _reset_wallpaper(self) -> None:
        self._pending_wallpaper_source = None
        self._wallpaper_path = None
        self._is_loading = True
        try:
            self.txt_wallpaper.clear()
            self._update_wallpaper_preview()
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_tracked_item_changed(self, item: QTableWidgetItem) -> None:
        if self._is_loading:
            return
        col = item.column()
        row = item.row()
        if col in (_COL_NAME, _COL_PROCESS):
            self._is_loading = True
            try:
                self._rebuild_pinned_app_checkboxes()
            finally:
                self._is_loading = False
        elif col == _COL_AUTO_TILE and row == self.tbl_tracked.currentRow():
            self._is_loading = True
            try:
                self.chk_detail_auto_tile.setChecked(item.checkState() == Qt.Checked)
            finally:
                self._is_loading = False
        self._mark_dirty()

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self.dirty_changed.emit(dirty)

    def _mark_dirty(self, *_args) -> None:
        if not self._is_loading:
            self._set_dirty(True)

    def is_dirty(self) -> bool:
        return self._dirty

    def build_config(self, base_config: Optional[AppConfig] = None) -> AppConfig:
        """Собрать AppConfig с сохранением остальных секций (Anti Lost-Update)."""
        base = base_config if base_config is not None else self._config
        tracked: List[TrackedAppConfig] = []

        for row in range(self.tbl_tracked.rowCount()):
            name_item = self.tbl_tracked.item(row, _COL_NAME)
            proc_item = self.tbl_tracked.item(row, _COL_PROCESS)
            tile_item = self.tbl_tracked.item(row, _COL_AUTO_TILE)
            pin_item = self.tbl_tracked.item(row, _COL_PIN_TO_DOCK)

            name = name_item.text().strip() if name_item else ""
            proc = proc_item.text().strip() if proc_item else ""
            if not proc:
                continue

            meta = self._get_row_meta(row)
            tab_idx = int(meta.get("tab_index") or 0)
            auto_tile = tile_item.checkState() == Qt.Checked if tile_item else True
            pin_to_dock = pin_item.checkState() == Qt.Checked if pin_item else False
            exe_raw = str(meta.get("exe_path") or "").strip()
            exe_path = exe_raw or None
            icon_raw = str(meta.get("icon_path") or "").strip()
            icon_path = icon_raw or None
            show_on_home = bool(meta.get("show_on_home", True))
            launch_on_click = bool(meta.get("launch_on_click", True))

            tracked.append(
                TrackedAppConfig(
                    name=name or proc,
                    process_name=proc,
                    tab_index=tab_idx,
                    auto_tile=auto_tile,
                    exe_path=exe_path,
                    icon_path=icon_path,
                    show_on_home=show_on_home,
                    pin_to_dock=pin_to_dock,
                    launch_on_click=launch_on_click,
                )
            )

        dock_size_preset = self.cmb_dock_size.currentData() or "large"
        sidebar_w = 80 if dock_size_preset == "compact" else 104
        workspace_w = max(100, base.display.width - sidebar_w)
        new_layout = base.layout.model_copy(
            update={"sidebar_width": sidebar_w, "workspace_width": workspace_w}
        )

        pinned_selected = [
            aid for aid, chk in self._pinned_app_checks.items() if chk.isChecked()
        ]
        for extra in self._extra_pinned_apps:
            if extra not in pinned_selected:
                pinned_selected.append(extra)

        hidden_home_modules = [
            desc.module_id
            for desc in HOME_MODULES
            if desc.module_id in self._home_module_checks
            and not self._home_module_checks[desc.module_id].isChecked()
        ]
        duckmain_cfg = base.duckmain.model_copy(
            update={
                "dock_size_preset": dock_size_preset,
                "default_start_view": self.cmb_start_view.currentData() or "home",
                "pinned_dock_apps": pinned_selected,
                "auto_hide_inactive_windows": self.chk_auto_hide_inactive.isChecked(),
                "strip_window_decorations": self.chk_strip_decorations.isChecked(),
                "hidden_home_modules": hidden_home_modules,
                "wallpaper_path": self._wallpaper_path,
                "home_icon_size": self.cmb_home_icon_size.currentData() or "large",
            }
        )

        return base.model_copy(
            update={
                "ui_shell_mode": base.ui_shell_mode,
                "ui_theme": base.ui_theme,
                "layout": new_layout,
                "tracked_apps": tracked,
                "duckmain": duckmain_cfg,
            }
        )

    def apply_changes(self) -> bool:
        """Перечитать актуальный config.json, применить секцию DuckMain и опубликовать события."""
        if self._pending_wallpaper_source is not None:
            src_path = self._pending_wallpaper_source
            try:
                digest = hashlib.sha256(src_path.read_bytes()).hexdigest()[:8]
                wallpapers_dir = resolve_config_dir(self._config_path) / "wallpapers"
                wallpapers_dir.mkdir(parents=True, exist_ok=True)
                dest_name = f"{src_path.stem}_{digest}{src_path.suffix.lower()}"
                dest_path = wallpapers_dir / dest_name
                if src_path.resolve() != dest_path.resolve():
                    shutil.copy2(src_path, dest_path)
                self._wallpaper_path = f"wallpapers/{dest_name}"
            except OSError as exc:
                logger.exception("Failed to copy wallpaper %s: %s", src_path, exc)
                return False

        latest_cfg = load_config(self._config_path)
        new_cfg = self.build_config(base_config=latest_cfg)
        if not save_config(new_cfg, self._config_path):
            return False

        self._config = new_cfg
        self._pending_wallpaper_source = None
        self._is_loading = True
        try:
            self.txt_wallpaper.setText(self._wallpaper_path or "")
            self._update_wallpaper_preview()
        finally:
            self._is_loading = False
        self._set_dirty(False)

        bus.app_config_updated.emit(new_cfg.model_dump())
        return True

    def discard_changes(self) -> None:
        self._config = load_config(self._config_path)
        self._load_from_config(self._config)

    def retranslate_ui(self) -> None:
        self.grp_shell.setTitle(t("settings.center.duckmain.shell_section"))

        self.lbl_home_icon_size.setText(t("settings.center.duckmain.home_icon_size"))
        self.cmb_home_icon_size.setItemText(0, t("settings.center.duckmain.home_icon_size_compact"))
        self.cmb_home_icon_size.setItemText(1, t("settings.center.duckmain.home_icon_size_medium"))
        self.cmb_home_icon_size.setItemText(2, t("settings.center.duckmain.home_icon_size_large"))

        self.lbl_dock_size.setText(t("settings.center.duckmain.dock_size"))
        self.cmb_dock_size.setItemText(0, t("settings.center.duckmain.dock_size_large"))
        self.cmb_dock_size.setItemText(1, t("settings.center.duckmain.dock_size_compact"))

        self.lbl_start_view.setText(t("settings.center.duckmain.start_view"))
        self.cmb_start_view.setItemText(0, t("settings.center.duckmain.start_view_home"))
        self.cmb_start_view.setItemText(1, t("settings.center.duckmain.start_view_dashboard"))

        self.lbl_pinned_apps.setText(t("settings.center.duckmain.pinned_apps"))
        for desc in HOME_MODULES:
            chk = self._pinned_app_checks.get(desc.module_id)
            if chk is not None:
                chk.setText(t(desc.sidebar_title_key))

        self.grp_windows.setTitle(t("settings.center.duckmain.windows_section"))
        self.chk_auto_hide_inactive.setText(t("settings.center.duckmain.auto_hide_inactive"))
        self.chk_strip_decorations.setText(t("settings.center.duckmain.strip_decorations"))

        self.grp_home_modules.setTitle(t("settings.center.duckmain.home_modules_section"))
        for desc in HOME_MODULES:
            chk = self._home_module_checks.get(desc.module_id)
            if chk is not None:
                chk.setText(t(desc.sidebar_title_key))

        self.grp_wallpaper.setTitle(t("settings.center.duckmain.wallpaper_section"))
        self.lbl_wallpaper.setText(t("settings.center.duckmain.wallpaper_label"))
        self.txt_wallpaper.setPlaceholderText(t("settings.center.duckmain.wallpaper_placeholder"))
        self.btn_browse_wallpaper.setText(t("settings.center.duckmain.browse_wallpaper"))
        self.btn_reset_wallpaper.setText(t("settings.center.duckmain.reset_wallpaper"))
        self._update_wallpaper_preview()

        self.grp_tracked.setTitle(t("settings.center.general.tracked_apps_title"))
        self.tbl_tracked.setHorizontalHeaderLabels([
            t("settings.center.general.col_name"),
            t("settings.center.general.col_process"),
            t("settings.center.general.col_auto_tile"),
            t("settings.center.duckmain.col_pin_to_dock"),
        ])
        self.btn_add_app.setText(t("settings.center.general.add_app"))
        self.btn_pick_window.setText(t("settings.center.duckmain.pick_window"))
        self.btn_remove_app.setText(t("settings.center.general.remove_app"))
        self.btn_move_up.setToolTip(t("settings.center.duckmain.move_up"))
        self.btn_move_down.setToolTip(t("settings.center.duckmain.move_down"))

        self.lbl_detail_exe.setText(t("settings.center.general.col_exe_path"))
        self.btn_browse_exe.setText(t("settings.center.duckmain.browse_exe"))
        self.lbl_detail_icon.setText(t("settings.center.duckmain.detail_icon"))
        self.btn_browse_icon.setText(t("settings.center.duckmain.browse_icon"))
        self.lbl_detail_tab.setText(t("settings.center.general.col_tab"))
        self.chk_detail_auto_tile.setText(t("settings.center.general.col_auto_tile"))
        self.chk_detail_show_on_home.setText(t("settings.center.general.col_show_on_home"))
        self.chk_detail_launch_on_click.setText(t("settings.center.duckmain.col_launch_on_click"))


__all__ = ["DuckMainSettingsTab"]
