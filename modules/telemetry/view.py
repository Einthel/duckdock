"""
Двухуровневый аппаратный NOC-дашборд 944x600 (SensorsView).
Прямой сбор телеметрии через LibreHardwareMonitorLib (Ring 0 / UAC) с изоляцией в QThread.

Архитектура UI:
- Header Bar (36px): TelemetryHeaderBar (Ring 0, UAC, Uptime, Stream).
- Верхний ярус (Hero Cards): CpuMasterCard, GpuMasterCard.
- Нижний ярус (NOC Grid): RamCard, NetworkCard, StorageCard, ChassisCard.
- Инвариант Stealth Focus: Строгий Qt.NoFocus на всех элементах.
"""
from typing import Optional

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from core.config_schema import TelemetryCardConfig, TelemetryConfig, load_config
from core.event_bus import bus
from core.i18n import t
from core.theme import (
    ACCENT_CYAN,
    ACCENT_PURPLE,
    BORDER_SURFACE_1,
    BORDER_SURFACE_2,
    FONT_FAMILY_MONO,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SM,
    STATUS_INFO,
    STATUS_SUCCESS,
    STATUS_SUCCESS_ALT,
    STATUS_WARNING_ALT,
    SURFACE_0_CANVAS,
    SURFACE_1_PANEL,
    SURFACE_2_CARD,
    TEXT_MUTED_SUBTLE,
    TEXT_PRIMARY_HIGH,
    TEXT_SECONDARY_MED,
)
from core.ui_base import TouchModuleView
from modules.telemetry.history import TelemetryHistory
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.widgets.chassis_card import ChassisCard
from modules.telemetry.widgets.cpu_card import CpuMasterCard
from modules.telemetry.widgets.formatters import (
    _format_net_speed,
    _format_temp,
    _format_uptime,
    _temp_color_hex,
)
from modules.telemetry.widgets.gpu_card import GpuMasterCard
from modules.telemetry.widgets.header_bar import TelemetryHeaderBar
from modules.telemetry.widgets.network_card import NetworkCard
from modules.telemetry.widgets.ram_card import RamCard
from modules.telemetry.widgets.storage_card import StorageCard
from modules.telemetry.worker import TelemetryWorker


SENSORS_QSS = f"""
QWidget#sensors_view_root {{
    background-color: {SURFACE_0_CANVAS};
}}

/* Header Bar */
QFrame.noc-header-bar {{
    background-color: {SURFACE_1_PANEL};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: {RADIUS_MD}px;
    padding: 0px 12px;
}}

QLabel.header-title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.5px;
}}

QLabel.header-badge {{
    font-size: 11px;
    font-weight: 600;
    border-radius: 4px;
    padding: 2px 6px;
}}

QLabel.badge-lhm-active {{
    color: {STATUS_SUCCESS};
    background-color: rgba(34, 197, 94, 0.15);
    border: 1px solid rgba(34, 197, 94, 0.35);
}}

QLabel.badge-lhm-fallback {{
    color: {STATUS_WARNING_ALT};
    background-color: rgba(245, 158, 11, 0.15);
    border: 1px solid rgba(245, 158, 11, 0.35);
}}

QLabel.badge-uac-admin {{
    color: {STATUS_INFO};
    background-color: rgba(56, 189, 248, 0.15);
    border: 1px solid rgba(56, 189, 248, 0.35);
}}

QLabel.badge-uac-user {{
    color: {TEXT_SECONDARY_MED};
    background-color: rgba(148, 163, 184, 0.12);
    border: 1px solid rgba(148, 163, 184, 0.25);
}}

QLabel.header-uptime {{
    color: {TEXT_SECONDARY_MED};
    font-size: 11px;
    font-family: {FONT_FAMILY_MONO};
    font-weight: 600;
}}

/* Hero Cards */
QFrame.hero-card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_2};
    border-radius: {RADIUS_LG}px;
}}

QLabel.hero-tag {{
    color: {ACCENT_CYAN};
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}}

QLabel.hero-title {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 12px;
    font-weight: 600;
}}

QLabel.hero-temp-large {{
    color: {ACCENT_CYAN};
    font-size: 34px;
    font-weight: 900;
    font-family: {FONT_FAMILY_MONO};
}}

QLabel.hero-temp-sub {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}}

QLabel.hero-chip-key {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
}}

QLabel.hero-chip-val {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 12px;
    font-weight: 700;
    font-family: {FONT_FAMILY_MONO};
}}

/* Lower NOC Cards */
QFrame.noc-card {{
    background-color: {SURFACE_2_CARD};
    border: 1px solid {BORDER_SURFACE_1};
    border-radius: {RADIUS_LG}px;
}}

QLabel.noc-card-title {{
    color: {TEXT_SECONDARY_MED};
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

QLabel.noc-card-val-big {{
    color: {TEXT_PRIMARY_HIGH};
    font-size: 18px;
    font-weight: 800;
    font-family: {FONT_FAMILY_MONO};
}}

QLabel.noc-card-subtext {{
    color: {TEXT_MUTED_SUBTLE};
    font-size: 11px;
    font-weight: 500;
}}

/* Progress Bars */
QProgressBar.noc-progress {{
    background-color: {BORDER_SURFACE_1};
    border: none;
    border-radius: 3px;
    height: {RADIUS_SM}px;
    text-align: center;
}}

QProgressBar.noc-progress::chunk {{
    background-color: {ACCENT_CYAN};
    border-radius: 3px;
}}

QProgressBar.noc-progress-gpu::chunk {{
    background-color: {ACCENT_PURPLE};
    border-radius: 3px;
}}

QProgressBar.noc-progress-ram::chunk {{
    background-color: {STATUS_SUCCESS_ALT};
    border-radius: 3px;
}}
"""


class SensorsView(TouchModuleView):
    """
    Главный виджет дашборда аппаратной телеметрии NOC DuckDock (944x600).
    Полностью автономен, не зависит от сторонних GUI и рендерится на iGPU.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        worker: Optional[TelemetryWorker] = None,
        history: Optional[TelemetryHistory] = None,
        auto_start: bool = True,
        peripherals_widget: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setObjectName("sensors_view_root")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._history = history or TelemetryHistory(maxlen=60)
        self._worker = worker
        self._owns_worker = False
        self._auto_start = auto_start
        self._peripherals_widget = peripherals_widget
        if self._peripherals_widget is None:
            from core.module_registry import create_extension_widget

            self._peripherals_widget = create_extension_widget("telemetry.peripherals_panel", self)
        self._last_snapshot: Optional[TelemetrySnapshot] = None
        try:
            self._telemetry_config = load_config().telemetry
        except Exception:
            self._telemetry_config = TelemetryConfig()
        self._cards_by_id: dict[str, QFrame] = {}

        self.setStyleSheet(SENSORS_QSS)
        self._init_ui()
        self.apply_telemetry_config(self._telemetry_config.model_dump())

        if self._worker is not None:
            self._worker.snapshot_ready.connect(self.update_snapshot)
            self._worker.set_interval(self._telemetry_config.poll_interval_ms)

        bus.sensors_updated.connect(self._on_bus_sensors_updated)
        bus.telemetry_config_updated.connect(self._on_telemetry_config_updated)

    def start_worker(self) -> None:
        """Запуск фонового потока телеметрии."""
        if self._worker is None:
            self._worker = TelemetryWorker(interval_ms=1000, parent=self)
            self._owns_worker = True
            self._worker.snapshot_ready.connect(self.update_snapshot)
        if not self._worker.isRunning():
            self._worker.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._auto_start:
            self.start_worker()

    @property
    def history(self) -> TelemetryHistory:
        """Менеджер истории телеметрии."""
        return self._history

    @property
    def worker(self) -> Optional[TelemetryWorker]:
        """Рабочий поток сбора телеметрии."""
        return self._worker

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        # 1. Header Bar (36px)
        self.header_bar = TelemetryHeaderBar(self)
        root_layout.addWidget(self.header_bar)

        # 2. Верхний ярус (Hero Cards: CPU Master & GPU Master)
        self._hero_layout = QHBoxLayout()
        self._hero_layout.setSpacing(8)

        self.cpu_card = CpuMasterCard(self)
        self.gpu_card = GpuMasterCard(self)

        self._hero_layout.addWidget(self.cpu_card, 1)
        self._hero_layout.addWidget(self.gpu_card, 1)
        root_layout.addLayout(self._hero_layout, 11)

        # 3. Нижний ярус (NOC Grid: RAM, Network & Ping, NVMe, Chassis & Motherboard)
        self._grid_layout = QHBoxLayout()
        self._grid_layout.setSpacing(8)

        self.ram_card = RamCard(self)
        self.net_card = NetworkCard(self)
        self.storage_card = StorageCard(self)
        self.chassis_card = ChassisCard(self)

        self._grid_layout.addWidget(self.ram_card, 1)
        self._grid_layout.addWidget(self.net_card, 1)
        self._grid_layout.addWidget(self.storage_card, 1)
        self._grid_layout.addWidget(self.chassis_card, 1)
        root_layout.addLayout(self._grid_layout, 9)

        self._cards_by_id = {
            "cpu": self.cpu_card,
            "gpu": self.gpu_card,
            "ram": self.ram_card,
            "network": self.net_card,
            "nvme": self.storage_card,
            "chassis": self.chassis_card,
        }

        if self._peripherals_widget is not None:
            self._peripherals_widget.setParent(self)
            root_layout.addWidget(self._peripherals_widget)

        self._bind_widget_aliases()
        self.retranslate_ui()

    def _bind_widget_aliases(self) -> None:
        """Псевдонимы виджетов карточек для обратной совместимости с тестами и внешним кодом."""
        # Header
        self.lbl_lhm_status = self.header_bar.lbl_lhm_status
        self.lbl_uac_status = self.header_bar.lbl_uac_status
        self.lbl_uptime = self.header_bar.lbl_uptime
        self.lbl_stream = self.header_bar.lbl_stream
        # CPU
        self.lbl_cpu_tag = self.cpu_card.lbl_cpu_tag
        self.lbl_cpu_name = self.cpu_card.lbl_cpu_name
        self.lbl_cpu_power_badge = self.cpu_card.lbl_cpu_power_badge
        self.lbl_cpu_temp = self.cpu_card.lbl_cpu_temp
        self.lbl_cpu_t_sub = self.cpu_card.lbl_cpu_t_sub
        self.bar_cpu_load = self.cpu_card.bar_cpu_load
        self.lbl_k_cpu_load = self.cpu_card.lbl_k_cpu_load
        self.val_cpu_load = self.cpu_card.val_cpu_load
        self.lbl_k_cpu_clock = self.cpu_card.lbl_k_cpu_clock
        self.val_cpu_clock = self.cpu_card.val_cpu_clock
        self.lbl_k_cpu_fan = self.cpu_card.lbl_k_cpu_fan
        self.val_cpu_fan = self.cpu_card.val_cpu_fan
        self.lbl_k_cpu_pump = self.cpu_card.lbl_k_cpu_pump
        self.val_cpu_pump = self.cpu_card.val_cpu_pump
        self.spark_cpu = self.cpu_card.spark_cpu
        # GPU
        self.lbl_gpu_tag = self.gpu_card.lbl_gpu_tag
        self.lbl_gpu_name = self.gpu_card.lbl_gpu_name
        self.lbl_gpu_power_badge = self.gpu_card.lbl_gpu_power_badge
        self.lbl_gpu_temp = self.gpu_card.lbl_gpu_temp
        self.lbl_gpu_hotspot = self.gpu_card.lbl_gpu_hotspot
        self.bar_gpu_vram = self.gpu_card.bar_gpu_vram
        self.lbl_k_gpu_load = self.gpu_card.lbl_k_gpu_load
        self.val_gpu_load = self.gpu_card.val_gpu_load
        self.lbl_k_gpu_vram = self.gpu_card.lbl_k_gpu_vram
        self.val_gpu_vram = self.gpu_card.val_gpu_vram
        self.lbl_k_gpu_fan = self.gpu_card.lbl_k_gpu_fan
        self.val_gpu_fan = self.gpu_card.val_gpu_fan
        self.lbl_k_gpu_power = self.gpu_card.lbl_k_gpu_power
        self.val_gpu_power = self.gpu_card.val_gpu_power
        self.spark_gpu = self.gpu_card.spark_gpu
        # RAM
        self.lbl_ram_title = self.ram_card.lbl_ram_title
        self.lbl_ram_pct = self.ram_card.lbl_ram_pct
        self.val_ram_gb = self.ram_card.val_ram_gb
        self.bar_ram = self.ram_card.bar_ram
        self.spark_ram = self.ram_card.spark_ram
        self.lbl_ram_sub = self.ram_card.lbl_ram_sub
        # Network
        self.lbl_net_title = self.net_card.lbl_net_title
        self.lbl_net_ping = self.net_card.lbl_net_ping
        self.val_net_rx = self.net_card.val_net_rx
        self.val_net_tx = self.net_card.val_net_tx
        self.spark_net = self.net_card.spark_net
        self.lbl_net_sub = self.net_card.lbl_net_sub
        # Storage
        self.lbl_storage_title = self.storage_card.lbl_storage_title
        self.lbl_storage_temp = self.storage_card.lbl_storage_temp
        self.val_storage_name = self.storage_card.val_storage_name
        self.lbl_storage_act_key = self.storage_card.lbl_storage_act_key
        self.val_storage_act = self.storage_card.val_storage_act
        self.bar_storage = self.storage_card.bar_storage
        self.spark_storage = self.storage_card.spark_storage
        self.lbl_storage_sub = self.storage_card.lbl_storage_sub
        # Chassis
        self.lbl_chassis_title = self.chassis_card.lbl_chassis_title
        self.lbl_vrm_temp = self.chassis_card.lbl_vrm_temp
        self.val_chassis_fans = self.chassis_card.val_chassis_fans
        self.val_chassis_subfans = self.chassis_card.val_chassis_subfans
        self.lbl_cooling_status = self.chassis_card.lbl_cooling_status
        self.lbl_chassis_sub = self.chassis_card.lbl_chassis_sub

    @Slot(object)
    def update_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        """
        Основной метод обновления UI по снимку TelemetrySnapshot.
        Выполняется в GUI-потоке PySide6 через Qt сигнал-слот.
        """
        if not isinstance(snapshot, TelemetrySnapshot):
            return

        self._last_snapshot = snapshot
        self._history.add_snapshot(snapshot)

        unit = self._telemetry_config.temp_unit
        card_map = {c.id: c for c in self._telemetry_config.cards}
        cpu_cfg = card_map.get("cpu")
        gpu_cfg = card_map.get("gpu")
        nvme_cfg = card_map.get("nvme")

        self.header_bar.update_snapshot(snapshot)
        self.cpu_card.update_snapshot(
            snapshot,
            unit=unit,
            warn_temp=cpu_cfg.warn_temp if cpu_cfg else None,
            crit_temp=cpu_cfg.crit_temp if cpu_cfg else None,
        )
        self.gpu_card.update_snapshot(
            snapshot,
            unit=unit,
            warn_temp=gpu_cfg.warn_temp if gpu_cfg else None,
            crit_temp=gpu_cfg.crit_temp if gpu_cfg else None,
        )
        self.ram_card.update_snapshot(snapshot)
        self.net_card.update_snapshot(snapshot)
        self.storage_card.update_snapshot(
            snapshot,
            unit=unit,
            warn_temp=nvme_cfg.warn_temp if nvme_cfg else None,
            crit_temp=nvme_cfg.crit_temp if nvme_cfg else None,
        )
        self.chassis_card.update_snapshot(snapshot)

    @Slot(dict)
    def _on_bus_sensors_updated(self, data: dict) -> None:
        """Слот приёма данных из шины EventBus (словарь)."""
        if not isinstance(data, dict):
            return
        snapshot = TelemetrySnapshot.from_dict(data)
        self.update_snapshot(snapshot)

    def refresh_sensors(self) -> None:
        """Метод ручного обновления (для обратной совместимости со старым интерфейсом AIDA64)."""
        if self._worker and self._worker.last_snapshot:
            self.update_snapshot(self._worker.last_snapshot)

    def retranslate_ui(self) -> None:
        """Обновление локализованных надписей дашборда телеметрии без прерывания воркера."""
        has_snapshot = getattr(self, "_last_snapshot", None) is not None
        poll_ms = self._telemetry_config.poll_interval_ms if hasattr(self, "_telemetry_config") else 1000
        self.header_bar.retranslate_ui(has_snapshot=has_snapshot, poll_interval_ms=poll_ms)
        self.cpu_card.retranslate_ui(has_snapshot=has_snapshot)
        self.gpu_card.retranslate_ui(has_snapshot=has_snapshot)
        self.ram_card.retranslate_ui(has_snapshot=has_snapshot)
        self.net_card.retranslate_ui(has_snapshot=has_snapshot)
        self.storage_card.retranslate_ui(has_snapshot=has_snapshot)
        self.chassis_card.retranslate_ui(has_snapshot=has_snapshot)

        if has_snapshot:
            self.update_snapshot(self._last_snapshot)

    @Slot(dict)
    def _on_telemetry_config_updated(self, payload: dict) -> None:
        """Слот горячего применения TelemetryConfig из центра настроек."""
        if isinstance(payload, dict):
            self.apply_telemetry_config(payload)

    def apply_telemetry_config(self, payload: dict) -> None:
        """
        Перестраивает макет карточек (noc_2_4 / compact_6 / hero_only), порядок и видимость
        без пересоздания виджетов, а также применяет интервал, единицы °C/°F и пороги.
        """
        cfg = TelemetryConfig.model_validate(payload)
        self._telemetry_config = cfg

        if self._worker is not None:
            self._worker.set_interval(cfg.poll_interval_ms)

        if hasattr(self, "lbl_stream"):
            self.lbl_stream.setText(t("telemetry.header.stream", interval=cfg.poll_interval_ms))

        for layout in (self._hero_layout, self._grid_layout):
            while layout.count():
                layout.takeAt(0)

        ordered_cards: list[TelemetryCardConfig] = sorted(cfg.cards, key=lambda c: c.order)
        visible_ids: list[str] = []

        for card_cfg in ordered_cards:
            widget = self._cards_by_id.get(card_cfg.id)
            if widget is None:
                continue
            if card_cfg.accent_color:
                widget.setStyleSheet(f"border-color: {card_cfg.accent_color};")
            else:
                widget.setStyleSheet("")

            if cfg.preset == "hero_only" and card_cfg.id not in ("cpu", "gpu"):
                widget.setVisible(False)
                continue

            widget.setVisible(card_cfg.visible)
            if card_cfg.visible:
                visible_ids.append(card_cfg.id)

        if cfg.preset == "hero_only":
            for cid in visible_ids:
                self._hero_layout.addWidget(self._cards_by_id[cid], 1)
        elif cfg.preset == "compact_6":
            split = max(1, (len(visible_ids) + 1) // 2)
            for cid in visible_ids[:split]:
                self._hero_layout.addWidget(self._cards_by_id[cid], 1)
            for cid in visible_ids[split:]:
                self._grid_layout.addWidget(self._cards_by_id[cid], 1)
        else:
            hero_ids = [cid for cid in visible_ids if cid in ("cpu", "gpu")]
            if not hero_ids:
                hero_ids = visible_ids[:2]
            grid_ids = [cid for cid in visible_ids if cid not in hero_ids]
            for cid in hero_ids:
                self._hero_layout.addWidget(self._cards_by_id[cid], 1)
            for cid in grid_ids:
                self._grid_layout.addWidget(self._cards_by_id[cid], 1)

        if self._last_snapshot is not None:
            self.update_snapshot(self._last_snapshot)

    def cleanup(self) -> None:
        """Безопасная остановка фонового сборщика при закрытии приложения."""
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            try:
                bus.sensors_updated.disconnect(self._on_bus_sensors_updated)
            except Exception:
                pass
            try:
                bus.telemetry_config_updated.disconnect(self._on_telemetry_config_updated)
            except Exception:
                pass
        if self._peripherals_widget is not None and hasattr(self._peripherals_widget, "cleanup"):
            try:
                self._peripherals_widget.cleanup()
            except Exception:
                pass
        if self._owns_worker and self._worker is not None:
            try:
                self._worker.stop(timeout_ms=1000)
            except Exception:
                pass
            self._worker = None
        super().cleanup()

    def close(self):
        self.cleanup()
        return super().close()

    def closeEvent(self, event) -> None:
        self.cleanup()
        super().closeEvent(event)


__all__ = [
    "SENSORS_QSS",
    "SensorsView",
    "TelemetryHeaderBar",
    "CpuMasterCard",
    "GpuMasterCard",
    "RamCard",
    "NetworkCard",
    "StorageCard",
    "ChassisCard",
    "_format_uptime",
    "_format_net_speed",
    "_temp_color_hex",
    "_format_temp",
]
