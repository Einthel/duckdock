"""
Правая секция DeckInteractivePanel: телеметрия, тикер уведомлений и настройки (DeckRightSection, 280x216 px).
Инвариант: Qt.NoFocus.
"""
import logging
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_CYAN,
    BORDER_SURFACE_2,
    RADIUS_MD,
    STATUS_DANGER,
    STATUS_SUCCESS_ALT,
    STATUS_WARNING,
    SURFACE_2_CARD,
    SURFACE_3_HOVER,
    TEXT_SECONDARY_MED,
    TOUCH_MIN_SIZE,
)

logger = logging.getLogger("duckdock.deck.right_section")


class DeckRightSection(QFrame):
    """
    Правая секция DeckInteractivePanel (280x216 px).
    Включает:
      - Бейджи телеметрии CPU / GPU (°C) с пороговой цветовой индикацией.
      - Слот бейджей батарей периферии (BatteryBadgeStrip).
      - Кнопку настроек ⚙ (44x44 px).
      - Тикер уведомлений (NotificationTicker) с автосбросом через 3 секунды.
    Инвариант: Qt.NoFocus.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        battery_strip: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DeckRightSection")
        self.setFixedSize(280, 216)
        self.setFocusPolicy(Qt.NoFocus)

        self._battery_strip = battery_strip
        self._eventbus_connected = False
        self._last_cpu_temp: Optional[float] = None
        self._last_gpu_temp: Optional[float] = None
        self._init_ui()
        self._subscribe_eventbus()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        # Верхняя строка: Датчики и Шестеренка
        top_layout = QHBoxLayout()
        top_layout.setSpacing(8)

        # Бейджи датчиков
        sensors_layout = QVBoxLayout()
        sensors_layout.setSpacing(4)

        self.lbl_cpu = QLabel(t("deck.interactive.cpu_temp", temp="--"), self)
        self.lbl_cpu.setFocusPolicy(Qt.NoFocus)
        self.lbl_cpu.setStyleSheet(f"color: {STATUS_SUCCESS_ALT}; font-size: 12px; font-weight: 600;")
        sensors_layout.addWidget(self.lbl_cpu)

        self.lbl_gpu = QLabel(t("deck.interactive.gpu_temp", temp="--"), self)
        self.lbl_gpu.setFocusPolicy(Qt.NoFocus)
        self.lbl_gpu.setStyleSheet(f"color: {STATUS_SUCCESS_ALT}; font-size: 12px; font-weight: 600;")
        sensors_layout.addWidget(self.lbl_gpu)

        top_layout.addLayout(sensors_layout)
        top_layout.addStretch()

        # Кнопка настроек ⚙
        self.btn_settings = QPushButton("⚙", self)
        self.btn_settings.setFixedSize(TOUCH_MIN_SIZE, TOUCH_MIN_SIZE)
        self.btn_settings.setFocusPolicy(Qt.NoFocus)
        self.btn_settings.setStyleSheet(f"""
            QPushButton {{
                background-color: {SURFACE_2_CARD};
                color: {TEXT_SECONDARY_MED};
                border: 1px solid {BORDER_SURFACE_2};
                border-radius: 10px;
                font-size: 18px;
            }}
            QPushButton:pressed {{
                background-color: {SURFACE_3_HOVER};
                color: {ACCENT_CYAN};
                border-color: {ACCENT_CYAN};
            }}
        """)
        self.btn_settings.clicked.connect(self._on_settings_clicked)
        top_layout.addWidget(self.btn_settings)

        layout.addLayout(top_layout)

        if self._battery_strip is not None:
            self._battery_strip.setParent(self)
            layout.addWidget(self._battery_strip)

        # Нижняя зона: NotificationTicker
        layout.addStretch()

        self.lbl_ticker = QLabel(t("deck.interactive.ready"), self)
        self.lbl_ticker.setObjectName("DeckNotificationTicker")
        self.lbl_ticker.setFocusPolicy(Qt.NoFocus)
        self.lbl_ticker.setAlignment(Qt.AlignCenter)
        self.lbl_ticker.setStyleSheet(
            f"background-color: {SURFACE_2_CARD}; color: {TEXT_SECONDARY_MED}; border: 1px solid {BORDER_SURFACE_2}; "
            f"border-radius: {RADIUS_MD}px; padding: 6px; font-size: 11px;"
        )
        layout.addWidget(self.lbl_ticker)

        # Таймер сброса уведомлений (3 секунды)
        self._ticker_timer = QTimer(self)
        self._ticker_timer.setSingleShot(True)
        self._ticker_timer.setInterval(3000)
        self._ticker_timer.timeout.connect(self._reset_ticker)

    def _get_current_page_id(self) -> Optional[str]:
        """Получает идентификатор текущей страницы от родительской панели."""
        parent = self.parent()
        if parent is not None and hasattr(parent, "get_current_page_id") and callable(parent.get_current_page_id):
            return parent.get_current_page_id()
        return None

    def _on_settings_clicked(self) -> None:
        """
        Запуск окна конфигуратора DeckEditorWindow через EventBus.
        """
        page_id = self._get_current_page_id()
        try:
            from core.module_registry import get_settings_tab_factories, register_settings_tab_factory

            if "deck" not in get_settings_tab_factories():
                from modules.deck.editor.settings_tab import DeckSettingsTab

                register_settings_tab_factory("deck", lambda: DeckSettingsTab())
        except Exception as exc:
            logger.debug("Failed to register deck settings tab factory: %s", exc)
        context = {"page_id": page_id} if page_id is not None else {}
        bus.open_settings_requested.emit("deck", context)
        self.show_notification(t("deck.interactive.opening_editor"))

    def _subscribe_eventbus(self) -> None:
        if not self._eventbus_connected:
            bus.sensors_updated.connect(self._on_sensors_updated)
            bus.deck_notification.connect(self.show_notification)
            self._eventbus_connected = True

    def _unsubscribe_eventbus(self) -> None:
        if self._eventbus_connected:
            try:
                bus.sensors_updated.disconnect(self._on_sensors_updated)
            except Exception:
                pass
            try:
                bus.deck_notification.disconnect(self.show_notification)
            except Exception:
                pass
            self._eventbus_connected = False

    def _on_sensors_updated(self, data: dict) -> None:
        cpu_temp = data.get("cpu_temp")
        gpu_temp = data.get("gpu_temp")

        if cpu_temp is not None:
            self._last_cpu_temp = float(cpu_temp)
            color = STATUS_DANGER if cpu_temp > 75 else (STATUS_WARNING if cpu_temp > 65 else STATUS_SUCCESS_ALT)
            self.lbl_cpu.setText(t("deck.interactive.cpu_temp", temp=f"{cpu_temp:.0f}"))
            self.lbl_cpu.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")

        if gpu_temp is not None:
            self._last_gpu_temp = float(gpu_temp)
            color = STATUS_DANGER if gpu_temp > 75 else (STATUS_WARNING if gpu_temp > 65 else STATUS_SUCCESS_ALT)
            self.lbl_gpu.setText(t("deck.interactive.gpu_temp", temp=f"{gpu_temp:.0f}"))
            self.lbl_gpu.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")

    def show_notification(self, message: str) -> None:
        self.lbl_ticker.setText(message)
        self.lbl_ticker.setStyleSheet(
            f"background-color: {SURFACE_3_HOVER}; color: {ACCENT_CYAN}; border: 1px solid {ACCENT_CYAN}; "
            f"border-radius: {RADIUS_MD}px; padding: 6px; font-size: 11px; font-weight: 600;"
        )
        self._ticker_timer.start()

    def _reset_ticker(self) -> None:
        self.lbl_ticker.setText(t("deck.interactive.ready"))
        self.lbl_ticker.setStyleSheet(
            f"background-color: {SURFACE_2_CARD}; color: {TEXT_SECONDARY_MED}; border: 1px solid {BORDER_SURFACE_2}; "
            f"border-radius: {RADIUS_MD}px; padding: 6px; font-size: 11px;"
        )

    def retranslate_ui(self) -> None:
        """Обновление тикера и меток датчиков при смене языка."""
        if not self._ticker_timer.isActive():
            self.lbl_ticker.setText(t("deck.interactive.ready"))
        cpu_str = f"{self._last_cpu_temp:.0f}" if self._last_cpu_temp is not None else "--"
        gpu_str = f"{self._last_gpu_temp:.0f}" if self._last_gpu_temp is not None else "--"
        self.lbl_cpu.setText(t("deck.interactive.cpu_temp", temp=cpu_str))
        self.lbl_gpu.setText(t("deck.interactive.gpu_temp", temp=gpu_str))

    def cleanup(self) -> None:
        """Очистка таймеров и отписка от EventBus."""
        self._unsubscribe_eventbus()
        if self._battery_strip is not None and hasattr(self._battery_strip, "cleanup"):
            try:
                self._battery_strip.cleanup()
            except Exception:
                pass
        if hasattr(self, "_ticker_timer") and self._ticker_timer.isActive():
            self._ticker_timer.stop()
