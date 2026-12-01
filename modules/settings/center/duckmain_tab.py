"""
Вкладка 7 Единого центра настроек: DuckMain (оболочка, левый док, окна и приложения).
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import (
    AppConfig,
    DuckMainConfig,
    TrackedAppConfig,
    load_config,
    save_config,
)
from core.event_bus import bus
from core.i18n import t
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs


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
        shell_cols = QHBoxLayout(self.grp_shell)
        shell_cols.setSpacing(24)

        shell_left = QFormLayout()
        shell_left.setSpacing(8)

        self.lbl_shell_mode = QLabel(self.grp_shell)
        self.cmb_shell_mode = QComboBox(self.grp_shell)
        self.cmb_shell_mode.addItem("Classic Sidebar", "classic")
        self.cmb_shell_mode.addItem("DuckMain Shell", "duckmain")
        self.cmb_shell_mode.currentIndexChanged.connect(self._mark_dirty)
        shell_left.addRow(self.lbl_shell_mode, self.cmb_shell_mode)

        self.lbl_ui_theme = QLabel(self.grp_shell)
        self.cmb_ui_theme = QComboBox(self.grp_shell)
        self.cmb_ui_theme.addItem("Dark Obsidian v2", "obsidian")
        self.cmb_ui_theme.addItem("DuckMain Style", "duckmain")
        self.cmb_ui_theme.currentIndexChanged.connect(self._mark_dirty)
        shell_left.addRow(self.lbl_ui_theme, self.cmb_ui_theme)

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

        self.lbl_pinned_apps = QLabel(self.grp_shell)
        self.txt_pinned_apps = QLineEdit(self.grp_shell)
        self.txt_pinned_apps.textChanged.connect(self._mark_dirty)
        shell_right.addRow(self.lbl_pinned_apps, self.txt_pinned_apps)

        shell_cols.addLayout(shell_left, 1)
        shell_cols.addLayout(shell_right, 1)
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

        # 3. Отслеживаемые приложения (TrackedApps)
        self.grp_tracked = QGroupBox(container)
        tracked_vbox = QVBoxLayout(self.grp_tracked)

        self.tbl_tracked = QTableWidget(0, 8, self.grp_tracked)
        self.tbl_tracked.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_tracked.setMinimumHeight(180)
        self.tbl_tracked.itemChanged.connect(self._on_tracked_item_changed)
        tracked_vbox.addWidget(self.tbl_tracked)

        tracked_btns = QHBoxLayout()
        self.btn_add_app = QPushButton(self.grp_tracked)
        self.btn_add_app.setProperty("class", "center-action-btn")
        self.btn_add_app.clicked.connect(self._add_tracked_app_row)

        self.btn_remove_app = QPushButton(self.grp_tracked)
        self.btn_remove_app.setProperty("class", "center-action-btn")
        self.btn_remove_app.clicked.connect(self._remove_tracked_app_row)

        self.btn_browse_exe = QPushButton(self.grp_tracked)
        self.btn_browse_exe.setProperty("class", "center-action-btn")
        self.btn_browse_exe.clicked.connect(self._browse_exe_for_selected_row)

        self.btn_browse_icon = QPushButton(self.grp_tracked)
        self.btn_browse_icon.setProperty("class", "center-action-btn")
        self.btn_browse_icon.clicked.connect(self._browse_icon_for_selected_row)

        self.btn_move_up = QPushButton("↑", self.grp_tracked)
        self.btn_move_up.setProperty("class", "center-action-btn")
        self.btn_move_up.clicked.connect(lambda: self._move_selected_row(-1))

        self.btn_move_down = QPushButton("↓", self.grp_tracked)
        self.btn_move_down.setProperty("class", "center-action-btn")
        self.btn_move_down.clicked.connect(lambda: self._move_selected_row(1))

        for btn in (
            self.btn_add_app,
            self.btn_remove_app,
            self.btn_browse_exe,
            self.btn_browse_icon,
            self.btn_move_up,
            self.btn_move_down,
        ):
            tracked_btns.addWidget(btn)
        tracked_btns.addStretch(1)
        tracked_vbox.addLayout(tracked_btns)

        self._main_layout.addWidget(self.grp_tracked)
        self._main_layout.addStretch(1)
        disable_wheel_on_inputs(self)

    def _load_from_config(self, cfg: AppConfig) -> None:
        self._is_loading = True
        try:
            shell_idx = self.cmb_shell_mode.findData(cfg.ui_shell_mode)
            if shell_idx >= 0:
                self.cmb_shell_mode.setCurrentIndex(shell_idx)

            theme_idx = self.cmb_ui_theme.findData(cfg.ui_theme)
            if theme_idx >= 0:
                self.cmb_ui_theme.setCurrentIndex(theme_idx)

            dm = cfg.duckmain
            size_idx = self.cmb_dock_size.findData(dm.dock_size_preset)
            if size_idx >= 0:
                self.cmb_dock_size.setCurrentIndex(size_idx)

            view_idx = self.cmb_start_view.findData(dm.default_start_view)
            if view_idx >= 0:
                self.cmb_start_view.setCurrentIndex(view_idx)

            self.txt_pinned_apps.setText(", ".join(dm.pinned_dock_apps))
            self.chk_auto_hide_inactive.setChecked(bool(dm.auto_hide_inactive_windows))
            self.chk_strip_decorations.setChecked(bool(dm.strip_window_decorations))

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
            self._set_dirty(False)
        finally:
            self._is_loading = False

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
        name_item.setData(Qt.UserRole, icon_path)
        if icon_path:
            name_item.setToolTip(icon_path)
        self.tbl_tracked.setItem(row, 0, name_item)
        self.tbl_tracked.setItem(row, 1, QTableWidgetItem(proc))
        self.tbl_tracked.setItem(row, 2, QTableWidgetItem(str(tab_idx)))

        for col_idx, checked in (
            (3, auto_tile),
            (5, show_on_home),
            (6, pin_to_dock),
            (7, launch_on_click),
        ):
            item = QTableWidgetItem()
            item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.tbl_tracked.setItem(row, col_idx, item)

        self.tbl_tracked.setItem(row, 4, QTableWidgetItem(exe_path or ""))

    def _add_tracked_app_row(self) -> None:
        self._is_loading = True
        try:
            next_tab = 5 + self.tbl_tracked.rowCount()
            self._insert_tracked_row("App", "app.exe", next_tab, True)
            self.tbl_tracked.selectRow(self.tbl_tracked.rowCount() - 1)
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _remove_tracked_app_row(self) -> None:
        row = self.tbl_tracked.currentRow()
        if row < 0 and self.tbl_tracked.rowCount() > 0:
            row = self.tbl_tracked.rowCount() - 1
        if row >= 0:
            self.tbl_tracked.removeRow(row)
            self._mark_dirty()

    def _selected_or_last_row(self) -> int:
        row = self.tbl_tracked.currentRow()
        if row < 0 and self.tbl_tracked.rowCount() > 0:
            row = self.tbl_tracked.rowCount() - 1
        return row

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
            exe_item = self.tbl_tracked.item(row, 4)
            if exe_item is not None:
                exe_item.setText(file_path)
            proc_item = self.tbl_tracked.item(row, 1)
            if proc_item is not None and (not proc_item.text().strip() or proc_item.text().strip() == "app.exe"):
                proc_item.setText(Path(file_path).name)
            name_item = self.tbl_tracked.item(row, 0)
            if name_item is not None and (not name_item.text().strip() or name_item.text().strip() == "App"):
                name_item.setText(Path(file_path).stem)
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
        self._is_loading = True
        try:
            name_item = self.tbl_tracked.item(row, 0)
            if name_item is not None:
                name_item.setData(Qt.UserRole, file_path)
                name_item.setToolTip(file_path)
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
        finally:
            self._is_loading = False
        self._mark_dirty()

    def _on_tracked_item_changed(self, _item: QTableWidgetItem) -> None:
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
            name_item = self.tbl_tracked.item(row, 0)
            proc_item = self.tbl_tracked.item(row, 1)
            tab_item = self.tbl_tracked.item(row, 2)
            tile_item = self.tbl_tracked.item(row, 3)
            exe_item = self.tbl_tracked.item(row, 4)
            home_item = self.tbl_tracked.item(row, 5)
            pin_item = self.tbl_tracked.item(row, 6)
            launch_item = self.tbl_tracked.item(row, 7)

            name = name_item.text().strip() if name_item else ""
            proc = proc_item.text().strip() if proc_item else ""
            if not proc:
                continue
            try:
                tab_idx = int(tab_item.text().strip()) if tab_item else 0
            except ValueError:
                tab_idx = 0

            auto_tile = tile_item.checkState() == Qt.Checked if tile_item else True
            exe_raw = exe_item.text().strip() if exe_item else ""
            exe_path = exe_raw or None
            show_on_home = home_item.checkState() == Qt.Checked if home_item else True
            pin_to_dock = pin_item.checkState() == Qt.Checked if pin_item else False
            launch_on_click = launch_item.checkState() == Qt.Checked if launch_item else True
            icon_path = name_item.data(Qt.UserRole) if name_item else None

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

        pinned_raw = [p.strip() for p in self.txt_pinned_apps.text().split(",") if p.strip()]
        duckmain_cfg = DuckMainConfig(
            dock_size_preset=dock_size_preset,
            default_start_view=self.cmb_start_view.currentData() or "home",
            pinned_dock_apps=pinned_raw,
            auto_hide_inactive_windows=self.chk_auto_hide_inactive.isChecked(),
            strip_window_decorations=self.chk_strip_decorations.isChecked(),
        )

        return base.model_copy(
            update={
                "ui_shell_mode": self.cmb_shell_mode.currentData() or "classic",
                "ui_theme": self.cmb_ui_theme.currentData() or "obsidian",
                "layout": new_layout,
                "tracked_apps": tracked,
                "duckmain": duckmain_cfg,
            }
        )

    def apply_changes(self) -> bool:
        """Перечитать актуальный config.json, применить секцию DuckMain и опубликовать события."""
        prev_shell_mode = self._config.ui_shell_mode
        prev_theme = self._config.ui_theme

        latest_cfg = load_config(self._config_path)
        new_cfg = self.build_config(base_config=latest_cfg)
        if not save_config(new_cfg, self._config_path):
            return False

        self._config = new_cfg
        self._set_dirty(False)

        bus.app_config_updated.emit(new_cfg.model_dump())
        if new_cfg.ui_shell_mode != prev_shell_mode:
            bus.shell_mode_changed.emit(new_cfg.ui_shell_mode)
        if new_cfg.ui_theme != prev_theme:
            bus.theme_changed.emit(new_cfg.ui_theme)
        return True

    def discard_changes(self) -> None:
        self._load_from_config(self._config)

    def retranslate_ui(self) -> None:
        self.grp_shell.setTitle(t("settings.center.duckmain.shell_section"))
        self.lbl_shell_mode.setText(t("settings.center.general.shell_mode"))
        self.cmb_shell_mode.setItemText(0, t("settings.center.general.shell_mode_classic"))
        self.cmb_shell_mode.setItemText(1, t("settings.center.general.shell_mode_duckmain"))
        self.lbl_ui_theme.setText(t("settings.center.general.ui_theme"))
        self.cmb_ui_theme.setItemText(0, t("settings.center.general.ui_theme_obsidian"))
        self.cmb_ui_theme.setItemText(1, t("settings.center.general.ui_theme_duckmain"))

        self.lbl_dock_size.setText(t("settings.center.duckmain.dock_size"))
        self.cmb_dock_size.setItemText(0, t("settings.center.duckmain.dock_size_large"))
        self.cmb_dock_size.setItemText(1, t("settings.center.duckmain.dock_size_compact"))

        self.lbl_start_view.setText(t("settings.center.duckmain.start_view"))
        self.cmb_start_view.setItemText(0, t("settings.center.duckmain.start_view_home"))
        self.cmb_start_view.setItemText(1, t("settings.center.duckmain.start_view_dashboard"))

        self.lbl_pinned_apps.setText(t("settings.center.duckmain.pinned_apps"))
        self.txt_pinned_apps.setPlaceholderText(t("settings.center.duckmain.pinned_apps_placeholder"))

        self.grp_windows.setTitle(t("settings.center.duckmain.windows_section"))
        self.chk_auto_hide_inactive.setText(t("settings.center.duckmain.auto_hide_inactive"))
        self.chk_strip_decorations.setText(t("settings.center.duckmain.strip_decorations"))

        self.grp_tracked.setTitle(t("settings.center.general.tracked_apps_title"))
        self.tbl_tracked.setHorizontalHeaderLabels([
            t("settings.center.general.col_name"),
            t("settings.center.general.col_process"),
            t("settings.center.general.col_tab"),
            t("settings.center.general.col_auto_tile"),
            t("settings.center.general.col_exe_path"),
            t("settings.center.general.col_show_on_home"),
            t("settings.center.duckmain.col_pin_to_dock"),
            t("settings.center.duckmain.col_launch_on_click"),
        ])
        self.btn_add_app.setText(t("settings.center.general.add_app"))
        self.btn_remove_app.setText(t("settings.center.general.remove_app"))
        self.btn_browse_exe.setText(t("settings.center.duckmain.browse_exe"))
        self.btn_browse_icon.setText(t("settings.center.duckmain.browse_icon"))
        self.btn_move_up.setToolTip(t("settings.center.duckmain.move_up"))
        self.btn_move_down.setToolTip(t("settings.center.duckmain.move_down"))


__all__ = ["DuckMainSettingsTab"]
