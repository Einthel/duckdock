"""
Двухуровневый аппаратный NOC-дашборд 944x600 (SensorsView).
Прямой сбор телеметрии через LibreHardwareMonitorLib (Ring 0 / UAC) с изоляцией в QThread.

Архитектура UI:
- Header Bar (36px): Индикатор Ring 0, UAC статус, системный Uptime.
- Верхний ярус (Hero Cards 2x ~250px):
    * CPU Master: Температура Tctl/Tdie, Load %, Clock GHz, Power W, Fan/Pump RPM, 60s Sparkline.
    * GPU Master: Температура dGPU + Hotspot, Load %, VRAM Bar, Power W, Fan RPM, 60s Sparkline.
- Нижний ярус (NOC Grid 4x ~220px):
    * RAM DDR5: Занято/Всего ГБ, прогресс-бар, мини-спарклайн нагрузки.
    * Network & Ping: Download/Upload MB/s, задержка DNS Ping (мс), мини-спарклайн.
    * NVMe Storage: Температура накопителя, % активности, статус.
    * Chassis & Motherboard: Обороты корпусных вентиляторов, VRM темп, статус охлаждения.
- Инвариант Stealth Focus: Строгий Qt.NoFocus на всех элементах.
"""
from typing import Optional

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QFrame,
    QProgressBar,
)

from core.event_bus import bus
from core.i18n import t
from core.ui_base import TouchModuleView
from core.config_schema import TelemetryCardConfig, TelemetryConfig, load_config
from modules.telemetry.history import TelemetryHistory
from modules.telemetry.models import TelemetrySnapshot
from modules.telemetry.worker import TelemetryWorker
from core.widgets.sparkline import SparklineWidget


# ==============================================================================
# Таблица стилей QSS для NOC-дашборда
# ==============================================================================

SENSORS_QSS = """
QWidget#sensors_view_root {
    background-color: #0b0e17;
}

/* Header Bar */
QFrame.noc-header-bar {
    background-color: #111625;
    border: 1px solid #1e2638;
    border-radius: 8px;
    padding: 0px 12px;
}

QLabel.header-title {
    color: #f8fafc;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.5px;
}

QLabel.header-badge {
    font-size: 11px;
    font-weight: 600;
    border-radius: 4px;
    padding: 2px 6px;
}

QLabel.badge-lhm-active {
    color: #4ade80;
    background-color: rgba(34, 197, 94, 0.15);
    border: 1px solid rgba(34, 197, 94, 0.35);
}

QLabel.badge-lhm-fallback {
    color: #fbbf24;
    background-color: rgba(245, 158, 11, 0.15);
    border: 1px solid rgba(245, 158, 11, 0.35);
}

QLabel.badge-uac-admin {
    color: #38bdf8;
    background-color: rgba(56, 189, 248, 0.15);
    border: 1px solid rgba(56, 189, 248, 0.35);
}

QLabel.badge-uac-user {
    color: #94a3b8;
    background-color: rgba(148, 163, 184, 0.12);
    border: 1px solid rgba(148, 163, 184, 0.25);
}

QLabel.header-uptime {
    color: #94a3b8;
    font-size: 11px;
    font-family: "Consolas", "Roboto Mono", monospace;
    font-weight: 600;
}

/* Hero Cards */
QFrame.hero-card {
    background-color: #131826;
    border: 1px solid #1f293d;
    border-radius: 10px;
}

QLabel.hero-tag {
    color: #38bdf8;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 0.8px;
    text-transform: uppercase;
}

QLabel.hero-title {
    color: #cbd5e1;
    font-size: 12px;
    font-weight: 600;
}

QLabel.hero-temp-large {
    color: #38bdf8;
    font-size: 34px;
    font-weight: 900;
    font-family: "Consolas", "Segoe UI", sans-serif;
}

QLabel.hero-temp-sub {
    color: #64748b;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}

QLabel.hero-chip-key {
    color: #64748b;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
}

QLabel.hero-chip-val {
    color: #f1f5f9;
    font-size: 12px;
    font-weight: 700;
    font-family: "Consolas", "Roboto Mono", monospace;
}

/* Lower NOC Cards */
QFrame.noc-card {
    background-color: #121724;
    border: 1px solid #1e2638;
    border-radius: 8px;
}

QLabel.noc-card-title {
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

QLabel.noc-card-val-big {
    color: #f8fafc;
    font-size: 18px;
    font-weight: 800;
    font-family: "Consolas", "Segoe UI", monospace;
}

QLabel.noc-card-subtext {
    color: #64748b;
    font-size: 11px;
    font-weight: 500;
}

/* Progress Bars */
QProgressBar.noc-progress {
    background-color: #1e2638;
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
}

QProgressBar.noc-progress::chunk {
    background-color: #38bdf8;
    border-radius: 3px;
}

QProgressBar.noc-progress-gpu::chunk {
    background-color: #a855f7;
    border-radius: 3px;
}

QProgressBar.noc-progress-ram::chunk {
    background-color: #10b981;
    border-radius: 3px;
}
"""


def _format_uptime(seconds: int) -> str:
    """Форматирует секунды аптайма в читаемый вид (Xd Xh Xm Xs / Хд Хч Хм Хс)."""
    if seconds <= 0:
        return t("telemetry.labels.uptime_seconds", seconds="0")
    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    parts = []
    if days > 0:
        parts.append(t("telemetry.labels.uptime_days", days=days))
    if hours > 0 or days > 0:
        parts.append(t("telemetry.labels.uptime_hours", hours=f"{hours:02d}"))
    if minutes > 0 or hours > 0 or days > 0:
        parts.append(t("telemetry.labels.uptime_minutes", minutes=f"{minutes:02d}"))
    parts.append(t("telemetry.labels.uptime_seconds", seconds=f"{secs:02d}"))
    return " ".join(parts)


def _format_net_speed(kbps: float) -> str:
    """Форматирует скорость сети в КБ/с или МБ/с (KB/s / MB/s)."""
    if kbps >= 1024.0:
        return t("telemetry.labels.speed_mbs", speed=f"{kbps / 1024.0:.1f}")
    return t("telemetry.labels.speed_kbs", speed=f"{kbps:.0f}")


def _temp_color_hex(
    temp: float,
    warn_temp: Optional[int] = None,
    crit_temp: Optional[int] = None,
) -> str:
    """Возвращает HEX-цвет по температуре (<warn Cyan, warn..crit Amber, >=crit Crimson)."""
    crit = float(crit_temp) if crit_temp is not None else 80.0
    warn = float(warn_temp) if warn_temp is not None else 60.0
    if temp >= crit:
        return "#ef4444"
    if temp >= warn:
        return "#f59e0b"
    return "#38bdf8"


def _format_temp(temp_c: float, unit: str = "C", decimals: int = 1) -> str:
    """Форматирует температуру в °C или °F."""
    if unit == "F":
        val = temp_c * 9.0 / 5.0 + 32.0
        return f"{val:.{decimals}f}°F"
    return f"{temp_c:.{decimals}f}°C"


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

        # Инвариант Stealth Focus: окно и все дочерние виджеты не отбирают системный фокус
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

        # Подключение к переданному рабочему потоку
        if self._worker is not None:
            self._worker.snapshot_ready.connect(self.update_snapshot)
            self._worker.set_interval(self._telemetry_config.poll_interval_ms)

        # Подписка на общую шину событий (для внешних эмиттеров и обратной совместимости)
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

    # --------------------------------------------------------------------------
    # Инициализация интерфейса
    # --------------------------------------------------------------------------

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        # 1. Header Bar (36px)
        header_bar = self._create_header_bar()
        root_layout.addWidget(header_bar)

        # 2. Верхний ярус (Hero Cards: CPU Master & GPU Master)
        self._hero_layout = QHBoxLayout()
        self._hero_layout.setSpacing(8)

        self.cpu_card = self._create_cpu_hero_card()
        self.gpu_card = self._create_gpu_hero_card()

        self._hero_layout.addWidget(self.cpu_card, 1)
        self._hero_layout.addWidget(self.gpu_card, 1)
        root_layout.addLayout(self._hero_layout, 11)

        # 3. Нижний ярус (NOC Grid: RAM, Network & Ping, NVMe, Chassis & Motherboard)
        self._grid_layout = QHBoxLayout()
        self._grid_layout.setSpacing(8)

        self.ram_card = self._create_ram_card()
        self.net_card = self._create_network_card()
        self.storage_card = self._create_storage_card()
        self.chassis_card = self._create_chassis_card()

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

        self.retranslate_ui()

    # --------------------------------------------------------------------------
    # 1. Header Bar (36px)
    # --------------------------------------------------------------------------

    def _create_header_bar(self) -> QFrame:
        frame = QFrame(self)
        frame.setFixedHeight(36)
        frame.setProperty("class", "noc-header-bar")
        frame.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QHBoxLayout(frame)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(10)

        # LHM статус
        self.lbl_lhm_status = QLabel(t("telemetry.header.lhm_active"), frame)
        self.lbl_lhm_status.setProperty("class", "header-badge badge-lhm-active")
        self.lbl_lhm_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_lhm_status)

        # UAC статус
        self.lbl_uac_status = QLabel(t("telemetry.header.uac_admin"), frame)
        self.lbl_uac_status.setProperty("class", "header-badge badge-uac-admin")
        self.lbl_uac_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_uac_status)

        # Разделитель
        layout.addStretch()

        # Системный аптайм
        self.lbl_uptime = QLabel(t("telemetry.header.uptime", uptime="--"), frame)
        self.lbl_uptime.setProperty("class", "header-uptime")
        self.lbl_uptime.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_uptime)

        # Индикатор NOC Stream
        self.lbl_stream = QLabel(t("telemetry.header.stream", interval=1000), frame)
        self.lbl_stream.setProperty("class", "header-uptime")
        self.lbl_stream.setStyleSheet("color: #64748b;")
        self.lbl_stream.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_stream)

        return frame

    # --------------------------------------------------------------------------
    # 2. Hero Card: CPU Master
    # --------------------------------------------------------------------------

    def _create_cpu_hero_card(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("class", "hero-card")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        # Верхняя плашка: Tag + Название процессора + Ватты
        top_row = QHBoxLayout()
        self.lbl_cpu_tag = QLabel(t("telemetry.cards.cpu_master"), card)
        self.lbl_cpu_tag.setProperty("class", "hero-tag")
        self.lbl_cpu_tag.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_cpu_tag)

        self.lbl_cpu_name = QLabel("AMD Ryzen 7 7700", card)
        self.lbl_cpu_name.setProperty("class", "hero-title")
        self.lbl_cpu_name.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_cpu_name)
        top_row.addStretch()

        self.lbl_cpu_power_badge = QLabel(f"-- {t('telemetry.labels.unit_w')}", card)
        self.lbl_cpu_power_badge.setStyleSheet(
            "color: #f59e0b; font-weight: 700; font-size: 11px; font-family: monospace;"
        )
        self.lbl_cpu_power_badge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_cpu_power_badge)
        layout.addLayout(top_row)

        # Средний блок метрик: Крупная температура + чипы
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        # Левая колонка среднего блока: Температура и Load Bar
        temp_col = QVBoxLayout()
        temp_col.setSpacing(2)

        self.lbl_cpu_temp = QLabel("--.-°C", card)
        self.lbl_cpu_temp.setProperty("class", "hero-temp-large")
        self.lbl_cpu_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_cpu_temp)

        self.lbl_cpu_t_sub = QLabel(t("telemetry.labels.tctl_tdie"), card)
        self.lbl_cpu_t_sub.setProperty("class", "hero-temp-sub")
        self.lbl_cpu_t_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_cpu_t_sub)

        # Load Bar
        self.bar_cpu_load = QProgressBar(card)
        self.bar_cpu_load.setProperty("class", "noc-progress")
        self.bar_cpu_load.setRange(0, 100)
        self.bar_cpu_load.setValue(0)
        self.bar_cpu_load.setTextVisible(False)
        self.bar_cpu_load.setFixedHeight(6)
        self.bar_cpu_load.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.bar_cpu_load)

        mid_row.addLayout(temp_col, 5)

        # Правая колонка: Сетка чипов (Load, Clock, Cooler, Pump)
        chips_grid = QGridLayout()
        chips_grid.setHorizontalSpacing(10)
        chips_grid.setVerticalSpacing(4)

        # 1. Load %
        self.lbl_k_cpu_load = QLabel(t("telemetry.labels.load"), card)
        self.lbl_k_cpu_load.setProperty("class", "hero-chip-key")
        self.val_cpu_load = QLabel("0.0%", card)
        self.val_cpu_load.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_load, 0, 0)
        chips_grid.addWidget(self.val_cpu_load, 0, 1)

        # 2. Clock
        self.lbl_k_cpu_clock = QLabel(t("telemetry.labels.clock"), card)
        self.lbl_k_cpu_clock.setProperty("class", "hero-chip-key")
        self.val_cpu_clock = QLabel(f"-- {t('telemetry.labels.unit_ghz')}", card)
        self.val_cpu_clock.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_clock, 0, 2)
        chips_grid.addWidget(self.val_cpu_clock, 0, 3)

        # 3. CPU Fan
        self.lbl_k_cpu_fan = QLabel(t("telemetry.labels.cooler"), card)
        self.lbl_k_cpu_fan.setProperty("class", "hero-chip-key")
        self.val_cpu_fan = QLabel(f"-- {t('telemetry.labels.unit_rpm')}", card)
        self.val_cpu_fan.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_fan, 1, 0)
        chips_grid.addWidget(self.val_cpu_fan, 1, 1)

        # 4. Pump
        self.lbl_k_cpu_pump = QLabel(t("telemetry.labels.pump"), card)
        self.lbl_k_cpu_pump.setProperty("class", "hero-chip-key")
        self.val_cpu_pump = QLabel(f"-- {t('telemetry.labels.unit_rpm')}", card)
        self.val_cpu_pump.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_cpu_pump, 1, 2)
        chips_grid.addWidget(self.val_cpu_pump, 1, 3)

        for w in (self.lbl_k_cpu_load, self.val_cpu_load, self.lbl_k_cpu_clock, self.val_cpu_clock, self.lbl_k_cpu_fan, self.val_cpu_fan, self.lbl_k_cpu_pump, self.val_cpu_pump):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        mid_row.addLayout(chips_grid, 6)
        layout.addLayout(mid_row)

        # Нижний блок: Живой 60-секундный Sparkline-график
        self.spark_cpu = SparklineWidget(
            parent=card,
            maxlen=60,
            min_val=30.0,
            max_val=90.0,
            warning_threshold=60.0,
            critical_threshold=80.0,
            line_width=2.0,
            fill_opacity=0.25,
            show_beacon=True,
            show_grid=True,
            auto_scale=False,
        )
        self.spark_cpu.setToolTip(t("telemetry.tooltips.sparkline"))
        self.spark_cpu.setMinimumHeight(64)
        layout.addWidget(self.spark_cpu)

        return card

    # --------------------------------------------------------------------------
    # 3. Hero Card: GPU Master
    # --------------------------------------------------------------------------

    def _create_gpu_hero_card(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("class", "hero-card")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        # Верхняя плашка
        top_row = QHBoxLayout()
        self.lbl_gpu_tag = QLabel(t("telemetry.cards.gpu_master"), card)
        self.lbl_gpu_tag.setProperty("class", "hero-tag")
        self.lbl_gpu_tag.setStyleSheet("color: #a855f7;")
        self.lbl_gpu_tag.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_gpu_tag)

        self.lbl_gpu_name = QLabel(t("telemetry.labels.discrete_gpu"), card)
        self.lbl_gpu_name.setProperty("class", "hero-title")
        self.lbl_gpu_name.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_gpu_name)
        top_row.addStretch()

        self.lbl_gpu_power_badge = QLabel(f"-- {t('telemetry.labels.unit_w')}", card)
        self.lbl_gpu_power_badge.setStyleSheet(
            "color: #f59e0b; font-weight: 700; font-size: 11px; font-family: monospace;"
        )
        self.lbl_gpu_power_badge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_row.addWidget(self.lbl_gpu_power_badge)
        layout.addLayout(top_row)

        # Средний блок
        mid_row = QHBoxLayout()
        mid_row.setSpacing(12)

        # Левая колонка: Крупная температура GPU + Hotspot
        temp_col = QVBoxLayout()
        temp_col.setSpacing(2)

        self.lbl_gpu_temp = QLabel("--.-°C", card)
        self.lbl_gpu_temp.setProperty("class", "hero-temp-large")
        self.lbl_gpu_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_gpu_temp)

        self.lbl_gpu_hotspot = QLabel(t("telemetry.labels.hotspot", temp="--.-"), card)
        self.lbl_gpu_hotspot.setProperty("class", "hero-temp-sub")
        self.lbl_gpu_hotspot.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.lbl_gpu_hotspot)

        # VRAM Bar
        self.bar_gpu_vram = QProgressBar(card)
        self.bar_gpu_vram.setProperty("class", "noc-progress noc-progress-gpu")
        self.bar_gpu_vram.setRange(0, 100)
        self.bar_gpu_vram.setValue(0)
        self.bar_gpu_vram.setTextVisible(False)
        self.bar_gpu_vram.setFixedHeight(6)
        self.bar_gpu_vram.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        temp_col.addWidget(self.bar_gpu_vram)

        mid_row.addLayout(temp_col, 5)

        # Правая колонка: Чипы (Load %, VRAM GB, Fan RPM, Power)
        chips_grid = QGridLayout()
        chips_grid.setHorizontalSpacing(10)
        chips_grid.setVerticalSpacing(4)

        self.lbl_k_gpu_load = QLabel(t("telemetry.labels.load"), card)
        self.lbl_k_gpu_load.setProperty("class", "hero-chip-key")
        self.val_gpu_load = QLabel("0.0%", card)
        self.val_gpu_load.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_load, 0, 0)
        chips_grid.addWidget(self.val_gpu_load, 0, 1)

        self.lbl_k_gpu_vram = QLabel(t("telemetry.labels.vram"), card)
        self.lbl_k_gpu_vram.setProperty("class", "hero-chip-key")
        self.val_gpu_vram = QLabel(f"-- / -- {t('telemetry.labels.unit_gb')}", card)
        self.val_gpu_vram.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_vram, 0, 2)
        chips_grid.addWidget(self.val_gpu_vram, 0, 3)

        self.lbl_k_gpu_fan = QLabel(t("telemetry.labels.cooler"), card)
        self.lbl_k_gpu_fan.setProperty("class", "hero-chip-key")
        self.val_gpu_fan = QLabel(f"-- {t('telemetry.labels.unit_rpm')}", card)
        self.val_gpu_fan.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_fan, 1, 0)
        chips_grid.addWidget(self.val_gpu_fan, 1, 1)

        self.lbl_k_gpu_power = QLabel(t("telemetry.labels.power"), card)
        self.lbl_k_gpu_power.setProperty("class", "hero-chip-key")
        self.val_gpu_power = QLabel(f"-- {t('telemetry.labels.unit_w')}", card)
        self.val_gpu_power.setProperty("class", "hero-chip-val")
        chips_grid.addWidget(self.lbl_k_gpu_power, 1, 2)
        chips_grid.addWidget(self.val_gpu_power, 1, 3)

        for w in (self.lbl_k_gpu_load, self.val_gpu_load, self.lbl_k_gpu_vram, self.val_gpu_vram, self.lbl_k_gpu_fan, self.val_gpu_fan, self.lbl_k_gpu_power, self.val_gpu_power):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        mid_row.addLayout(chips_grid, 6)
        layout.addLayout(mid_row)

        # Sparkline
        self.spark_gpu = SparklineWidget(
            parent=card,
            maxlen=60,
            min_val=30.0,
            max_val=90.0,
            warning_threshold=65.0,
            critical_threshold=82.0,
            line_width=2.0,
            fill_opacity=0.25,
            show_beacon=True,
            show_grid=True,
            auto_scale=False,
        )
        self.spark_gpu.setToolTip(t("telemetry.tooltips.sparkline"))
        self.spark_gpu.setMinimumHeight(64)
        layout.addWidget(self.spark_gpu)

        return card

    # --------------------------------------------------------------------------
    # 4. NOC Grid: RAM Card
    # --------------------------------------------------------------------------

    def _create_ram_card(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("class", "noc-card")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_ram_title = QLabel(t("telemetry.cards.ram"), card)
        self.lbl_ram_title.setProperty("class", "noc-card-title")
        self.lbl_ram_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_ram_title)
        t_row.addStretch()

        self.lbl_ram_pct = QLabel("0%", card)
        self.lbl_ram_pct.setStyleSheet("color: #10b981; font-weight: 700; font-size: 11px;")
        self.lbl_ram_pct.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_ram_pct)
        layout.addLayout(t_row)

        self.val_ram_gb = QLabel(f"-- / -- {t('telemetry.labels.unit_gb')}", card)
        self.val_ram_gb.setProperty("class", "noc-card-val-big")
        self.val_ram_gb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_ram_gb)

        self.bar_ram = QProgressBar(card)
        self.bar_ram.setProperty("class", "noc-progress noc-progress-ram")
        self.bar_ram.setRange(0, 100)
        self.bar_ram.setValue(0)
        self.bar_ram.setTextVisible(False)
        self.bar_ram.setFixedHeight(5)
        self.bar_ram.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.bar_ram)

        self.spark_ram = SparklineWidget(
            parent=card,
            maxlen=60,
            min_val=0.0,
            max_val=100.0,
            fixed_color="#10b981",
            line_width=1.5,
            fill_opacity=0.2,
            show_beacon=False,
            show_grid=False,
            auto_scale=False,
        )
        self.spark_ram.setMinimumHeight(38)
        layout.addWidget(self.spark_ram)

        self.lbl_ram_sub = QLabel(t("telemetry.labels.high_speed_channel"), card)
        self.lbl_ram_sub.setProperty("class", "noc-card-subtext")
        self.lbl_ram_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_ram_sub)

        return card

    # --------------------------------------------------------------------------
    # 5. NOC Grid: Network Traffic & Ping
    # --------------------------------------------------------------------------

    def _create_network_card(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("class", "noc-card")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_net_title = QLabel(t("telemetry.cards.network"), card)
        self.lbl_net_title.setProperty("class", "noc-card-title")
        self.lbl_net_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_net_title)
        t_row.addStretch()

        self.lbl_net_ping = QLabel(t("telemetry.labels.ping_ms", ping="--"), card)
        self.lbl_net_ping.setStyleSheet("color: #22c55e; font-weight: 700; font-size: 11px;")
        self.lbl_net_ping.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_net_ping)
        layout.addLayout(t_row)

        self.val_net_rx = QLabel(f"↓ {_format_net_speed(0.0)}", card)
        self.val_net_rx.setProperty("class", "noc-card-val-big")
        self.val_net_rx.setStyleSheet("color: #38bdf8;")
        self.val_net_rx.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_net_rx)

        self.val_net_tx = QLabel(f"↑ {_format_net_speed(0.0)}", card)
        self.val_net_tx.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 600; font-family: monospace;")
        self.val_net_tx.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_net_tx)

        self.spark_net = SparklineWidget(
            parent=card,
            maxlen=60,
            fixed_color="#38bdf8",
            line_width=1.5,
            fill_opacity=0.2,
            show_beacon=False,
            show_grid=False,
            auto_scale=True,
        )
        self.spark_net.setMinimumHeight(38)
        layout.addWidget(self.spark_net)

        self.lbl_net_sub = QLabel(t("telemetry.labels.dns_gateway"), card)
        self.lbl_net_sub.setProperty("class", "noc-card-subtext")
        self.lbl_net_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_net_sub)

        return card

    # --------------------------------------------------------------------------
    # 6. NOC Grid: NVMe Storage
    # --------------------------------------------------------------------------

    def _create_storage_card(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("class", "noc-card")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_storage_title = QLabel(t("telemetry.cards.storage"), card)
        self.lbl_storage_title.setProperty("class", "noc-card-title")
        self.lbl_storage_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_storage_title)
        t_row.addStretch()

        self.lbl_storage_temp = QLabel("--°C", card)
        self.lbl_storage_temp.setStyleSheet("color: #38bdf8; font-weight: 700; font-size: 11px;")
        self.lbl_storage_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_storage_temp)
        layout.addLayout(t_row)

        self.val_storage_name = QLabel("NVMe SSD", card)
        self.val_storage_name.setProperty("class", "noc-card-val-big")
        self.val_storage_name.setStyleSheet("font-size: 14px; color: #f1f5f9;")
        self.val_storage_name.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_storage_name)

        act_row = QHBoxLayout()
        self.lbl_storage_act_key = QLabel(t("telemetry.labels.activity"), card)
        self.lbl_storage_act_key.setProperty("class", "hero-chip-key")
        self.val_storage_act = QLabel("0%", card)
        self.val_storage_act.setProperty("class", "hero-chip-val")
        act_row.addWidget(self.lbl_storage_act_key)
        act_row.addStretch()
        act_row.addWidget(self.val_storage_act)
        layout.addLayout(act_row)

        self.bar_storage = QProgressBar(card)
        self.bar_storage.setProperty("class", "noc-progress")
        self.bar_storage.setRange(0, 100)
        self.bar_storage.setValue(0)
        self.bar_storage.setTextVisible(False)
        self.bar_storage.setFixedHeight(5)
        self.bar_storage.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.bar_storage)

        self.spark_storage = SparklineWidget(
            parent=card,
            maxlen=60,
            min_val=20.0,
            max_val=80.0,
            fixed_color="#f59e0b",
            line_width=1.5,
            fill_opacity=0.2,
            show_beacon=False,
            show_grid=False,
            auto_scale=False,
        )
        self.spark_storage.setMinimumHeight(38)
        layout.addWidget(self.spark_storage)

        self.lbl_storage_sub = QLabel(t("telemetry.labels.pcie_direct_io"), card)
        self.lbl_storage_sub.setProperty("class", "noc-card-subtext")
        self.lbl_storage_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_storage_sub)

        return card

    # --------------------------------------------------------------------------
    # 7. NOC Grid: Chassis & Motherboard
    # --------------------------------------------------------------------------

    def _create_chassis_card(self) -> QFrame:
        card = QFrame(self)
        card.setProperty("class", "noc-card")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        t_row = QHBoxLayout()
        self.lbl_chassis_title = QLabel(t("telemetry.cards.chassis"), card)
        self.lbl_chassis_title.setProperty("class", "noc-card-title")
        self.lbl_chassis_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_chassis_title)
        t_row.addStretch()

        self.lbl_vrm_temp = QLabel(t("telemetry.labels.vrm_temp", temp="--"), card)
        self.lbl_vrm_temp.setStyleSheet("color: #94a3b8; font-weight: 700; font-size: 11px;")
        self.lbl_vrm_temp.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t_row.addWidget(self.lbl_vrm_temp)
        layout.addLayout(t_row)

        self.val_chassis_fans = QLabel(t("telemetry.labels.fan_rpm", rpm="--"), card)
        self.val_chassis_fans.setProperty("class", "noc-card-val-big")
        self.val_chassis_fans.setStyleSheet("font-size: 15px; color: #f8fafc;")
        self.val_chassis_fans.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_chassis_fans)

        self.val_chassis_subfans = QLabel(t("telemetry.labels.fans_active"), card)
        self.val_chassis_subfans.setStyleSheet("color: #64748b; font-size: 11px; font-weight: 600;")
        self.val_chassis_subfans.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.val_chassis_subfans)

        layout.addStretch()

        self.lbl_cooling_status = QLabel(t("telemetry.labels.optimal_airflow"), card)
        self.lbl_cooling_status.setStyleSheet(
            "color: #10b981; font-weight: 800; font-size: 10px; letter-spacing: 0.5px;"
        )
        self.lbl_cooling_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_cooling_status)

        self.lbl_chassis_sub = QLabel(t("telemetry.labels.super_io_bus"), card)
        self.lbl_chassis_sub.setProperty("class", "noc-card-subtext")
        self.lbl_chassis_sub.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.lbl_chassis_sub)

        return card

    # --------------------------------------------------------------------------
    # Обработка и приём телеметрии
    # --------------------------------------------------------------------------

    @Slot(object)
    def update_snapshot(self, snapshot: TelemetrySnapshot) -> None:
        """
        Основной метод обновления UI по снимку TelemetrySnapshot.
        Выполняется в GUI-потоке PySide6 через Qt сигнал-слот.
        """
        if not isinstance(snapshot, TelemetrySnapshot):
            return

        self._last_snapshot = snapshot

        # Запись в кольцевой буфер истории
        self._history.add_snapshot(snapshot)

        # 1. Header Bar
        if snapshot.is_lhm_active:
            self.lbl_lhm_status.setText(t("telemetry.header.lhm_active"))
            self.lbl_lhm_status.setProperty("class", "header-badge badge-lhm-active")
        else:
            self.lbl_lhm_status.setText(t("telemetry.header.lhm_fallback"))
            self.lbl_lhm_status.setProperty("class", "header-badge badge-lhm-fallback")
        self.lbl_lhm_status.style().unpolish(self.lbl_lhm_status)
        self.lbl_lhm_status.style().polish(self.lbl_lhm_status)

        if snapshot.is_admin:
            self.lbl_uac_status.setText(t("telemetry.header.uac_admin"))
            self.lbl_uac_status.setProperty("class", "header-badge badge-uac-admin")
        else:
            self.lbl_uac_status.setText(t("telemetry.header.uac_user"))
            self.lbl_uac_status.setProperty("class", "header-badge badge-uac-user")
        self.lbl_uac_status.style().unpolish(self.lbl_uac_status)
        self.lbl_uac_status.style().polish(self.lbl_uac_status)

        self.lbl_uptime.setText(t("telemetry.header.uptime", uptime=_format_uptime(snapshot.uptime_seconds)))

        # 2. CPU Master
        if snapshot.cpu_name:
            self.lbl_cpu_name.setText(snapshot.cpu_name)
        if snapshot.cpu_power > 0:
            self.lbl_cpu_power_badge.setText(t("telemetry.labels.power_val", power=f"{snapshot.cpu_power:.1f}"))
        else:
            self.lbl_cpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")

        unit = self._telemetry_config.temp_unit
        card_map = {c.id: c for c in self._telemetry_config.cards}
        cpu_cfg = card_map.get("cpu")
        gpu_cfg = card_map.get("gpu")
        nvme_cfg = card_map.get("nvme")

        cpu_temp = snapshot.cpu_temp
        if cpu_temp > 0:
            self.lbl_cpu_temp.setText(_format_temp(cpu_temp, unit=unit, decimals=1))
            self.lbl_cpu_temp.setStyleSheet(
                f"color: {_temp_color_hex(cpu_temp, cpu_cfg.warn_temp if cpu_cfg else None, cpu_cfg.crit_temp if cpu_cfg else None)};"
            )
            self.spark_cpu.add_value(cpu_temp)
        else:
            self.lbl_cpu_temp.setText(f"--.-°{unit}")

        self.val_cpu_load.setText(f"{snapshot.cpu_load:.1f}%")
        self.bar_cpu_load.setValue(int(min(100.0, max(0.0, snapshot.cpu_load))))

        if snapshot.cpu_clock > 0:
            if snapshot.cpu_clock >= 1000.0:
                self.val_cpu_clock.setText(t("telemetry.labels.clock_ghz", clock=f"{snapshot.cpu_clock / 1000.0:.2f}"))
            else:
                self.val_cpu_clock.setText(t("telemetry.labels.clock_mhz", clock=f"{snapshot.cpu_clock:.0f}"))
        else:
            self.val_cpu_clock.setText(f"-- {t('telemetry.labels.unit_ghz')}")

        if snapshot.cpu_fan_rpm > 0:
            self.val_cpu_fan.setText(t("telemetry.labels.fan_rpm_val", rpm=snapshot.cpu_fan_rpm))
        else:
            self.val_cpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")

        if snapshot.pump_rpm > 0:
            self.val_cpu_pump.setText(t("telemetry.labels.pump_rpm_val", rpm=snapshot.pump_rpm))
        else:
            self.val_cpu_pump.setText(f"-- {t('telemetry.labels.unit_rpm')}")

        # 3. GPU Master
        if snapshot.gpu_name:
            self.lbl_gpu_name.setText(snapshot.gpu_name)
        if snapshot.gpu_power > 0:
            self.lbl_gpu_power_badge.setText(t("telemetry.labels.power_val", power=f"{snapshot.gpu_power:.1f}"))
            self.val_gpu_power.setText(t("telemetry.labels.power_val", power=f"{snapshot.gpu_power:.0f}"))
        else:
            self.lbl_gpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")
            self.val_gpu_power.setText(f"-- {t('telemetry.labels.unit_w')}")

        gpu_temp = snapshot.gpu_temp
        if gpu_temp > 0:
            self.lbl_gpu_temp.setText(_format_temp(gpu_temp, unit=unit, decimals=1))
            self.lbl_gpu_temp.setStyleSheet(
                f"color: {_temp_color_hex(gpu_temp, gpu_cfg.warn_temp if gpu_cfg else None, gpu_cfg.crit_temp if gpu_cfg else None)};"
            )
            self.spark_gpu.add_value(gpu_temp)
        else:
            self.lbl_gpu_temp.setText(f"--.-°{unit}")

        if snapshot.gpu_hotspot > 0:
            self.lbl_gpu_hotspot.setText(t("telemetry.labels.hotspot", temp=f"{snapshot.gpu_hotspot:.1f}"))
            if snapshot.gpu_hotspot >= 85.0:
                self.lbl_gpu_hotspot.setStyleSheet("color: #ef4444; font-weight: 700;")
            elif snapshot.gpu_hotspot >= 75.0:
                self.lbl_gpu_hotspot.setStyleSheet("color: #f59e0b; font-weight: 700;")
            else:
                self.lbl_gpu_hotspot.setStyleSheet("color: #64748b; font-weight: 600;")
        else:
            self.lbl_gpu_hotspot.setText(t("telemetry.labels.hotspot", temp="--.-"))

        self.val_gpu_load.setText(f"{snapshot.gpu_load:.1f}%")

        if snapshot.gpu_vram_total > 0:
            used_gb = snapshot.gpu_vram_used / 1024.0
            tot_gb = snapshot.gpu_vram_total / 1024.0
            pct = snapshot.vram_percent
            self.val_gpu_vram.setText(t("telemetry.labels.vram_gb", used=f"{used_gb:.1f}", total=f"{tot_gb:.1f}"))
            self.bar_gpu_vram.setValue(int(min(100.0, max(0.0, pct))))
        else:
            self.val_gpu_vram.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
            self.bar_gpu_vram.setValue(0)

        if snapshot.gpu_fan_rpm > 0:
            self.val_gpu_fan.setText(t("telemetry.labels.fan_rpm_val", rpm=snapshot.gpu_fan_rpm))
        else:
            self.val_gpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")

        # 4. RAM
        if snapshot.ram_total_gb > 0:
            self.val_ram_gb.setText(t("telemetry.labels.ram_gb", used=f"{snapshot.ram_used_gb:.1f}", total=f"{snapshot.ram_total_gb:.1f}"))
        else:
            self.val_ram_gb.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
        ram_pct = int(min(100.0, max(0.0, snapshot.ram_load_pct)))
        self.lbl_ram_pct.setText(f"{ram_pct}%")
        self.bar_ram.setValue(ram_pct)
        self.spark_ram.add_value(snapshot.ram_load_pct)

        # 5. Network & Ping
        if snapshot.ping_ms >= 0:
            self.lbl_net_ping.setText(t("telemetry.labels.ping_ms", ping=f"{snapshot.ping_ms:.0f}"))
            if snapshot.ping_ms < 50:
                self.lbl_net_ping.setStyleSheet("color: #22c55e; font-weight: 700; font-size: 11px;")
            elif snapshot.ping_ms < 100:
                self.lbl_net_ping.setStyleSheet("color: #f59e0b; font-weight: 700; font-size: 11px;")
            else:
                self.lbl_net_ping.setStyleSheet("color: #ef4444; font-weight: 700; font-size: 11px;")
        else:
            self.lbl_net_ping.setText(t("telemetry.labels.disconnected"))
            self.lbl_net_ping.setStyleSheet("color: #ef4444; font-weight: 700; font-size: 11px;")

        self.val_net_rx.setText(f"↓ {_format_net_speed(snapshot.net_rx_kbps)}")
        self.val_net_tx.setText(f"↑ {_format_net_speed(snapshot.net_tx_kbps)}")
        self.spark_net.add_value(snapshot.net_rx_kbps / 1024.0)

        # 6. NVMe Storage
        if snapshot.storage_name:
            self.val_storage_name.setText(snapshot.storage_name[:24])
        if snapshot.storage_temp > 0:
            self.lbl_storage_temp.setText(_format_temp(snapshot.storage_temp, unit=unit, decimals=0))
            self.lbl_storage_temp.setStyleSheet(
                f"color: {_temp_color_hex(snapshot.storage_temp, nvme_cfg.warn_temp if nvme_cfg else None, nvme_cfg.crit_temp if nvme_cfg else None)};"
            )
            self.spark_storage.add_value(snapshot.storage_temp)
        else:
            self.lbl_storage_temp.setText(f"--°{unit}")
        st_act = int(min(100.0, max(0.0, snapshot.storage_activity)))
        self.val_storage_act.setText(f"{st_act}%")
        self.bar_storage.setValue(st_act)

        # 7. Chassis & Motherboard
        if snapshot.vrm_temp > 0:
            self.lbl_vrm_temp.setText(t("telemetry.labels.vrm_temp", temp=f"{snapshot.vrm_temp:.0f}"))
        else:
            self.lbl_vrm_temp.setText(t("telemetry.labels.vrm_temp", temp="--"))

        if snapshot.chassis_fans_rpm:
            max_fan = max(snapshot.chassis_fans_rpm)
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm=max_fan))
            fan_chips = ", ".join(f"{rpm}" for rpm in snapshot.chassis_fans_rpm[:3])
            self.val_chassis_subfans.setText(t("telemetry.labels.fans_list", fans=fan_chips))
        elif snapshot.cpu_fan_rpm > 0:
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm=snapshot.cpu_fan_rpm))
            self.val_chassis_subfans.setText(t("telemetry.labels.cpu_fan_active"))
        else:
            self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm="--"))
            self.val_chassis_subfans.setText(t("telemetry.labels.passive_cooling"))

    @Slot(dict)
    def _on_bus_sensors_updated(self, data: dict) -> None:
        """Слот приёма данных из шины EventBus (словарь)."""
        if not isinstance(data, dict):
            return
        snapshot = TelemetrySnapshot.from_dict(data)
        self.update_snapshot(snapshot)

    def refresh_sensors(self) -> None:
        """
        Метод ручного обновления (для обратной совместимости со старым интерфейсом AIDA64).
        """
        if self._worker and self._worker.last_snapshot:
            self.update_snapshot(self._worker.last_snapshot)

    def retranslate_ui(self) -> None:
        """Обновление локализованных надписей дашборда телеметрии без прерывания воркера."""
        # 1. Header
        if hasattr(self, "lbl_stream"):
            self.lbl_stream.setText(t("telemetry.header.stream", interval=1000))
        # 2. CPU
        if hasattr(self, "lbl_cpu_tag"):
            self.lbl_cpu_tag.setText(t("telemetry.cards.cpu_master"))
        if hasattr(self, "lbl_cpu_t_sub"):
            self.lbl_cpu_t_sub.setText(t("telemetry.labels.tctl_tdie"))
        if hasattr(self, "lbl_k_cpu_load"):
            self.lbl_k_cpu_load.setText(t("telemetry.labels.load"))
        if hasattr(self, "lbl_k_cpu_clock"):
            self.lbl_k_cpu_clock.setText(t("telemetry.labels.clock"))
        if hasattr(self, "lbl_k_cpu_fan"):
            self.lbl_k_cpu_fan.setText(t("telemetry.labels.cooler"))
        if hasattr(self, "lbl_k_cpu_pump"):
            self.lbl_k_cpu_pump.setText(t("telemetry.labels.pump"))
        # 3. GPU
        if hasattr(self, "lbl_gpu_tag"):
            self.lbl_gpu_tag.setText(t("telemetry.cards.gpu_master"))
        if hasattr(self, "lbl_k_gpu_load"):
            self.lbl_k_gpu_load.setText(t("telemetry.labels.load"))
        if hasattr(self, "lbl_k_gpu_vram"):
            self.lbl_k_gpu_vram.setText(t("telemetry.labels.vram"))
        if hasattr(self, "lbl_k_gpu_fan"):
            self.lbl_k_gpu_fan.setText(t("telemetry.labels.cooler"))
        if hasattr(self, "lbl_k_gpu_power"):
            self.lbl_k_gpu_power.setText(t("telemetry.labels.power"))
        # 4. RAM
        if hasattr(self, "lbl_ram_title"):
            self.lbl_ram_title.setText(t("telemetry.cards.ram"))
        if hasattr(self, "lbl_ram_sub"):
            self.lbl_ram_sub.setText(t("telemetry.labels.high_speed_channel"))
        # 5. Network
        if hasattr(self, "lbl_net_title"):
            self.lbl_net_title.setText(t("telemetry.cards.network"))
        if hasattr(self, "lbl_net_sub"):
            self.lbl_net_sub.setText(t("telemetry.labels.dns_gateway"))
        # 6. Storage
        if hasattr(self, "lbl_storage_title"):
            self.lbl_storage_title.setText(t("telemetry.cards.storage"))
        if hasattr(self, "lbl_storage_act_key"):
            self.lbl_storage_act_key.setText(t("telemetry.labels.activity"))
        if hasattr(self, "lbl_storage_sub"):
            self.lbl_storage_sub.setText(t("telemetry.labels.pcie_direct_io"))
        # 7. Chassis
        if hasattr(self, "lbl_chassis_title"):
            self.lbl_chassis_title.setText(t("telemetry.cards.chassis"))
        if hasattr(self, "lbl_cooling_status"):
            self.lbl_cooling_status.setText(t("telemetry.labels.optimal_airflow"))
        if hasattr(self, "lbl_chassis_sub"):
            self.lbl_chassis_sub.setText(t("telemetry.labels.super_io_bus"))
        # Tooltips
        if hasattr(self, "spark_cpu"):
            self.spark_cpu.setToolTip(t("telemetry.tooltips.sparkline"))
        if hasattr(self, "spark_gpu"):
            self.spark_gpu.setToolTip(t("telemetry.tooltips.sparkline"))

        # Если есть сохраненный снимок, обновляем динамические статусы
        if getattr(self, "_last_snapshot", None):
            self.update_snapshot(self._last_snapshot)
        else:
            if hasattr(self, "lbl_lhm_status"):
                self.lbl_lhm_status.setText(t("telemetry.header.lhm_active"))
            if hasattr(self, "lbl_uac_status"):
                self.lbl_uac_status.setText(t("telemetry.header.uac_admin"))
            if hasattr(self, "lbl_uptime"):
                self.lbl_uptime.setText(t("telemetry.header.uptime", uptime=_format_uptime(0)))
            if hasattr(self, "lbl_gpu_hotspot"):
                self.lbl_gpu_hotspot.setText(t("telemetry.labels.hotspot", temp="--.-"))
            if hasattr(self, "lbl_gpu_name"):
                self.lbl_gpu_name.setText(t("telemetry.labels.discrete_gpu"))
            if hasattr(self, "val_chassis_fans"):
                self.val_chassis_fans.setText(t("telemetry.labels.fan_rpm", rpm="--"))
            if hasattr(self, "val_chassis_subfans"):
                self.val_chassis_subfans.setText(t("telemetry.labels.passive_cooling"))
            if hasattr(self, "lbl_vrm_temp"):
                self.lbl_vrm_temp.setText(t("telemetry.labels.vrm_temp", temp="--"))
            if hasattr(self, "lbl_net_ping"):
                self.lbl_net_ping.setText(t("telemetry.labels.disconnected"))
            if hasattr(self, "lbl_cpu_power_badge"):
                self.lbl_cpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")
            if hasattr(self, "val_cpu_clock"):
                self.val_cpu_clock.setText(f"-- {t('telemetry.labels.unit_ghz')}")
            if hasattr(self, "val_cpu_fan"):
                self.val_cpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")
            if hasattr(self, "val_cpu_pump"):
                self.val_cpu_pump.setText(f"-- {t('telemetry.labels.unit_rpm')}")
            if hasattr(self, "lbl_gpu_power_badge"):
                self.lbl_gpu_power_badge.setText(f"-- {t('telemetry.labels.unit_w')}")
            if hasattr(self, "val_gpu_power"):
                self.val_gpu_power.setText(f"-- {t('telemetry.labels.unit_w')}")
            if hasattr(self, "val_gpu_vram"):
                self.val_gpu_vram.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
            if hasattr(self, "val_gpu_fan"):
                self.val_gpu_fan.setText(f"-- {t('telemetry.labels.unit_rpm')}")
            if hasattr(self, "val_ram_gb"):
                self.val_ram_gb.setText(f"-- / -- {t('telemetry.labels.unit_gb')}")
            if hasattr(self, "val_net_rx"):
                self.val_net_rx.setText(f"↓ {_format_net_speed(0.0)}")
            if hasattr(self, "val_net_tx"):
                self.val_net_tx.setText(f"↑ {_format_net_speed(0.0)}")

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

        # Извлекаем все карточки из обоих слоёв без удаления виджетов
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
            # noc_2_4: верхний ярус (до 2 карточек, приоритет cpu/gpu), нижний ярус (остальные)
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
        """
        Безопасная остановка фонового сборщика при закрытии приложения.
        """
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

    def close(self):
        self.cleanup()
        return super().close()

    def closeEvent(self, event) -> None:
        self.cleanup()
        super().closeEvent(event)
