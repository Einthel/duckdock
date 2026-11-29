"""
Вспомогательные функции форматирования метрик телеметрии (аптайм, скорость сети, температура и цвет).
"""
from typing import Optional

from core.i18n import t
from core.theme import STATUS_DANGER, STATUS_INFO, STATUS_WARNING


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
        return STATUS_DANGER
    if temp >= warn:
        return STATUS_WARNING
    return STATUS_INFO


def _format_temp(temp_c: float, unit: str = "C", decimals: int = 1) -> str:
    """Форматирует температуру в °C или °F."""
    if unit == "F":
        val = temp_c * 9.0 / 5.0 + 32.0
        return f"{val:.{decimals}f}°F"
    return f"{temp_c:.{decimals}f}°C"
