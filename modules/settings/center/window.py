"""
Главное окно Единого центра настроек DuckDock (SettingsCenterWindow).
Открывается как независимое top-level окно на основном 27" мониторе.
"""
from __future__ import annotations

import json
import logging
import warnings
import zipfile
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.config_schema import (
    AppConfig,
    _resolve_config_path,
    load_config,
    resolve_config_dir,
    save_config,
)
from core.event_bus import bus
from core.i18n import I18nManager, t
from core.module_registry import SETTINGS_MODULES, get_settings_index
from core.settings_base import BaseSettingsTab, PlaceholderSettingsTab
from modules.settings.center.styles import (
    NAV_WIDTH,
    WINDOW_DEFAULT_SIZE,
    WINDOW_MIN_SIZE,
    apply_settings_center_theme,
)

logger = logging.getLogger("duckdock.settings.center.window")

TAB_DEFINITIONS: Tuple[Tuple[str, str, str], ...] = tuple(
    (desc.module_id, desc.icon, desc.settings_title_key) for desc in SETTINGS_MODULES
)


def _resolve_deck_config_target(
    config_path: Optional[Path | str] = None,
    deck_config_path: Optional[Path | str] = None,
) -> Path:
    if deck_config_path is not None:
        return Path(deck_config_path)
    cfg_dir = resolve_config_dir(config_path)
    nested = cfg_dir / "config" / "deck_config.json"
    if nested.exists():
        return nested
    flat = cfg_dir / "deck_config.json"
    if flat.exists():
        return flat
    return nested


def export_profile_zip(
    zip_path: Path | str,
    config_path: Optional[Path | str] = None,
    deck_config_path: Optional[Path | str] = None,
) -> bool:
    """Экспортировать config.json и конфигурацию DuckDeck в .zip архив."""
    try:
        resolved_cfg = _resolve_config_path(config_path)
        cfg = load_config(resolved_cfg)
        deck_path = _resolve_deck_config_target(resolved_cfg, deck_config_path)

        target_zip = Path(zip_path)
        target_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("config.json", cfg.model_dump_json(indent=2))
            if deck_path.is_file():
                zf.writestr("deck_config.json", deck_path.read_text(encoding="utf-8"))
        return True
    except Exception as exc:
        logger.warning("Failed to export profile zip %s: %s", zip_path, exc)
        return False


def import_profile_zip(
    zip_path: Path | str,
    config_path: Optional[Path | str] = None,
    deck_config_path: Optional[Path | str] = None,
    deck_validator: Optional[Callable[[str], str]] = None,
) -> Optional[AppConfig]:
    """Импортировать и провалидировать config.json (Pydantic) и deck_config.json из .zip."""
    try:
        resolved_cfg = _resolve_config_path(config_path)
        with zipfile.ZipFile(Path(zip_path), "r") as zf:
            names = set(zf.namelist())
            if "config.json" not in names:
                raise ValueError("Archive does not contain config.json")

            raw_cfg = zf.read("config.json").decode("utf-8")
            parsed_cfg = AppConfig.model_validate_json(raw_cfg)

            raw_deck: Optional[str] = None
            if "deck_config.json" in names:
                raw_deck = zf.read("deck_config.json").decode("utf-8")
                if deck_validator is not None:
                    raw_deck = deck_validator(raw_deck)
                else:
                    deck_obj = json.loads(raw_deck)
                    if not isinstance(deck_obj, dict) or not isinstance(deck_obj.get("pages"), list):
                        raise ValueError("Invalid deck_config.json structure")

        if not save_config(parsed_cfg, resolved_cfg):
            return None

        if raw_deck is not None:
            deck_target = _resolve_deck_config_target(resolved_cfg, deck_config_path)
            deck_target.parent.mkdir(parents=True, exist_ok=True)
            tmp_deck = deck_target.parent / f"{deck_target.name}.tmp"
            tmp_deck.write_text(raw_deck, encoding="utf-8")
            tmp_deck.replace(deck_target)

        return parsed_cfg
    except Exception as exc:
        logger.warning("Failed to import profile zip %s: %s", zip_path, exc)
        return None


class SettingsCenterWindow(QMainWindow):
    """
    Окно Единого центра настроек DuckDock с левой навигацией на 6 вкладок,
    областью контента QStackedWidget и нижней панелью статуса/действий.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("settings_center_window")
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setMinimumSize(WINDOW_MIN_SIZE[0], WINDOW_MIN_SIZE[1])
        self.resize(WINDOW_DEFAULT_SIZE[0], WINDOW_DEFAULT_SIZE[1])

        self._tabs: List[BaseSettingsTab] = []
        self._nav_buttons: List[QPushButton] = []
        self._nav_icon_labels: List[QLabel] = []
        self._nav_title_labels: List[QLabel] = []
        self._nav_dirty_dots: List[QLabel] = []
        self._active_tab_index: int = 0
        self._skip_close_dialog: bool = False
        self._is_cleaned_up: bool = False

        self._init_ui()
        apply_settings_center_theme(self)

        self._is_i18n_connected: bool = True
        bus.language_changed.connect(self._on_language_changed)
        self.retranslate_ui()
        self.set_active_tab(0)

    def _init_ui(self) -> None:
        root_widget = QWidget(self)
        root_widget.setObjectName("settings_center_root")
        self.setCentralWidget(root_widget)

        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 0. Верхняя панель: быстрый поиск и экспорт/импорт профиля (.zip)
        topbar = QFrame(root_widget)
        topbar.setObjectName("settings_center_topbar")
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(16, 8, 16, 8)
        topbar_layout.setSpacing(8)

        self.txt_search = QLineEdit(topbar)
        self.txt_search.setObjectName("settings_center_search")
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.textChanged.connect(self._on_search_text_changed)
        topbar_layout.addWidget(self.txt_search, 1)

        self.btn_export_profile = QPushButton(topbar)
        self.btn_export_profile.setProperty("class", "center-action-btn")
        self.btn_export_profile.setCursor(Qt.PointingHandCursor)
        self.btn_export_profile.clicked.connect(self._on_export_profile)
        topbar_layout.addWidget(self.btn_export_profile)

        self.btn_import_profile = QPushButton(topbar)
        self.btn_import_profile.setProperty("class", "center-action-btn")
        self.btn_import_profile.setCursor(Qt.PointingHandCursor)
        self.btn_import_profile.clicked.connect(self._on_import_profile)
        topbar_layout.addWidget(self.btn_import_profile)

        root_layout.addWidget(topbar)

        # Основная область: левая навигация + правый QStackedWidget
        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # 1. Левая навигационная панель (96px, иконки с подписями и индикатором dirty)
        nav_frame = QFrame(root_widget)
        nav_frame.setObjectName("settings_center_nav")
        nav_frame.setFixedWidth(NAV_WIDTH)
        nav_layout = QVBoxLayout(nav_frame)
        nav_layout.setContentsMargins(8, 12, 8, 12)
        nav_layout.setSpacing(6)

        self.stack = QStackedWidget(root_widget)
        self.stack.setObjectName("settings_center_stack")

        for idx, (_tab_id, icon, title_key) in enumerate(TAB_DEFINITIONS):
            btn = QPushButton(nav_frame)
            btn.setProperty("class", "center-nav-btn")
            btn.setFixedSize(QSize(80, 64))
            btn.setCursor(Qt.PointingHandCursor)

            btn_layout = QVBoxLayout(btn)
            btn_layout.setContentsMargins(4, 6, 4, 6)
            btn_layout.setSpacing(2)

            lbl_icon = QLabel(icon, btn)
            lbl_icon.setObjectName("settings_nav_icon")
            lbl_icon.setAlignment(Qt.AlignCenter)
            lbl_icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            btn_layout.addWidget(lbl_icon)

            lbl_title = QLabel(btn)
            lbl_title.setObjectName("settings_nav_label")
            lbl_title.setAlignment(Qt.AlignCenter)
            lbl_title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            btn_layout.addWidget(lbl_title)

            dot = QLabel(btn)
            dot.setObjectName("settings_nav_dirty_dot")
            dot.setFixedSize(8, 8)
            dot.move(66, 6)
            dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            dot.setVisible(False)

            btn.clicked.connect(lambda _checked=False, i=idx: self.set_active_tab(i))
            nav_layout.addWidget(btn)
            self._nav_buttons.append(btn)
            self._nav_icon_labels.append(lbl_icon)
            self._nav_title_labels.append(lbl_title)
            self._nav_dirty_dots.append(dot)

            placeholder = PlaceholderSettingsTab(title_key=title_key, parent=self.stack)
            placeholder.dirty_changed.connect(self._on_tab_dirty_changed)
            self._tabs.append(placeholder)
            self.stack.addWidget(placeholder)

        nav_layout.addStretch(1)
        body_layout.addWidget(nav_frame)
        body_layout.addWidget(self.stack, 1)
        root_layout.addLayout(body_layout, 1)

        # 2. Нижняя панель статуса и действий
        footer = QFrame(root_widget)
        footer.setObjectName("settings_center_footer")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(16, 6, 16, 6)
        footer_layout.setSpacing(10)

        self.lbl_dirty_status = QLabel(footer)
        self.lbl_dirty_status.setObjectName("settings_center_dirty_label")
        footer_layout.addWidget(self.lbl_dirty_status)
        footer_layout.addStretch(1)

        self.btn_discard = QPushButton(footer)
        self.btn_discard.setProperty("class", "center-action-btn")
        self.btn_discard.setCursor(Qt.PointingHandCursor)
        self.btn_discard.clicked.connect(self.discard_all)
        footer_layout.addWidget(self.btn_discard)

        self.btn_apply = QPushButton(footer)
        self.btn_apply.setProperty("class", "center-action-btn")
        self.btn_apply.setProperty("primary", "true")
        self.btn_apply.setCursor(Qt.PointingHandCursor)
        self.btn_apply.clicked.connect(self.apply_all)
        footer_layout.addWidget(self.btn_apply)

        self.btn_close = QPushButton(footer)
        self.btn_close.setProperty("class", "center-action-btn")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.close)
        footer_layout.addWidget(self.btn_close)

        root_layout.addWidget(footer)

    def register_tab(self, index_or_id: int | str, tab: BaseSettingsTab) -> None:
        """Заменить вкладку по индексу или строковому module_id на реальную реализацию."""
        index = get_settings_index(index_or_id)
        if not (0 <= index < len(self._tabs)):
            raise IndexError(f"Tab index out of range: {index_or_id}")

        old_tab = self._tabs[index]
        if old_tab is tab:
            return

        try:
            old_tab.dirty_changed.disconnect(self._on_tab_dirty_changed)
        except Exception:
            pass
        old_tab.cleanup()

        self.stack.removeWidget(old_tab)
        old_tab.deleteLater()

        tab.setParent(self.stack)
        tab.dirty_changed.connect(self._on_tab_dirty_changed)
        self._tabs[index] = tab
        self.stack.insertWidget(index, tab)

        if self._active_tab_index == index:
            self.stack.setCurrentIndex(index)

        tab.retranslate_ui()
        self._refresh_dirty_indicator()

    def get_tab(self, index_or_id: int | str) -> Optional[BaseSettingsTab]:
        """Получить виджет вкладки по индексу или module_id."""
        index = get_settings_index(index_or_id)
        if 0 <= index < len(self._tabs):
            return self._tabs[index]
        return None

    def set_active_tab(self, index_or_id: int | str) -> None:
        """Переключить активную вкладку по индексу или строковому module_id."""
        if not self._tabs:
            return
        index = get_settings_index(index_or_id)
        clamped = max(0, min(index, len(self._tabs) - 1))
        self._active_tab_index = clamped
        self.stack.setCurrentIndex(clamped)

        for idx, btn in enumerate(self._nav_buttons):
            is_active = idx == clamped
            btn.setProperty("active", "true" if is_active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def active_tab_index(self) -> int:
        """Возвращает индекс текущей активной вкладки."""
        return self._active_tab_index

    def has_unsaved_changes(self) -> bool:
        """Возвращает True, если хотя бы одна вкладка имеет несохранённые изменения."""
        return any(tab.is_dirty() for tab in self._tabs)

    def apply_all(self) -> bool:
        """Применить изменения на всех изменённых вкладках."""
        all_ok = True
        for tab in self._tabs:
            if tab.is_dirty():
                try:
                    if not tab.apply_changes():
                        all_ok = False
                except Exception as exc:
                    logger.warning("Failed to apply changes in tab %s: %s", tab, exc)
                    all_ok = False
        self._refresh_dirty_indicator()
        return all_ok

    def discard_all(self) -> None:
        """Сбросить несохранённые изменения на всех изменённых вкладках."""
        for tab in self._tabs:
            if tab.is_dirty():
                try:
                    tab.discard_changes()
                except Exception as exc:
                    logger.warning("Failed to discard changes in tab %s: %s", tab, exc)
        self._refresh_dirty_indicator()

    def _on_tab_dirty_changed(self, _dirty: bool) -> None:
        self._refresh_dirty_indicator()

    def _refresh_dirty_indicator(self) -> None:
        dirty = self.has_unsaved_changes()
        self.lbl_dirty_status.setProperty("dirty", "true" if dirty else "false")
        self.lbl_dirty_status.setText(
            t("settings.center.status.unsaved")
            if dirty
            else t("settings.center.status.saved")
        )
        self.lbl_dirty_status.style().unpolish(self.lbl_dirty_status)
        self.lbl_dirty_status.style().polish(self.lbl_dirty_status)
        self.btn_discard.setEnabled(dirty)
        self.btn_apply.setEnabled(dirty)

        for idx, tab in enumerate(self._tabs):
            tab_dirty = tab.is_dirty()
            if idx < len(self._nav_buttons):
                btn = self._nav_buttons[idx]
                btn.setProperty("dirty", "true" if tab_dirty else "false")
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            if idx < len(self._nav_dirty_dots):
                self._nav_dirty_dots[idx].setVisible(tab_dirty)

    def _on_language_changed(self, _lang_code: str) -> None:
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Обновить все текстовые метки окна и вкладок."""
        self.setWindowTitle(t("settings.center.title"))

        for idx, (btn, (tab_id, _icon, title_key)) in enumerate(
            zip(self._nav_buttons, TAB_DEFINITIONS)
        ):
            btn.setToolTip(t(title_key))
            if idx < len(self._nav_title_labels):
                lbl = self._nav_title_labels[idx]
                short_text = t(f"settings.center.nav_short.{tab_id}")
                lbl.setText(lbl.fontMetrics().elidedText(short_text, Qt.ElideRight, 72))

        self.btn_discard.setText(t("settings.center.actions.reset"))
        self.btn_apply.setText(t("settings.center.actions.apply"))
        self.btn_close.setText(t("common.actions.close"))
        self.txt_search.setPlaceholderText(t("settings.center.search.placeholder"))
        self.btn_export_profile.setText(t("settings.center.actions.export_profile"))
        self.btn_import_profile.setText(t("settings.center.actions.import_profile"))
        self._refresh_dirty_indicator()

        for tab in self._tabs:
            tab.retranslate_ui()

    def _on_search_text_changed(self, query: str) -> None:
        """Фильтровать и подсвечивать QGroupBox на вкладках по строке поиска."""
        q = query.strip().lower()
        first_match_idx: Optional[int] = None
        tab_matches: List[bool] = []

        for idx, tab in enumerate(self._tabs):
            groups = tab.findChildren(QGroupBox)
            any_group_matched = False
            for grp in groups:
                matched = False
                if q:
                    parts = [grp.title().lower()]
                    for lbl in grp.findChildren(QLabel):
                        parts.append(lbl.text().lower())
                    for btn in grp.findChildren(QAbstractButton):
                        parts.append(btn.text().lower())
                    matched = any(q in part for part in parts if part)

                if matched:
                    any_group_matched = True
                grp.setProperty("search_match", "true" if matched else "false")
                grp.style().unpolish(grp)
                grp.style().polish(grp)

            title_matched = bool(q and q in t(TAB_DEFINITIONS[idx][2]).lower())
            tab_matched = any_group_matched or title_matched
            tab_matches.append(tab_matched)
            if tab_matched and first_match_idx is None:
                first_match_idx = idx

            if idx < len(self._nav_buttons):
                nav_btn = self._nav_buttons[idx]
                nav_btn.setProperty("search_match", "true" if tab_matched else "false")
                nav_btn.style().unpolish(nav_btn)
                nav_btn.style().polish(nav_btn)

        if q and first_match_idx is not None:
            if not (0 <= self._active_tab_index < len(tab_matches)) or not tab_matches[self._active_tab_index]:
                self.set_active_tab(first_match_idx)

    def _on_export_profile(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            t("settings.center.dialogs.export_title"),
            "duckdock_profile.zip",
            "ZIP Archives (*.zip);;All Files (*.*)",
        )
        if not file_path:
            return
        if export_profile_zip(file_path):
            QMessageBox.information(
                self,
                t("settings.center.dialogs.export_title"),
                t("settings.center.dialogs.export_success"),
            )
        else:
            QMessageBox.warning(
                self,
                t("settings.center.dialogs.export_title"),
                t("settings.center.dialogs.export_error"),
            )

    def _on_import_profile(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            t("settings.center.dialogs.import_title"),
            "",
            "ZIP Archives (*.zip);;All Files (*.*)",
        )
        if not file_path:
            return
        parsed_cfg = import_profile_zip(file_path)
        if parsed_cfg is None:
            QMessageBox.warning(
                self,
                t("settings.center.dialogs.import_title"),
                t("settings.center.dialogs.import_error"),
            )
            return

        for tab in self._tabs:
            try:
                tab.discard_changes()
            except Exception as exc:
                logger.warning("Failed to reload tab %s after import: %s", tab, exc)

        self._refresh_dirty_indicator()
        if I18nManager().current_language != parsed_cfg.language:
            I18nManager().set_language(parsed_cfg.language, emit_signal=True)
        bus.app_config_updated.emit(parsed_cfg.model_dump())
        bus.deck_config_updated.emit()

        QMessageBox.information(
            self,
            t("settings.center.dialogs.import_title"),
            t("settings.center.dialogs.import_success"),
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        """Проверка несохранённых изменений перед закрытием окна."""
        if not self._skip_close_dialog and self.has_unsaved_changes():
            reply = QMessageBox.question(
                self,
                t("settings.center.dialogs.unsaved_title"),
                t("settings.center.actions.unsaved_warning"),
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            if reply == QMessageBox.Save:
                if not self.apply_all():
                    event.ignore()
                    return
            elif reply == QMessageBox.Cancel:
                event.ignore()
                return
            elif reply != QMessageBox.Discard:
                event.ignore()
                return

        self.cleanup()
        event.accept()

    def cleanup(self) -> None:
        """Отписка от EventBus и очистка ресурсов всех вкладок."""
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            if getattr(self, "_is_i18n_connected", False):
                self._is_i18n_connected = False
                try:
                    bus.language_changed.disconnect(self._on_language_changed)
                except Exception:
                    pass

        for tab in self._tabs:
            try:
                tab.dirty_changed.disconnect(self._on_tab_dirty_changed)
            except Exception:
                pass
            try:
                tab.cleanup()
            except Exception:
                pass


__all__ = [
    "SettingsCenterWindow",
    "TAB_DEFINITIONS",
    "export_profile_zip",
    "import_profile_zip",
]
