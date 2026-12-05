"""
Карточка QuickDeckCard для DuckMain Dashboard.
Полностью изолирована от modules.deck.* (взаимодействие через EventBus / ModuleContext).
"""
from __future__ import annotations

import json
import os
import warnings
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import bus
from core.i18n import t
from ui.dashboard.styles import DEFAULT_DECK_CONFIG_PATH, set_widget_state


class QuickDeckCard(QFrame):
    """Правая верхняя карточка Dashboard (~45%): сетка 2x2 быстрых макросов DuckDeck."""

    open_requested = Signal()

    def __init__(
        self,
        deck_config_path: str = DEFAULT_DECK_CONFIG_PATH,
        deck_provider: Optional[Callable[[], Dict[str, Any]]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("dash_quick_deck_card")
        self.setProperty("dashboardCard", "true")
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_AcceptTouchEvents, True)

        self._deck_config_path = deck_config_path
        self._deck_provider = deck_provider
        self._snapshot: Dict[str, Any] = {"active_profile": "default", "pages": []}
        self._active_page_id: str = "default"
        self._buttons_cfg: List[Optional[Dict[str, Any]]] = [None, None, None, None]
        self._slot_buttons: List[QPushButton] = []
        self._is_cleaned_up: bool = False

        bus.deck_snapshot_updated.connect(self._on_deck_snapshot_updated)
        bus.deck_action_started.connect(self._on_action_started)
        bus.deck_action_finished.connect(self._on_action_finished)

        self._init_ui()
        self.reload_config()
        self.retranslate_ui()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self.lbl_title = QLabel(self)
        self.lbl_title.setProperty("dashboardTitle", "true")
        self.lbl_title.setFocusPolicy(Qt.NoFocus)
        header.addWidget(self.lbl_title)

        header.addStretch(1)

        self.btn_open_deck = QPushButton(self)
        self.btn_open_deck.setProperty("dashHeaderBtn", "true")
        self.btn_open_deck.setFocusPolicy(Qt.NoFocus)
        self.btn_open_deck.setAttribute(Qt.WA_AcceptTouchEvents, True)
        self.btn_open_deck.clicked.connect(self.open_requested.emit)
        header.addWidget(self.btn_open_deck)

        root.addLayout(header)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        for idx in range(4):
            btn = QPushButton(self)
            btn.setProperty("quickDeckBtn", "true")
            btn.setProperty("state", "idle")
            btn.setProperty("empty", "true")
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setAttribute(Qt.WA_AcceptTouchEvents, True)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            btn.clicked.connect(lambda _checked=False, i=idx: self._on_slot_clicked(i))
            self._slot_buttons.append(btn)
            grid.addWidget(btn, idx // 2, idx % 2)

        root.addLayout(grid, stretch=1)

    def _load_snapshot_from_file(self) -> Dict[str, Any]:
        """Резервное чтение JSON-конфига DuckDeck без прямого импорта modules.deck."""
        if not self._deck_config_path or not os.path.isfile(self._deck_config_path):
            return {"active_profile": "default", "pages": []}
        try:
            with open(self._deck_config_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                return raw
        except Exception:
            pass
        return {"active_profile": "default", "pages": []}

    def _apply_snapshot(self, snapshot: Dict[str, Any]) -> None:
        if not isinstance(snapshot, dict):
            return
        pages = snapshot.get("pages") or []
        self._snapshot = {
            "active_profile": str(snapshot.get("active_profile") or "default"),
            "pages": list(pages),
        }
        non_empty = [p for p in self._snapshot["pages"] if len(p.get("buttons") or []) > 0] or self._snapshot["pages"]
        target_id = self._snapshot["active_profile"] or (
            str(non_empty[0].get("id")) if non_empty else "default"
        )
        if non_empty and not any(str(p.get("id")) == target_id for p in non_empty):
            target_id = str(non_empty[0].get("id") or "default")
        self.set_active_page(target_id)

    def _on_deck_snapshot_updated(self, snapshot: dict) -> None:
        if self._is_cleaned_up or not isinstance(snapshot, dict):
            return
        self._apply_snapshot(snapshot)

    def reload_config(self) -> None:
        if self._deck_provider is not None:
            try:
                snap = self._deck_provider()
                if isinstance(snap, dict):
                    self._apply_snapshot(snap)
                    return
            except Exception:
                pass

        prev_pages = self._snapshot.get("pages")
        self._snapshot = {"active_profile": "default", "pages": []}
        bus.deck_snapshot_requested.emit()
        if self._snapshot.get("pages"):
            return

        file_snap = self._load_snapshot_from_file()
        if file_snap.get("pages"):
            self._apply_snapshot(file_snap)
        elif prev_pages:
            self._apply_snapshot({"active_profile": self._active_page_id, "pages": prev_pages})
        else:
            self.set_active_page("default")

    def set_active_page(self, page_id: str) -> None:
        self._active_page_id = page_id
        pages = self._snapshot.get("pages") or []
        page = next(
            (p for p in pages if str(p.get("id")) == page_id),
            pages[0] if pages else None,
        )
        raw_buttons = list(page.get("buttons") or []) if isinstance(page, dict) else []
        buttons = sorted(raw_buttons, key=lambda b: int(b.get("slot_index", 0)))
        self._buttons_cfg = [buttons[i] if i < len(buttons) else None for i in range(4)]
        self._render_slots()

    def _render_slots(self) -> None:
        for idx, btn in enumerate(self._slot_buttons):
            cfg = self._buttons_cfg[idx]
            title_val = str(cfg.get("title") or "") if isinstance(cfg, dict) else ""
            icon_val = str(cfg.get("icon") or "").strip() if isinstance(cfg, dict) else ""
            name_val = str(cfg.get("name") or "") if isinstance(cfg, dict) else ""
            id_val = str(cfg.get("id") or "") if isinstance(cfg, dict) else ""

            if cfg is None or (not title_val and not icon_val):
                btn.setIcon(QIcon())
                btn.setText(f"— {t('duckmain.dashboard.quick_deck_empty')} {idx + 1}")
                btn.setEnabled(False)
                set_widget_state(btn, "empty", "true")
                set_widget_state(btn, "state", "idle")
            else:
                title_part = title_val or name_val or id_val
                if icon_val and os.path.isfile(icon_val):
                    btn.setIcon(QIcon(icon_val))
                    btn.setIconSize(QSize(22, 22))
                    label = title_part
                elif icon_val and ("/" in icon_val or "\\" in icon_val or icon_val.endswith((".svg", ".png", ".ico"))):
                    btn.setIcon(QIcon())
                    label = title_part
                else:
                    btn.setIcon(QIcon())
                    label = f"{icon_val} {title_part}".strip() if icon_val else title_part
                btn.setText(label if len(label) <= 18 else f"{label[:16]}…")
                btn.setEnabled(True)
                set_widget_state(btn, "empty", "false")
                set_widget_state(btn, "state", "idle")

    def _on_slot_clicked(self, idx: int) -> None:
        if not (0 <= idx < len(self._buttons_cfg)):
            return
        cfg = self._buttons_cfg[idx]
        if cfg is None:
            return
        bus.deck_action_requested.emit(
            {
                "button_id": str(cfg.get("id") or ""),
                "page_id": self._active_page_id,
                "slot_index": idx,
                "title": str(cfg.get("title") or ""),
            }
        )

    def _find_slot_by_button_id(self, button_id: str) -> Optional[QPushButton]:
        for idx, cfg in enumerate(self._buttons_cfg):
            if isinstance(cfg, dict) and str(cfg.get("id") or "") == button_id:
                return self._slot_buttons[idx]
        return None

    def _on_action_started(self, button_id: str) -> None:
        btn = self._find_slot_by_button_id(button_id)
        if btn is not None:
            set_widget_state(btn, "state", "executing")

    def _on_action_finished(self, button_id: str, success: bool, _message: str) -> None:
        btn = self._find_slot_by_button_id(button_id)
        if btn is not None:
            set_widget_state(btn, "state", "success" if success else "error")
            QTimer.singleShot(900, lambda b=btn: self._reset_slot_state(b))

    def _reset_slot_state(self, btn: QPushButton) -> None:
        if self._is_cleaned_up:
            return
        try:
            set_widget_state(btn, "state", "idle")
        except RuntimeError:
            pass

    def retranslate_ui(self) -> None:
        self.lbl_title.setText(t("duckmain.dashboard.quick_deck_title"))
        self.btn_open_deck.setText(f"{t('duckmain.dashboard.quick_deck_open')} ›")
        self._render_slots()

    def cleanup(self) -> None:
        if self._is_cleaned_up:
            return
        self._is_cleaned_up = True
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            for sig, slot in (
                (bus.deck_snapshot_updated, self._on_deck_snapshot_updated),
                (bus.deck_action_started, self._on_action_started),
                (bus.deck_action_finished, self._on_action_finished),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
