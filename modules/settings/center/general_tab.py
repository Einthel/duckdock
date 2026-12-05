"""
Вкладка 5 Единого центра настроек: Общие настройки (GeneralSettingsTab).
Редактирование DisplayConfig, DimmerConfig, StealthConfig, Language и TrackedAppConfig.
"""
from __future__ import annotations

import importlib.metadata
import os
import sys
import tomllib
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.autostart import is_windows_autostart_enabled, set_windows_autostart
from core.dpi import get_dpi_awareness_status
from core.event_bus import bus
from core.i18n import I18nManager, t
from core.settings_base import BaseSettingsTab, disable_wheel_on_inputs
from core.theme import (
    BORDER_FOCUS_NEON,
    FONT_FAMILY_UI,
    SURFACE_1_PANEL,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
)
from core.config_schema import (
    AppConfig,
    DimmerConfig,
    DisplayConfig,
    StealthConfig,
    load_config,
    resolve_config_path,
    save_config,
)
from modules.settings.widgets.display_topology import _DisplayTopologyPreview


class _ScreenTestOverlay(QWidget):
    """Кратковременный frameless-оверлей для визуальной идентификации выбранного QScreen."""

    def __init__(self, screen_index: int, screen_geo, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("screen_test_overlay")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)

        w, h = 420, 180
        cx = screen_geo.x() + max(0, (screen_geo.width() - w) // 2)
        cy = screen_geo.y() + max(0, (screen_geo.height() - h) // 2)
        self.setGeometry(cx, cy, w, h)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        card = QFrame(self)
        card.setObjectName("screen_test_card")
        card.setStyleSheet(
            f"QFrame#screen_test_card {{"
            f"  background-color: {SURFACE_1_PANEL};"
            f"  border: 2px solid {BORDER_FOCUS_NEON};"
            f"  border-radius: 16px;"
            f"  font-family: {FONT_FAMILY_UI};"
            f"}}"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(8)

        lbl_idx = QLabel(f"[{screen_index}]", card)
        lbl_idx.setAlignment(Qt.AlignCenter)
        lbl_idx.setStyleSheet(
            f"color: {BORDER_FOCUS_NEON}; font-size: 42px; font-weight: 800; background: transparent;"
        )
        lbl_res = QLabel(f"{screen_geo.width()} × {screen_geo.height()}", card)
        lbl_res.setAlignment(Qt.AlignCenter)
        lbl_res.setStyleSheet(
            f"color: {TEXT_PRIMARY_HIGH}; font-size: 18px; font-weight: 600; background: transparent;"
        )
        lbl_hint = QLabel(t("settings.center.general.screen_test_badge"), card)
        lbl_hint.setAlignment(Qt.AlignCenter)
        lbl_hint.setStyleSheet(
            f"color: {TEXT_SECONDARY_MED}; font-size: 12px; background: transparent;"
        )

        card_layout.addWidget(lbl_idx)
        card_layout.addWidget(lbl_res)
        card_layout.addWidget(lbl_hint)
        layout.addWidget(card)


class GeneralSettingsTab(BaseSettingsTab):
    """
    Вкладка общих настроек DuckDock (Язык, Дисплей, Диммер, Stealth Focus).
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
        self._screen_test_overlay: Optional[_ScreenTestOverlay] = None
        self._screen_test_timer = QTimer(self)
        self._screen_test_timer.setSingleShot(True)
        self._screen_test_timer.setInterval(1800)
        self._screen_test_timer.timeout.connect(self._close_screen_test_overlay)

        self._dimmer_preview_active: bool = False
        self._dimmer_preview_timer = QTimer(self)
        self._dimmer_preview_timer.setSingleShot(True)
        self._dimmer_preview_timer.setInterval(2000)
        self._dimmer_preview_timer.timeout.connect(self._on_dimmer_preview_timeout)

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

        # 1. Верхний ряд 1:1: Система и внешний вид (слева) + Диммер экрана (справа)
        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        self.grp_system = QGroupBox(container)
        self.grp_system.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.grp_language = self.grp_system
        system_form = QFormLayout(self.grp_system)
        system_form.setSpacing(8)

        self.lbl_language = QLabel(self.grp_system)
        self.cmb_language = QComboBox(self.grp_system)
        self.cmb_language.addItem("Русский", "ru")
        self.cmb_language.addItem("English", "en")
        self.cmb_language.currentIndexChanged.connect(self._mark_dirty)
        system_form.addRow(self.lbl_language, self.cmb_language)

        self.chk_autostart = QCheckBox(self.grp_system)
        self.chk_autostart.toggled.connect(self._mark_dirty)
        system_form.addRow(self.chk_autostart)

        self.lbl_shell_mode = QLabel(self.grp_system)
        self.cmb_shell_mode = QComboBox(self.grp_system)
        self.cmb_shell_mode.addItem("Classic Sidebar", "classic")
        self.cmb_shell_mode.addItem("DuckMain Shell", "duckmain")
        self.cmb_shell_mode.currentIndexChanged.connect(self._mark_dirty)
        system_form.addRow(self.lbl_shell_mode, self.cmb_shell_mode)

        self.lbl_ui_theme = QLabel(self.grp_system)
        self.cmb_ui_theme = QComboBox(self.grp_system)
        self.cmb_ui_theme.addItem("Dark Obsidian v2", "obsidian")
        self.cmb_ui_theme.addItem("DuckMain Style", "duckmain")
        self.cmb_ui_theme.currentIndexChanged.connect(self._mark_dirty)
        system_form.addRow(self.lbl_ui_theme, self.cmb_ui_theme)

        self.grp_dimmer = QGroupBox(container)
        self.grp_dimmer.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        dimmer_layout = QVBoxLayout(self.grp_dimmer)
        dimmer_layout.setSpacing(10)
        dimmer_form = QFormLayout()
        dimmer_form.setSpacing(8)

        self.lbl_default_opacity = QLabel(self.grp_dimmer)
        default_row = QHBoxLayout()
        default_row.setSpacing(10)
        self.sld_default_opacity = QSlider(Qt.Horizontal, self.grp_dimmer)
        self.sld_default_opacity.setRange(0, 95)
        self.sld_default_opacity.setSingleStep(1)
        self.sld_default_opacity.setPageStep(5)
        self.lbl_default_opacity_val = QLabel("0%", self.grp_dimmer)
        self.lbl_default_opacity_val.setProperty("class", "center-value-badge")
        self.lbl_default_opacity_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.sld_default_opacity.valueChanged.connect(self._on_default_opacity_changed)
        default_row.addWidget(self.sld_default_opacity, 1)
        default_row.addWidget(self.lbl_default_opacity_val)
        dimmer_form.addRow(self.lbl_default_opacity, default_row)

        self.lbl_night_opacity = QLabel(self.grp_dimmer)
        night_row = QHBoxLayout()
        night_row.setSpacing(10)
        self.sld_night_opacity = QSlider(Qt.Horizontal, self.grp_dimmer)
        self.sld_night_opacity.setRange(0, 95)
        self.sld_night_opacity.setSingleStep(1)
        self.sld_night_opacity.setPageStep(5)
        self.lbl_night_opacity_val = QLabel("50%", self.grp_dimmer)
        self.lbl_night_opacity_val.setProperty("class", "center-value-badge")
        self.lbl_night_opacity_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.sld_night_opacity.valueChanged.connect(self._on_night_opacity_changed)
        night_row.addWidget(self.sld_night_opacity, 1)
        night_row.addWidget(self.lbl_night_opacity_val)
        dimmer_form.addRow(self.lbl_night_opacity, night_row)

        self.lbl_dimmer_step = QLabel(self.grp_dimmer)
        self.spn_dimmer_step = QSpinBox(self.grp_dimmer)
        self.spn_dimmer_step.setRange(1, 50)
        self.spn_dimmer_step.setSingleStep(1)
        self.spn_dimmer_step.setSuffix(" %")
        self.spn_dimmer_step.valueChanged.connect(self._mark_dirty)
        dimmer_form.addRow(self.lbl_dimmer_step, self.spn_dimmer_step)
        dimmer_layout.addLayout(dimmer_form)

        dimmer_actions = QHBoxLayout()
        dimmer_actions.addStretch(1)
        self.btn_test_dimmer = QPushButton(self.grp_dimmer)
        self.btn_test_dimmer.setProperty("class", "center-action-btn")
        self.btn_test_dimmer.setCursor(Qt.PointingHandCursor)
        self.btn_test_dimmer.clicked.connect(self._on_test_dimmer)
        dimmer_actions.addWidget(self.btn_test_dimmer)
        dimmer_layout.addLayout(dimmer_actions)

        top_row.addWidget(self.grp_system, 1)
        top_row.addWidget(self.grp_dimmer, 1)
        self._main_layout.addLayout(top_row)

        # 2. Средний ряд 1:1: Целевой дисплей (слева) + Stealth Focus и защита ввода (справа)
        mid_row = QHBoxLayout()
        mid_row.setSpacing(14)

        self.grp_display = QGroupBox(container)
        self.grp_display.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        disp_layout = QVBoxLayout(self.grp_display)
        disp_layout.setSpacing(10)

        self.display_topology = _DisplayTopologyPreview(self.grp_display)
        self.display_topology.screen_selected.connect(self._on_topology_screen_selected)
        disp_layout.addWidget(self.display_topology)

        disp_form = QFormLayout()
        disp_form.setSpacing(8)

        self.lbl_screen_index = QLabel(self.grp_display)
        screen_row = QHBoxLayout()
        screen_row.setSpacing(8)
        self.cmb_screen_index = QComboBox(self.grp_display)
        self._populate_screens_combo()
        self.cmb_screen_index.currentIndexChanged.connect(self._on_screen_combo_changed)

        self.btn_test_screen = QPushButton(self.grp_display)
        self.btn_test_screen.setProperty("class", "center-action-btn")
        self.btn_test_screen.setCursor(Qt.PointingHandCursor)
        self.btn_test_screen.clicked.connect(self._on_test_screen)

        screen_row.addWidget(self.cmb_screen_index, 1)
        screen_row.addWidget(self.btn_test_screen)
        disp_form.addRow(self.lbl_screen_index, screen_row)

        self.lbl_width = QLabel(self.grp_display)
        size_row = QHBoxLayout()
        size_row.setSpacing(10)
        self.spn_width = QSpinBox(self.grp_display)
        self.spn_width.setRange(320, 7680)
        self.spn_width.setSuffix(" px")
        self.spn_width.valueChanged.connect(self._mark_dirty)

        self.lbl_height = QLabel(self.grp_display)
        self.spn_height = QSpinBox(self.grp_display)
        self.spn_height.setRange(240, 4320)
        self.spn_height.setSuffix(" px")
        self.spn_height.valueChanged.connect(self._mark_dirty)

        size_row.addWidget(self.spn_width, 1)
        size_row.addSpacing(8)
        size_row.addWidget(self.lbl_height)
        size_row.addWidget(self.spn_height, 1)
        disp_form.addRow(self.lbl_width, size_row)
        disp_layout.addLayout(disp_form)

        # Строка: сворачиваемый спойлер fallback_geometry + кнопка "Заполнить из экрана"
        fallback_row = QHBoxLayout()
        fallback_row.setSpacing(8)
        self.btn_fallback_spoiler = QToolButton(self.grp_display)
        self.btn_fallback_spoiler.setCheckable(True)
        self.btn_fallback_spoiler.setChecked(False)
        self.btn_fallback_spoiler.setProperty("class", "center-spoiler-btn")
        self.btn_fallback_spoiler.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.btn_fallback_spoiler.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_fallback_spoiler.setArrowType(Qt.RightArrow)
        self.btn_fallback_spoiler.setCursor(Qt.PointingHandCursor)
        self.btn_fallback_spoiler.toggled.connect(self._on_fallback_spoiler_toggled)

        self.btn_fill_from_screen = QPushButton(self.grp_display)
        self.btn_fill_from_screen.setProperty("class", "center-action-btn")
        self.btn_fill_from_screen.setCursor(Qt.PointingHandCursor)
        self.btn_fill_from_screen.clicked.connect(self._on_fill_from_screen)

        fallback_row.addWidget(self.btn_fallback_spoiler, 1)
        fallback_row.addWidget(self.btn_fill_from_screen)
        disp_layout.addLayout(fallback_row)

        self.fallback_container = QFrame(self.grp_display)
        self.fallback_container.setProperty("class", "center-spoiler-body")
        self.fallback_container.setVisible(False)
        fb_layout = QHBoxLayout(self.fallback_container)
        fb_layout.setContentsMargins(10, 8, 10, 8)
        fb_layout.setSpacing(8)

        self.lbl_fallback = QLabel(self.fallback_container)
        fb_layout.addWidget(self.lbl_fallback)

        self.spn_fb_x = QSpinBox(self.fallback_container)
        self.spn_fb_y = QSpinBox(self.fallback_container)
        self.spn_fb_w = QSpinBox(self.fallback_container)
        self.spn_fb_h = QSpinBox(self.fallback_container)
        for axis_label, spn, lo, hi in (
            ("X:", self.spn_fb_x, -7680, 7680),
            ("Y:", self.spn_fb_y, -4320, 4320),
            ("W:", self.spn_fb_w, 320, 7680),
            ("H:", self.spn_fb_h, 240, 4320),
        ):
            lbl_axis = QLabel(axis_label, self.fallback_container)
            spn.setRange(lo, hi)
            spn.setSuffix(" px")
            spn.valueChanged.connect(self._mark_dirty)
            fb_layout.addWidget(lbl_axis)
            fb_layout.addWidget(spn, 1)

        disp_layout.addWidget(self.fallback_container)
        disp_layout.addStretch(1)

        # Stealth Focus и защита ввода (правая колонка среднего ряда)
        self.grp_stealth = QGroupBox(container)
        self.grp_stealth.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        stealth_layout = QVBoxLayout(self.grp_stealth)
        stealth_layout.setSpacing(8)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        self.lbl_presets = QLabel(self.grp_stealth)
        self.btn_preset_stealth = QPushButton(self.grp_stealth)
        self.btn_preset_stealth.setProperty("class", "center-preset-btn")
        self.btn_preset_stealth.setProperty("active", "false")
        self.btn_preset_stealth.setCursor(Qt.PointingHandCursor)
        self.btn_preset_stealth.clicked.connect(self._apply_stealth_preset)

        self.btn_preset_typing = QPushButton(self.grp_stealth)
        self.btn_preset_typing.setProperty("class", "center-preset-btn")
        self.btn_preset_typing.setProperty("active", "false")
        self.btn_preset_typing.setCursor(Qt.PointingHandCursor)
        self.btn_preset_typing.clicked.connect(self._apply_typing_preset)

        preset_row.addWidget(self.lbl_presets)
        preset_row.addWidget(self.btn_preset_stealth)
        preset_row.addWidget(self.btn_preset_typing)
        preset_row.addStretch(1)
        stealth_layout.addLayout(preset_row)

        self.chk_stealth_focus = QCheckBox(self.grp_stealth)
        self.chk_stealth_focus.toggled.connect(self._on_stealth_control_changed)
        self.lbl_stealth_restart_badge = QLabel(self.grp_stealth)
        self.lbl_stealth_restart_badge.setProperty("class", "center-restart-badge")
        self.lbl_stealth_focus_hint = QLabel(self.grp_stealth)
        self._add_stealth_option_row(
            stealth_layout,
            self.chk_stealth_focus,
            self.lbl_stealth_focus_hint,
            self.lbl_stealth_restart_badge,
        )

        self.chk_anti_warp = QCheckBox(self.grp_stealth)
        self.chk_anti_warp.toggled.connect(self._on_stealth_control_changed)
        self.lbl_anti_warp_restart_badge = QLabel(self.grp_stealth)
        self.lbl_anti_warp_restart_badge.setProperty("class", "center-restart-badge")
        self.lbl_anti_warp_hint = QLabel(self.grp_stealth)
        self._add_stealth_option_row(
            stealth_layout,
            self.chk_anti_warp,
            self.lbl_anti_warp_hint,
            self.lbl_anti_warp_restart_badge,
        )

        self.chk_mouse_barrier = QCheckBox(self.grp_stealth)
        self.chk_mouse_barrier.toggled.connect(self._on_stealth_control_changed)
        self.lbl_mouse_barrier_hint = QLabel(self.grp_stealth)
        self._add_stealth_option_row(
            stealth_layout,
            self.chk_mouse_barrier,
            self.lbl_mouse_barrier_hint,
        )

        self.chk_lock_input = QCheckBox(self.grp_stealth)
        self.chk_lock_input.toggled.connect(self._on_stealth_control_changed)
        self.lbl_lock_input_hint = QLabel(self.grp_stealth)
        self._add_stealth_option_row(
            stealth_layout,
            self.chk_lock_input,
            self.lbl_lock_input_hint,
        )

        delays_row = QHBoxLayout()
        delays_row.setSpacing(12)
        self.lbl_focus_delay = QLabel(self.grp_stealth)
        self.spn_focus_delay = QSpinBox(self.grp_stealth)
        self.spn_focus_delay.setRange(0, 2000)
        self.spn_focus_delay.valueChanged.connect(self._on_stealth_control_changed)

        self.lbl_cursor_delay = QLabel(self.grp_stealth)
        self.spn_cursor_delay = QSpinBox(self.grp_stealth)
        self.spn_cursor_delay.setRange(0, 2000)
        self.spn_cursor_delay.valueChanged.connect(self._on_stealth_control_changed)

        delays_row.addWidget(self.lbl_focus_delay)
        delays_row.addWidget(self.spn_focus_delay, 1)
        delays_row.addSpacing(8)
        delays_row.addWidget(self.lbl_cursor_delay)
        delays_row.addWidget(self.spn_cursor_delay, 1)
        stealth_layout.addLayout(delays_row)
        stealth_layout.addStretch(1)

        mid_row.addWidget(self.grp_display, 1)
        mid_row.addWidget(self.grp_stealth, 1)
        self._main_layout.addLayout(mid_row)

        # 4. Карточка диагностики, конфигурации и сброса настроек
        self.grp_diagnostics = QGroupBox(container)
        diag_layout = QVBoxLayout(self.grp_diagnostics)
        diag_layout.setSpacing(10)

        diag_form = QFormLayout()
        diag_form.setSpacing(8)

        self.lbl_diag_version_title = QLabel(self.grp_diagnostics)
        self.lbl_diag_version_val = QLabel(self.grp_diagnostics)
        self.lbl_diag_version_val.setProperty("class", "center-diag-value")
        diag_form.addRow(self.lbl_diag_version_title, self.lbl_diag_version_val)

        self.lbl_diag_dpi_title = QLabel(self.grp_diagnostics)
        self.lbl_diag_dpi_val = QLabel(self.grp_diagnostics)
        self.lbl_diag_dpi_val.setProperty("class", "center-diag-value")
        diag_form.addRow(self.lbl_diag_dpi_title, self.lbl_diag_dpi_val)

        self.lbl_diag_igpu_title = QLabel(self.grp_diagnostics)
        self.lbl_diag_igpu_val = QLabel(self.grp_diagnostics)
        self.lbl_diag_igpu_val.setProperty("class", "center-diag-value")
        self.lbl_diag_igpu_val.setWordWrap(True)
        diag_form.addRow(self.lbl_diag_igpu_title, self.lbl_diag_igpu_val)

        self.lbl_diag_screen_title = QLabel(self.grp_diagnostics)
        self.lbl_diag_screen_val = QLabel(self.grp_diagnostics)
        self.lbl_diag_screen_val.setProperty("class", "center-diag-value")
        diag_form.addRow(self.lbl_diag_screen_title, self.lbl_diag_screen_val)

        self.lbl_diag_config_path_title = QLabel(self.grp_diagnostics)
        self.lbl_diag_config_path_val = QLabel(self.grp_diagnostics)
        self.lbl_diag_config_path_val.setProperty("class", "center-diag-value")
        self.lbl_diag_config_path_val.setWordWrap(True)
        self.lbl_diag_config_path_val.setTextInteractionFlags(Qt.TextSelectableByMouse)
        diag_form.addRow(self.lbl_diag_config_path_title, self.lbl_diag_config_path_val)

        diag_layout.addLayout(diag_form)

        diag_actions = QHBoxLayout()
        diag_actions.setSpacing(10)
        self.btn_open_config_folder = QPushButton(self.grp_diagnostics)
        self.btn_open_config_folder.setProperty("class", "center-action-btn")
        self.btn_open_config_folder.setCursor(Qt.PointingHandCursor)
        self.btn_open_config_folder.clicked.connect(self._on_open_config_folder)

        self.btn_reset_defaults = QPushButton(self.grp_diagnostics)
        self.btn_reset_defaults.setProperty("class", "center-action-btn")
        self.btn_reset_defaults.setProperty("danger", "true")
        self.btn_reset_defaults.setCursor(Qt.PointingHandCursor)
        self.btn_reset_defaults.clicked.connect(self._on_reset_defaults)

        diag_actions.addWidget(self.btn_open_config_folder)
        diag_actions.addStretch(1)
        diag_actions.addWidget(self.btn_reset_defaults)
        diag_layout.addLayout(diag_actions)

        self._main_layout.addWidget(self.grp_diagnostics)
        self._main_layout.addStretch(1)
        disable_wheel_on_inputs(self)

    def _add_stealth_option_row(
        self,
        parent_layout: QVBoxLayout,
        checkbox: QCheckBox,
        hint_label: QLabel,
        restart_badge: Optional[QLabel] = None,
    ) -> None:
        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(checkbox)
        if restart_badge is not None:
            header.addWidget(restart_badge)
        header.addStretch(1)
        parent_layout.addLayout(header)

        hint_label.setProperty("class", "center-helper-text")
        hint_label.setWordWrap(True)
        parent_layout.addWidget(hint_label)

    def _on_fallback_spoiler_toggled(self, expanded: bool) -> None:
        self.fallback_container.setVisible(expanded)
        self.btn_fallback_spoiler.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)

    def _on_default_opacity_changed(self, value: int) -> None:
        self.lbl_default_opacity_val.setText(f"{value}%")
        self._mark_dirty()

    def _on_night_opacity_changed(self, value: int) -> None:
        self.lbl_night_opacity_val.setText(f"{value}%")
        self._mark_dirty()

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

    def _on_fill_from_screen(self) -> None:
        """Заполняет width/height и fallback_geometry из geometry() выбранного QScreen."""
        screens = QGuiApplication.screens()
        screen_val = self.cmb_screen_index.currentData()
        if screen_val is None:
            return
        idx = int(screen_val)
        if not (0 <= idx < len(screens)):
            return
        geo = screens[idx].geometry()
        self.spn_width.setValue(geo.width())
        self.spn_height.setValue(geo.height())
        self.spn_fb_x.setValue(geo.x())
        self.spn_fb_y.setValue(geo.y())
        self.spn_fb_w.setValue(geo.width())
        self.spn_fb_h.setValue(geo.height())

    def _on_test_screen(self) -> None:
        """Показать кратковременный frameless-оверлей с номером и разрешением выбранного QScreen."""
        screens = QGuiApplication.screens()
        screen_val = self.cmb_screen_index.currentData()
        if screen_val is None or not screens:
            return
        idx = int(screen_val)
        if not (0 <= idx < len(screens)):
            return

        self._close_screen_test_overlay()
        overlay = _ScreenTestOverlay(idx, screens[idx].geometry())
        self._screen_test_overlay = overlay
        overlay.show()
        self._screen_test_timer.start()

    def _close_screen_test_overlay(self) -> None:
        if self._screen_test_timer.isActive():
            self._screen_test_timer.stop()
        if self._screen_test_overlay is not None:
            try:
                self._screen_test_overlay.close()
                self._screen_test_overlay.deleteLater()
            except Exception:
                pass
            self._screen_test_overlay = None

    def _on_screen_combo_changed(self, *_args) -> None:
        screen_val = self.cmb_screen_index.currentData()
        if screen_val is not None:
            self.display_topology.set_selected_index(int(screen_val))
        self.lbl_diag_screen_val.setText(self._format_active_screen_status())
        self._mark_dirty()

    def _on_topology_screen_selected(self, screen_index: int) -> None:
        scr_idx = self.cmb_screen_index.findData(screen_index)
        if scr_idx < 0:
            self.cmb_screen_index.addItem(f"[{screen_index}]", screen_index)
            scr_idx = self.cmb_screen_index.findData(screen_index)
        if scr_idx >= 0:
            self.cmb_screen_index.setCurrentIndex(scr_idx)

    def _on_stealth_control_changed(self, *_args) -> None:
        self._update_stealth_preset_highlights()
        self._mark_dirty()

    def _apply_stealth_preset(self) -> None:
        self.chk_stealth_focus.setChecked(True)
        self.chk_anti_warp.setChecked(True)
        self.chk_mouse_barrier.setChecked(True)
        self.chk_lock_input.setChecked(False)
        self.spn_focus_delay.setValue(80)
        self.spn_cursor_delay.setValue(25)
        self._update_stealth_preset_highlights()

    def _apply_typing_preset(self) -> None:
        self.chk_lock_input.setChecked(True)
        self._update_stealth_preset_highlights()

    @staticmethod
    def _set_button_active(btn: QPushButton, active: bool) -> None:
        state = "true" if active else "false"
        if btn.property("active") != state:
            btn.setProperty("active", state)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _update_stealth_preset_highlights(self) -> None:
        is_stealth = (
            self.chk_stealth_focus.isChecked()
            and self.chk_anti_warp.isChecked()
            and self.chk_mouse_barrier.isChecked()
            and not self.chk_lock_input.isChecked()
            and self.spn_focus_delay.value() == 80
            and self.spn_cursor_delay.value() == 25
        )
        is_typing = self.chk_lock_input.isChecked()
        self._set_button_active(self.btn_preset_stealth, is_stealth)
        self._set_button_active(self.btn_preset_typing, is_typing)

    def _on_test_dimmer(self) -> None:
        night_opacity = round(self.sld_night_opacity.value() / 100.0, 2)
        self._dimmer_preview_active = True
        self.btn_test_dimmer.setEnabled(False)
        self.btn_test_dimmer.setText(t("settings.center.general.test_dimmer_running"))
        bus.dimmer_preview_requested.emit(night_opacity)
        self._dimmer_preview_timer.start()

    def _on_dimmer_preview_timeout(self) -> None:
        default_opacity = round(self.sld_default_opacity.value() / 100.0, 2)
        self._dimmer_preview_active = False
        self.btn_test_dimmer.setEnabled(True)
        self.btn_test_dimmer.setText(t("settings.center.general.test_dimmer"))
        bus.dimmer_preview_requested.emit(default_opacity)

    def _cancel_dimmer_preview(self) -> None:
        if self._dimmer_preview_timer.isActive():
            self._dimmer_preview_timer.stop()
        if self._dimmer_preview_active:
            self._dimmer_preview_active = False
            self.btn_test_dimmer.setEnabled(True)
            self.btn_test_dimmer.setText(t("settings.center.general.test_dimmer"))
            default_opacity = round(self.sld_default_opacity.value() / 100.0, 2)
            bus.dimmer_preview_requested.emit(default_opacity)

    def cleanup(self) -> None:
        self._close_screen_test_overlay()
        self._cancel_dimmer_preview()
        self.display_topology.cleanup()
        super().cleanup()

    def _load_from_config(self, cfg: AppConfig) -> None:
        self._is_loading = True
        try:
            lang_idx = self.cmb_language.findData(cfg.language)
            if lang_idx >= 0:
                self.cmb_language.setCurrentIndex(lang_idx)
            autostart_checked = (
                is_windows_autostart_enabled()
                if sys.platform == "win32"
                else bool(cfg.autostart)
            )
            self.chk_autostart.setChecked(autostart_checked)

            shell_idx = self.cmb_shell_mode.findData(cfg.ui_shell_mode)
            if shell_idx >= 0:
                self.cmb_shell_mode.setCurrentIndex(shell_idx)

            theme_idx = self.cmb_ui_theme.findData(cfg.ui_theme)
            if theme_idx >= 0:
                self.cmb_ui_theme.setCurrentIndex(theme_idx)

            scr_idx = self.cmb_screen_index.findData(cfg.display.screen_index)
            if scr_idx < 0:
                self.cmb_screen_index.addItem(f"[{cfg.display.screen_index}]", cfg.display.screen_index)
                scr_idx = self.cmb_screen_index.findData(cfg.display.screen_index)
            self.cmb_screen_index.setCurrentIndex(max(0, scr_idx))
            self.display_topology.set_selected_index(cfg.display.screen_index)

            self.spn_width.setValue(cfg.display.width)
            self.spn_height.setValue(cfg.display.height)
            fx, fy, fw, fh = cfg.display.fallback_geometry
            self.spn_fb_x.setValue(fx)
            self.spn_fb_y.setValue(fy)
            self.spn_fb_w.setValue(fw)
            self.spn_fb_h.setValue(fh)

            self.chk_stealth_focus.setChecked(cfg.stealth.enable_stealth_focus)
            self.chk_anti_warp.setChecked(cfg.stealth.anti_cursor_warp)
            self.chk_mouse_barrier.setChecked(cfg.stealth.mouse_barrier_enabled)
            self.chk_lock_input.setChecked(cfg.stealth.lock_input_mode)
            self.spn_focus_delay.setValue(cfg.stealth.focus_restore_delay_ms)
            self.spn_cursor_delay.setValue(cfg.stealth.cursor_restore_delay_ms)

            default_pct = max(0, min(95, int(round(cfg.dimmer.default_opacity * 100))))
            self.sld_default_opacity.setValue(default_pct)
            self.lbl_default_opacity_val.setText(f"{default_pct}%")

            night_pct = max(0, min(95, int(round(cfg.dimmer.night_mode_opacity * 100))))
            self.sld_night_opacity.setValue(night_pct)
            self.lbl_night_opacity_val.setText(f"{night_pct}%")

            step_pct = max(1, min(50, int(round(cfg.dimmer.step * 100))))
            self.spn_dimmer_step.setValue(step_pct)

            self._update_stealth_preset_highlights()
            self._refresh_diagnostics()
            self._set_dirty(False)
        finally:
            self._is_loading = False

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
                target_fps=base.display.target_fps,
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
                mouse_barrier_enabled=self.chk_mouse_barrier.isChecked(),
                focus_restore_delay_ms=self.spn_focus_delay.value(),
                cursor_restore_delay_ms=self.spn_cursor_delay.value(),
                lock_input_mode=self.chk_lock_input.isChecked(),
            ),
            dimmer=DimmerConfig(
                default_opacity=round(self.sld_default_opacity.value() / 100.0, 2),
                night_mode_opacity=round(self.sld_night_opacity.value() / 100.0, 2),
                step=round(self.spn_dimmer_step.value() / 100.0, 2),
            ),
            disabled_modules=base.disabled_modules,
            tracked_apps=base.tracked_apps,
            media=base.media,
            telemetry=base.telemetry,
            audio=base.audio,
            peripherals=base.peripherals,
            duckmain=base.duckmain,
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

        if new_cfg.autostart != prev_autostart or (
            sys.platform == "win32" and new_cfg.autostart != is_windows_autostart_enabled()
        ):
            set_windows_autostart(new_cfg.autostart)

        self._config = new_cfg
        self._set_dirty(False)

        if new_cfg.language != prev_lang or I18nManager().current_language != new_cfg.language:
            I18nManager().set_language(new_cfg.language, emit_signal=True)

        bus.app_config_updated.emit(new_cfg.model_dump())
        if new_cfg.ui_shell_mode != prev_shell_mode:
            bus.shell_mode_changed.emit(new_cfg.ui_shell_mode)
        if new_cfg.ui_theme != prev_theme:
            bus.theme_changed.emit(new_cfg.ui_theme)
        return True

    def discard_changes(self) -> None:
        self._config = load_config(self._config_path)
        self._load_from_config(self._config)

    def retranslate_ui(self) -> None:
        self.grp_system.setTitle(t("settings.center.general.system_section"))
        self.lbl_language.setText(t("settings.language.description"))
        self.chk_autostart.setText(t("settings.center.general.autostart"))
        self.lbl_shell_mode.setText(t("settings.center.general.shell_mode"))
        self.cmb_shell_mode.setItemText(0, t("settings.center.general.shell_mode_classic"))
        self.cmb_shell_mode.setItemText(1, t("settings.center.general.shell_mode_duckmain"))
        self.lbl_ui_theme.setText(t("settings.center.general.ui_theme"))
        self.cmb_ui_theme.setItemText(0, t("settings.center.general.ui_theme_obsidian"))
        self.cmb_ui_theme.setItemText(1, t("settings.center.general.ui_theme_duckmain"))

        self.grp_dimmer.setTitle(t("settings.center.general.dimmer_section"))
        self.lbl_default_opacity.setText(t("settings.dimmer.default_opacity"))
        self.lbl_night_opacity.setText(t("settings.dimmer.night_mode_opacity"))
        self.lbl_dimmer_step.setText(t("settings.dimmer.step"))
        self.btn_test_dimmer.setText(
            t("settings.center.general.test_dimmer_running")
            if self._dimmer_preview_active
            else t("settings.center.general.test_dimmer")
        )

        self.grp_display.setTitle(t("settings.center.general.target_display_section"))
        self.display_topology.retranslate_ui()
        self.lbl_screen_index.setText(t("settings.display.screen_index"))
        self.btn_fill_from_screen.setText(t("settings.center.general.fill_from_screen"))
        self.btn_test_screen.setText(t("settings.center.general.test_screen"))
        self.lbl_width.setText(t("settings.center.general.width"))
        self.lbl_height.setText(t("settings.center.general.height"))
        self.btn_fallback_spoiler.setText(t("settings.center.general.fallback_spoiler"))
        self.lbl_fallback.setText(t("settings.display.fallback_geometry"))

        self.grp_stealth.setTitle(t("settings.center.general.stealth_section"))
        self.lbl_presets.setText(t("settings.center.general.preset_label"))
        self.btn_preset_stealth.setText(t("settings.center.general.preset_stealth"))
        self.btn_preset_typing.setText(t("settings.center.general.preset_typing"))

        self.chk_stealth_focus.setText(t("settings.stealth.ws_noactivate"))
        self.lbl_stealth_restart_badge.setText(t("settings.center.general.restart_badge"))
        self.lbl_stealth_focus_hint.setText(t("settings.center.general.stealth_focus_hint"))

        self.chk_anti_warp.setText(t("settings.stealth.anti_cursor_warp"))
        self.lbl_anti_warp_restart_badge.setText(t("settings.center.general.restart_badge"))
        self.lbl_anti_warp_hint.setText(t("settings.center.general.anti_warp_hint"))

        self.chk_mouse_barrier.setText(t("settings.center.general.mouse_barrier"))
        self.lbl_mouse_barrier_hint.setText(t("settings.center.general.mouse_barrier_hint"))

        self.chk_lock_input.setText(t("settings.center.general.lock_input_mode"))
        self.lbl_lock_input_hint.setText(t("settings.center.general.lock_input_hint"))

        self.lbl_focus_delay.setText(t("settings.stealth.focus_delay"))
        self.lbl_cursor_delay.setText(t("settings.stealth.cursor_delay"))
        ms_suffix = " ms" if I18nManager().current_language == "en" else " мс"
        self.spn_focus_delay.setSuffix(ms_suffix)
        self.spn_cursor_delay.setSuffix(ms_suffix)

        self.grp_diagnostics.setTitle(t("settings.center.general.diagnostics_section"))
        self.lbl_diag_version_title.setText(t("settings.center.general.diag_version"))
        self.lbl_diag_dpi_title.setText(t("settings.center.general.diag_dpi"))
        self.lbl_diag_igpu_title.setText(t("settings.center.general.diag_igpu"))
        self.lbl_diag_screen_title.setText(t("settings.center.general.diag_screen"))
        self.lbl_diag_config_path_title.setText(t("settings.center.general.diag_config_path"))
        self.btn_open_config_folder.setText(t("settings.center.general.open_config_folder"))
        self.btn_reset_defaults.setText(t("settings.center.general.reset_defaults"))
        self._refresh_diagnostics()

    @staticmethod
    def _resolve_app_version() -> str:
        """Определить версию приложения: importlib.metadata -> pyproject.toml -> dev."""
        try:
            ver = importlib.metadata.version("duckdock")
            if ver:
                return ver
        except Exception:
            pass

        candidates = [Path(__file__).resolve().parents[3] / "pyproject.toml"]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "pyproject.toml")

        for pyproject_path in candidates:
            try:
                if pyproject_path.is_file():
                    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
                    ver = str(data.get("project", {}).get("version", "")).strip()
                    if ver:
                        return ver
            except Exception:
                continue

        return "dev"

    def _format_igpu_status(self) -> tuple[str, str]:
        flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").strip()
        if flags:
            return t("settings.center.general.diag_igpu_active"), flags
        return t("settings.center.general.diag_igpu_unset"), ""

    def _format_active_screen_status(self) -> str:
        screens = QGuiApplication.screens()
        screen_val = self.cmb_screen_index.currentData()
        if screen_val is None or not screens:
            return t("settings.center.general.diag_screen_unavailable")
        idx = int(screen_val)
        if not (0 <= idx < len(screens)):
            return t("settings.center.general.diag_screen_unavailable")
        scr = screens[idx]
        geo = scr.geometry()
        dpr = scr.devicePixelRatio()
        dpr_pct = int(round(dpr * 100))
        primary_suffix = (
            f" ({t('settings.center.general.topology_primary')})"
            if scr == QGuiApplication.primaryScreen()
            else ""
        )
        return f"[{idx}] {geo.width()}×{geo.height()} @ {dpr_pct}% (DPR {dpr:.2f}){primary_suffix}"

    def _refresh_diagnostics(self) -> None:
        self.lbl_diag_version_val.setText(self._resolve_app_version())
        self.lbl_diag_dpi_val.setText(get_dpi_awareness_status())
        igpu_text, igpu_tooltip = self._format_igpu_status()
        self.lbl_diag_igpu_val.setText(igpu_text)
        self.lbl_diag_igpu_val.setToolTip(igpu_tooltip)
        self.lbl_diag_screen_val.setText(self._format_active_screen_status())
        self.lbl_diag_config_path_val.setText(str(resolve_config_path(self._config_path)))

    def _on_open_config_folder(self) -> None:
        cfg_path = resolve_config_path(self._config_path)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(cfg_path.parent)))

    def _confirm_reset_defaults(self) -> bool:
        reply = QMessageBox.question(
            self,
            t("settings.center.general.reset_confirm_title"),
            t("settings.center.general.reset_confirm_body"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _on_reset_defaults(self) -> None:
        if not self._confirm_reset_defaults():
            return
        self._load_from_config(AppConfig())
        self._set_dirty(True)


__all__ = ["GeneralSettingsTab"]
