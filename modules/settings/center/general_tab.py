"""
Вкладка 5 Единого центра настроек: Общие настройки (GeneralSettingsTab).
Редактирование DisplayConfig, DimmerConfig, StealthConfig, Language и TrackedAppConfig.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.autostart import set_windows_autostart
from core.event_bus import bus
from core.i18n import I18nManager, t
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.config_schema import (
    AppConfig,
    DimmerConfig,
    DisplayConfig,
    StealthConfig,
    TrackedAppConfig,
    load_config,
    save_config,
)


class GeneralSettingsTab(BaseSettingsTab):
    """
    Вкладка общих настроек DuckDock (Язык, Дисплей, Диммер, Stealth Focus, TrackedApps).
    """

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

        # 1. Общие (Язык, Автозагрузка и Диммер в 2 столбца)
        self.grp_language = QGroupBox(container)
        general_cols = QHBoxLayout(self.grp_language)
        general_cols.setSpacing(24)

        general_left = QFormLayout()
        general_left.setSpacing(8)
        self.lbl_language = QLabel(self.grp_language)
        self.cmb_language = QComboBox(self.grp_language)
        self.cmb_language.addItem("Русский", "ru")
        self.cmb_language.addItem("English", "en")
        self.cmb_language.currentIndexChanged.connect(self._mark_dirty)
        general_left.addRow(self.lbl_language, self.cmb_language)

        self.lbl_shell_mode = QLabel(self.grp_language)
        self.cmb_shell_mode = QComboBox(self.grp_language)
        self.cmb_shell_mode.addItem("Classic Sidebar", "classic")
        self.cmb_shell_mode.addItem("CarPlay Shell", "carplay")
        self.cmb_shell_mode.currentIndexChanged.connect(self._mark_dirty)
        general_left.addRow(self.lbl_shell_mode, self.cmb_shell_mode)

        self.lbl_ui_theme = QLabel(self.grp_language)
        self.cmb_ui_theme = QComboBox(self.grp_language)
        self.cmb_ui_theme.addItem("Dark Obsidian v2", "obsidian")
        self.cmb_ui_theme.addItem("CarPlay / iOS Style", "carplay")
        self.cmb_ui_theme.currentIndexChanged.connect(self._mark_dirty)
        general_left.addRow(self.lbl_ui_theme, self.cmb_ui_theme)

        general_right = QVBoxLayout()
        general_right.setSpacing(8)
        self.chk_autostart = QCheckBox(self.grp_language)
        self.chk_autostart.toggled.connect(self._mark_dirty)
        general_right.addWidget(self.chk_autostart)

        dimmer_form = QFormLayout()
        dimmer_form.setSpacing(6)
        self.lbl_default_opacity = QLabel(self.grp_language)
        self.spn_default_opacity = QDoubleSpinBox(self.grp_language)
        self.spn_default_opacity.setRange(0.0, 0.95)
        self.spn_default_opacity.setSingleStep(0.05)
        self.spn_default_opacity.setDecimals(2)
        self.spn_default_opacity.valueChanged.connect(self._mark_dirty)
        dimmer_form.addRow(self.lbl_default_opacity, self.spn_default_opacity)

        self.lbl_night_opacity = QLabel(self.grp_language)
        self.spn_night_opacity = QDoubleSpinBox(self.grp_language)
        self.spn_night_opacity.setRange(0.0, 0.95)
        self.spn_night_opacity.setSingleStep(0.05)
        self.spn_night_opacity.setDecimals(2)
        self.spn_night_opacity.valueChanged.connect(self._mark_dirty)
        dimmer_form.addRow(self.lbl_night_opacity, self.spn_night_opacity)

        self.lbl_dimmer_step = QLabel(self.grp_language)
        self.spn_dimmer_step = QDoubleSpinBox(self.grp_language)
        self.spn_dimmer_step.setRange(0.01, 0.50)
        self.spn_dimmer_step.setSingleStep(0.01)
        self.spn_dimmer_step.setDecimals(2)
        self.spn_dimmer_step.valueChanged.connect(self._mark_dirty)
        dimmer_form.addRow(self.lbl_dimmer_step, self.spn_dimmer_step)
        general_right.addLayout(dimmer_form)

        general_cols.addLayout(general_left, 1)
        general_cols.addLayout(general_right, 1)
        self._main_layout.addWidget(self.grp_language)

        # 2. Звук панели и интерфейса (2 столбца: устройство слева, громкость справа)
        self.grp_panel_sound = QGroupBox(container)
        panel_sound_cols = QHBoxLayout(self.grp_panel_sound)
        panel_sound_cols.setSpacing(24)

        panel_sound_left = QFormLayout()
        self.lbl_panel_sound_device = QLabel(self.grp_panel_sound)
        self.cmb_panel_sound_device = QComboBox(self.grp_panel_sound)
        self._populate_panel_sound_devices()
        self.cmb_panel_sound_device.currentIndexChanged.connect(self._mark_dirty)
        panel_sound_left.addRow(self.lbl_panel_sound_device, self.cmb_panel_sound_device)

        panel_sound_right = QFormLayout()
        self.lbl_panel_sound_volume = QLabel(self.grp_panel_sound)
        vol_row = QHBoxLayout()
        vol_row.setSpacing(10)
        self.sld_panel_sound_volume = QSlider(Qt.Horizontal, self.grp_panel_sound)
        self.sld_panel_sound_volume.setRange(0, 100)
        self.sld_panel_sound_volume.valueChanged.connect(self._on_panel_sound_volume_changed)
        self.lbl_panel_sound_volume_pct = QLabel("80%", self.grp_panel_sound)
        self.lbl_panel_sound_volume_pct.setMinimumWidth(38)
        vol_row.addWidget(self.sld_panel_sound_volume, 1)
        vol_row.addWidget(self.lbl_panel_sound_volume_pct)
        panel_sound_right.addRow(self.lbl_panel_sound_volume, vol_row)

        panel_sound_cols.addLayout(panel_sound_left, 1)
        panel_sound_cols.addLayout(panel_sound_right, 1)
        self._main_layout.addWidget(self.grp_panel_sound)

        # 3. Экран, геометрия, фокус (2 столбца: экран/геометрия слева, фокус справа)
        self.grp_display = QGroupBox(container)
        display_cols = QHBoxLayout(self.grp_display)
        display_cols.setSpacing(24)

        disp_form = QFormLayout()
        disp_form.setSpacing(8)

        self.lbl_screen_index = QLabel(self.grp_display)
        self.cmb_screen_index = QComboBox(self.grp_display)
        self._populate_screens_combo()
        self.cmb_screen_index.currentIndexChanged.connect(self._mark_dirty)
        disp_form.addRow(self.lbl_screen_index, self.cmb_screen_index)

        self.lbl_width = QLabel(self.grp_display)
        self.spn_width = QSpinBox(self.grp_display)
        self.spn_width.setRange(320, 7680)
        self.spn_width.valueChanged.connect(self._mark_dirty)
        disp_form.addRow(self.lbl_width, self.spn_width)

        self.lbl_height = QLabel(self.grp_display)
        self.spn_height = QSpinBox(self.grp_display)
        self.spn_height.setRange(240, 4320)
        self.spn_height.valueChanged.connect(self._mark_dirty)
        disp_form.addRow(self.lbl_height, self.spn_height)

        self.lbl_target_fps = QLabel(self.grp_display)
        self.spn_target_fps = QSpinBox(self.grp_display)
        self.spn_target_fps.setRange(15, 240)
        self.spn_target_fps.valueChanged.connect(self._mark_dirty)
        disp_form.addRow(self.lbl_target_fps, self.spn_target_fps)

        self.lbl_fallback = QLabel(self.grp_display)
        fb_row = QHBoxLayout()
        self.spn_fb_x = QSpinBox(self.grp_display)
        self.spn_fb_y = QSpinBox(self.grp_display)
        self.spn_fb_w = QSpinBox(self.grp_display)
        self.spn_fb_h = QSpinBox(self.grp_display)
        for spn, lo, hi in (
            (self.spn_fb_x, -7680, 7680),
            (self.spn_fb_y, -4320, 4320),
            (self.spn_fb_w, 320, 7680),
            (self.spn_fb_h, 240, 4320),
        ):
            spn.setRange(lo, hi)
            spn.valueChanged.connect(self._mark_dirty)
            fb_row.addWidget(spn)
        disp_form.addRow(self.lbl_fallback, fb_row)

        stealth_form = QFormLayout()
        stealth_form.setSpacing(8)

        self.chk_stealth_focus = QCheckBox(self.grp_display)
        self.chk_stealth_focus.toggled.connect(self._mark_dirty)
        stealth_form.addRow(self.chk_stealth_focus)

        self.chk_anti_warp = QCheckBox(self.grp_display)
        self.chk_anti_warp.toggled.connect(self._mark_dirty)
        stealth_form.addRow(self.chk_anti_warp)

        self.chk_lock_input = QCheckBox(self.grp_display)
        self.chk_lock_input.toggled.connect(self._mark_dirty)
        stealth_form.addRow(self.chk_lock_input)

        self.lbl_focus_delay = QLabel(self.grp_display)
        self.spn_focus_delay = QSpinBox(self.grp_display)
        self.spn_focus_delay.setRange(0, 2000)
        self.spn_focus_delay.valueChanged.connect(self._mark_dirty)
        stealth_form.addRow(self.lbl_focus_delay, self.spn_focus_delay)

        self.lbl_cursor_delay = QLabel(self.grp_display)
        self.spn_cursor_delay = QSpinBox(self.grp_display)
        self.spn_cursor_delay.setRange(0, 2000)
        self.spn_cursor_delay.valueChanged.connect(self._mark_dirty)
        stealth_form.addRow(self.lbl_cursor_delay, self.spn_cursor_delay)

        display_cols.addLayout(disp_form, 1)
        display_cols.addLayout(stealth_form, 1)
        self._main_layout.addWidget(self.grp_display)

        # 5. Отслеживаемые приложения (TrackedApps)
        self.grp_tracked = QGroupBox(container)
        tracked_vbox = QVBoxLayout(self.grp_tracked)

        self.tbl_tracked = QTableWidget(0, 6, self.grp_tracked)
        self.tbl_tracked.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_tracked.setMinimumHeight(140)
        self.tbl_tracked.itemChanged.connect(self._on_tracked_item_changed)
        tracked_vbox.addWidget(self.tbl_tracked)

        tracked_btns = QHBoxLayout()
        self.btn_add_app = QPushButton(self.grp_tracked)
        self.btn_add_app.setProperty("class", "center-action-btn")
        self.btn_add_app.clicked.connect(self._add_tracked_app_row)
        self.btn_remove_app = QPushButton(self.grp_tracked)
        self.btn_remove_app.setProperty("class", "center-action-btn")
        self.btn_remove_app.clicked.connect(self._remove_tracked_app_row)
        tracked_btns.addWidget(self.btn_add_app)
        tracked_btns.addWidget(self.btn_remove_app)
        tracked_btns.addStretch(1)
        tracked_vbox.addLayout(tracked_btns)

        self._main_layout.addWidget(self.grp_tracked)
        self._main_layout.addStretch(1)
        disable_wheel_on_inputs(self)

    def _populate_panel_sound_devices(self) -> None:
        self.cmb_panel_sound_device.clear()
        self.cmb_panel_sound_device.addItem(t("settings.center.general.panel_sound_default"), None)
        try:
            for dev in QMediaDevices.audioOutputs():
                dev_id = bytes(dev.id()).decode("utf-8", errors="ignore")
                if dev_id:
                    self.cmb_panel_sound_device.addItem(dev.description(), dev_id)
        except Exception:
            pass

    def _populate_screens_combo(self) -> None:
        self.cmb_screen_index.clear()
        screens = QGuiApplication.screens()
        if not screens:
            self.cmb_screen_index.addItem("0", 0)
            self.cmb_screen_index.addItem("1", 1)
            return
        for idx, scr in enumerate(screens):
            geo = scr.geometry()
            self.cmb_screen_index.addItem(f"[{idx}] {geo.width()}x{geo.height()}", idx)

    def _load_from_config(self, cfg: AppConfig) -> None:
        self._is_loading = True
        try:
            lang_idx = self.cmb_language.findData(cfg.language)
            if lang_idx >= 0:
                self.cmb_language.setCurrentIndex(lang_idx)
            shell_idx = self.cmb_shell_mode.findData(cfg.ui_shell_mode)
            if shell_idx >= 0:
                self.cmb_shell_mode.setCurrentIndex(shell_idx)
            theme_idx = self.cmb_ui_theme.findData(cfg.ui_theme)
            if theme_idx >= 0:
                self.cmb_ui_theme.setCurrentIndex(theme_idx)
            self.chk_autostart.setChecked(bool(cfg.autostart))

            sound_dev_id = cfg.audio.panel_sound_device_id
            if sound_dev_id:
                snd_idx = self.cmb_panel_sound_device.findData(sound_dev_id)
                if snd_idx < 0:
                    self.cmb_panel_sound_device.addItem(sound_dev_id, sound_dev_id)
                    snd_idx = self.cmb_panel_sound_device.findData(sound_dev_id)
                self.cmb_panel_sound_device.setCurrentIndex(max(0, snd_idx))
            else:
                self.cmb_panel_sound_device.setCurrentIndex(0)
            self.sld_panel_sound_volume.setValue(int(cfg.audio.panel_sound_volume))
            self.lbl_panel_sound_volume_pct.setText(f"{int(cfg.audio.panel_sound_volume)}%")

            scr_idx = self.cmb_screen_index.findData(cfg.display.screen_index)
            if scr_idx < 0:
                self.cmb_screen_index.addItem(f"[{cfg.display.screen_index}]", cfg.display.screen_index)
                scr_idx = self.cmb_screen_index.findData(cfg.display.screen_index)
            self.cmb_screen_index.setCurrentIndex(max(0, scr_idx))

            self.spn_width.setValue(cfg.display.width)
            self.spn_height.setValue(cfg.display.height)
            self.spn_target_fps.setValue(cfg.display.target_fps)
            fx, fy, fw, fh = cfg.display.fallback_geometry
            self.spn_fb_x.setValue(fx)
            self.spn_fb_y.setValue(fy)
            self.spn_fb_w.setValue(fw)
            self.spn_fb_h.setValue(fh)

            self.chk_stealth_focus.setChecked(cfg.stealth.enable_stealth_focus)
            self.chk_anti_warp.setChecked(cfg.stealth.anti_cursor_warp)
            self.chk_lock_input.setChecked(cfg.stealth.lock_input_mode)
            self.spn_focus_delay.setValue(cfg.stealth.focus_restore_delay_ms)
            self.spn_cursor_delay.setValue(cfg.stealth.cursor_restore_delay_ms)

            self.spn_default_opacity.setValue(cfg.dimmer.default_opacity)
            self.spn_night_opacity.setValue(cfg.dimmer.night_mode_opacity)
            self.spn_dimmer_step.setValue(cfg.dimmer.step)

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
    ) -> None:
        row = self.tbl_tracked.rowCount()
        self.tbl_tracked.insertRow(row)
        name_item = QTableWidgetItem(name)
        name_item.setData(Qt.UserRole, icon_path)
        self.tbl_tracked.setItem(row, 0, name_item)
        self.tbl_tracked.setItem(row, 1, QTableWidgetItem(proc))
        self.tbl_tracked.setItem(row, 2, QTableWidgetItem(str(tab_idx)))
        tile_item = QTableWidgetItem()
        tile_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        tile_item.setCheckState(Qt.Checked if auto_tile else Qt.Unchecked)
        self.tbl_tracked.setItem(row, 3, tile_item)
        self.tbl_tracked.setItem(row, 4, QTableWidgetItem(exe_path or ""))
        home_item = QTableWidgetItem()
        home_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        home_item.setCheckState(Qt.Checked if show_on_home else Qt.Unchecked)
        self.tbl_tracked.setItem(row, 5, home_item)

    def _add_tracked_app_row(self) -> None:
        self._is_loading = True
        try:
            next_tab = 5 + self.tbl_tracked.rowCount()
            self._insert_tracked_row("App", "app.exe", next_tab, True)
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

    def _on_tracked_item_changed(self, _item: QTableWidgetItem) -> None:
        self._mark_dirty()

    def _on_panel_sound_volume_changed(self, value: int) -> None:
        self.lbl_panel_sound_volume_pct.setText(f"{value}%")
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
        """Собрать AppConfig из текущих значений виджетов."""
        base = base_config if base_config is not None else self._config
        tracked: List[TrackedAppConfig] = []
        for row in range(self.tbl_tracked.rowCount()):
            name_item = self.tbl_tracked.item(row, 0)
            proc_item = self.tbl_tracked.item(row, 1)
            tab_item = self.tbl_tracked.item(row, 2)
            tile_item = self.tbl_tracked.item(row, 3)
            exe_item = self.tbl_tracked.item(row, 4)
            home_item = self.tbl_tracked.item(row, 5)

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
                )
            )

        screen_val = self.cmb_screen_index.currentData()
        screen_index = int(screen_val) if screen_val is not None else 1

        return AppConfig(
            language=self.cmb_language.currentData() or "ru",
            autostart=self.chk_autostart.isChecked(),
            ui_shell_mode=self.cmb_shell_mode.currentData() or "classic",
            ui_theme=self.cmb_ui_theme.currentData() or "obsidian",
            display=DisplayConfig(
                screen_index=screen_index,
                width=self.spn_width.value(),
                height=self.spn_height.value(),
                target_fps=self.spn_target_fps.value(),
                fallback_geometry=(
                    self.spn_fb_x.value(),
                    self.spn_fb_y.value(),
                    self.spn_fb_w.value(),
                    self.spn_fb_h.value(),
                ),
            ),
            layout=base.layout,
            stealth=StealthConfig(
                enable_stealth_focus=self.chk_stealth_focus.isChecked(),
                anti_cursor_warp=self.chk_anti_warp.isChecked(),
                focus_restore_delay_ms=self.spn_focus_delay.value(),
                cursor_restore_delay_ms=self.spn_cursor_delay.value(),
                lock_input_mode=self.chk_lock_input.isChecked(),
            ),
            dimmer=DimmerConfig(
                default_opacity=round(self.spn_default_opacity.value(), 2),
                night_mode_opacity=round(self.spn_night_opacity.value(), 2),
                step=round(self.spn_dimmer_step.value(), 2),
            ),
            tracked_apps=tracked,
            media=base.media,
            telemetry=base.telemetry,
            audio=base.audio.model_copy(
                update={
                    "panel_sound_device_id": self.cmb_panel_sound_device.currentData(),
                    "panel_sound_volume": self.sld_panel_sound_volume.value(),
                }
            ),
            peripherals=base.peripherals,
        )

    def apply_changes(self) -> bool:
        """Сохранить AppConfig на диск и опубликовать bus.app_config_updated."""
        prev_lang = self._config.language
        prev_autostart = self._config.autostart
        prev_shell_mode = self._config.ui_shell_mode
        prev_theme = self._config.ui_theme
        latest_cfg = load_config(self._config_path)
        new_cfg = self.build_config(base_config=latest_cfg)
        if not save_config(new_cfg, self._config_path):
            return False

        if new_cfg.autostart != prev_autostart:
            set_windows_autostart(new_cfg.autostart)

        self._config = new_cfg
        self._set_dirty(False)

        if new_cfg.language != prev_lang or I18nManager().current_language != new_cfg.language:
            I18nManager().set_language(new_cfg.language, emit_signal=True)

        bus.app_config_updated.emit(new_cfg.model_dump())
        bus.audio_config_updated.emit(new_cfg.audio.model_dump())
        if new_cfg.ui_shell_mode != prev_shell_mode:
            bus.shell_mode_changed.emit(new_cfg.ui_shell_mode)
        if new_cfg.ui_theme != prev_theme:
            bus.theme_changed.emit(new_cfg.ui_theme)
        return True

    def discard_changes(self) -> None:
        self._load_from_config(self._config)

    def retranslate_ui(self) -> None:
        self.grp_language.setTitle(t("settings.center.general.general_section"))
        self.lbl_language.setText(t("settings.language.description"))
        self.lbl_shell_mode.setText(t("settings.center.general.shell_mode"))
        self.cmb_shell_mode.setItemText(0, t("settings.center.general.shell_mode_classic"))
        self.cmb_shell_mode.setItemText(1, t("settings.center.general.shell_mode_carplay"))
        self.lbl_ui_theme.setText(t("settings.center.general.ui_theme"))
        self.cmb_ui_theme.setItemText(0, t("settings.center.general.ui_theme_obsidian"))
        self.cmb_ui_theme.setItemText(1, t("settings.center.general.ui_theme_carplay"))
        self.chk_autostart.setText(t("settings.center.general.autostart"))

        self.grp_panel_sound.setTitle(t("settings.center.general.panel_sound_title"))
        self.lbl_panel_sound_device.setText(t("settings.center.general.panel_sound_device"))
        if self.cmb_panel_sound_device.count() > 0:
            self.cmb_panel_sound_device.setItemText(0, t("settings.center.general.panel_sound_default"))
        self.lbl_panel_sound_volume.setText(t("settings.center.general.panel_sound_volume"))

        self.grp_display.setTitle(t("settings.center.general.display_focus_section"))
        self.lbl_screen_index.setText(t("settings.display.screen_index"))
        self.lbl_width.setText(t("settings.center.general.width"))
        self.lbl_height.setText(t("settings.center.general.height"))
        self.lbl_target_fps.setText(t("settings.display.target_fps"))
        self.lbl_fallback.setText(t("settings.display.fallback_geometry"))

        self.chk_stealth_focus.setText(t("settings.stealth.ws_noactivate"))
        self.chk_anti_warp.setText(t("settings.stealth.anti_cursor_warp"))
        self.chk_lock_input.setText(t("settings.center.general.lock_input_mode"))
        self.lbl_focus_delay.setText(t("settings.stealth.focus_delay"))
        self.lbl_cursor_delay.setText(t("settings.stealth.cursor_delay"))

        self.lbl_default_opacity.setText(t("settings.dimmer.default_opacity"))
        self.lbl_night_opacity.setText(t("settings.dimmer.night_mode_opacity"))
        self.lbl_dimmer_step.setText(t("settings.dimmer.step"))

        self.grp_tracked.setTitle(t("settings.center.general.tracked_apps_title"))
        self.tbl_tracked.setHorizontalHeaderLabels([
            t("settings.center.general.col_name"),
            t("settings.center.general.col_process"),
            t("settings.center.general.col_tab"),
            t("settings.center.general.col_auto_tile"),
            t("settings.center.general.col_exe_path"),
            t("settings.center.general.col_show_on_home"),
        ])
        self.btn_add_app.setText(t("settings.center.general.add_app"))
        self.btn_remove_app.setText(t("settings.center.general.remove_app"))


__all__ = ["GeneralSettingsTab"]
