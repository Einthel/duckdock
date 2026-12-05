"""
Модуль типизированной конфигурации DuckDock в слое core/.
"""
import os
import sys
from pathlib import Path
from typing import Any, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field, model_validator


class DisplayConfig(BaseModel):
    screen_index: int = Field(default=1, description="Индекс целевого экрана")
    width: int = Field(default=1024, description="Ширина экрана 1024px")
    height: int = Field(default=600, description="Высота экрана 600px")
    target_fps: int = Field(default=60, description="Целевая кадровая частота")
    fallback_geometry: Tuple[int, int, int, int] = Field(
        default=(2560, 833, 1024, 600),
        description="Резервные координаты при отсутствии физического 2-го экрана"
    )


class LayoutConfig(BaseModel):
    sidebar_width: int = Field(default=104, description="Ширина сайдбара")
    workspace_width: int = Field(default=920, description="Ширина рабочей области")
    button_size: int = Field(default=64, description="Размер кнопок сайдбара")
    button_margin: int = Field(default=8, description="Отступы кнопок")
    corner_radius: int = Field(default=12, description="Радиус скругления элементов")


class StealthConfig(BaseModel):
    enable_stealth_focus: bool = Field(default=True, description="Флаг WS_EX_NOACTIVATE")
    anti_cursor_warp: bool = Field(default=True, description="Автовозврат курсора на основной экран")
    mouse_barrier_enabled: bool = Field(default=True, description="Аппаратный барьер курсора мыши (ClipCursor)")
    focus_restore_delay_ms: int = Field(default=80, description="Задержка возврата фокуса (мс)")
    cursor_restore_delay_ms: int = Field(default=25, description="Задержка возврата курсора (мс)")
    lock_input_mode: bool = Field(default=False, description="Режим набора текста (отключает stealth)")


class DimmerConfig(BaseModel):
    default_opacity: float = Field(default=0.0, description="Начальная непрозрачность слоя")
    night_mode_opacity: float = Field(default=0.50, description="Непрозрачность ночного режима")
    step: float = Field(default=0.05, description="Шаг регулировки яркости")


class TrackedAppConfig(BaseModel):
    name: str
    process_name: str
    tab_index: int
    auto_tile: bool = True
    exe_path: Optional[str] = Field(default=None, description="Путь к .exe для запуска с рабочего стола")
    icon_path: Optional[str] = Field(default=None, description="Путь к пользовательской иконке")
    show_on_home: bool = Field(default=True, description="Показывать ли иконку на рабочем столе DuckMain")
    pin_to_dock: bool = Field(default=False, description="Закрепить приложение в левом доке DuckMain")
    launch_on_click: bool = Field(default=True, description="Запускать .exe при клике, если окно не найдено")


class DuckMainConfig(BaseModel):
    dock_size_preset: Literal["compact", "large"] = Field(
        default="large",
        description="Размер левого дока ('compact' 80px | 'large' 104px)",
    )
    default_start_view: Literal["home", "dashboard"] = Field(
        default="home",
        description="Стартовый экран DuckMain ('home' | 'dashboard')",
    )
    pinned_dock_apps: List[str] = Field(
        default_factory=list,
        description="Список закреплённых app_id/module_id в левом доке",
    )
    auto_hide_inactive_windows: bool = Field(
        default=True,
        description="Автоматически скрывать неактивные окна внешних приложений",
    )
    strip_window_decorations: bool = Field(
        default=True,
        description="Удалять системные рамки у внешних окон при тайлинге",
    )
    hidden_home_modules: List[str] = Field(
        default_factory=list,
        description="Список module_id встроенных модулей, скрытых на главном экране",
    )
    wallpaper_path: Optional[str] = Field(
        default=None,
        description="Путь к обоям рабочего стола DuckMain",
    )
    home_icon_size: Literal["compact", "medium", "large"] = Field(
        default="large",
        description="Размер иконок на главном экране ('compact' 96/52 | 'medium' 96/68 | 'large' 124/84)",
    )


class MediaServiceConfig(BaseModel):
    id: str
    label: str
    url: str
    enabled: bool = True
    icon_path: Optional[str] = None
    accent_color: str = "#38bdf8"
    register_as_module: bool = False


def _default_media_services() -> List[MediaServiceConfig]:
    return [
        MediaServiceConfig(id="youtube_music", label="YouTube Music", url="https://music.youtube.com"),
        MediaServiceConfig(id="youtube", label="YouTube", url="https://www.youtube.com"),
        MediaServiceConfig(id="twitch", label="Twitch", url="https://www.twitch.tv"),
    ]


class MediaConfig(BaseModel):
    default_url: str = Field(default="https://music.youtube.com", description="Стартовый URL медиаплеера")
    adblock_enabled: bool = Field(default=True, description="Включен ли AdBlockInterceptor")
    zoom_factor: float = Field(default=1.0, ge=0.5, le=2.0, description="Масштаб веб-страниц (0.5 - 2.0)")
    user_agent_mode: Literal["chrome", "firefox"] = Field(default="chrome", description="Режим User-Agent")
    yandex_music_token: str = Field(default="", description="OAuth-токен Яндекс.Музыки")
    services: List[MediaServiceConfig] = Field(default_factory=_default_media_services)


class TelemetryCardConfig(BaseModel):
    id: str
    visible: bool = True
    order: int = 0
    warn_temp: Optional[int] = None
    crit_temp: Optional[int] = None
    accent_color: Optional[str] = None


def _default_telemetry_cards() -> List[TelemetryCardConfig]:
    return [
        TelemetryCardConfig(id="cpu", order=0),
        TelemetryCardConfig(id="gpu", order=1),
        TelemetryCardConfig(id="ram", order=2),
        TelemetryCardConfig(id="network", order=3),
        TelemetryCardConfig(id="nvme", order=4),
        TelemetryCardConfig(id="chassis", order=5),
    ]


class TelemetryConfig(BaseModel):
    preset: Literal["noc_2_4", "compact_6", "hero_only"] = Field(
        default="noc_2_4",
        description="Пресет сетки карточек телеметрии",
    )
    poll_interval_ms: int = Field(
        default=1000,
        ge=250,
        le=10000,
        description="Интервал опроса датчиков (мс)",
    )
    temp_unit: Literal["C", "F"] = Field(default="C", description="Единицы измерения температуры")
    source_priority: Literal["lhm", "aida64"] = Field(
        default="lhm",
        description="Приоритетный источник телеметрии",
    )
    cards: List[TelemetryCardConfig] = Field(default_factory=_default_telemetry_cards)


class AudioConfig(BaseModel):
    hidden_device_ids: List[str] = Field(default_factory=list, description="Скрытые устройства вывода")
    quick_toggle_device_ids: List[str] = Field(
        default_factory=list,
        description="Пара устройств для быстрого переключения",
    )
    preferred_mic_id: Optional[str] = Field(default=None, description="Предпочтительный микрофон")
    hidden_process_names: List[str] = Field(
        default_factory=list,
        description="Скрытые процессы в аудиомикшере",
    )
    panel_sound_device_id: Optional[str] = Field(
        default=None,
        description="ID аудиоустройства вывода для звуков интерфейса и панели (None = системное по умолчанию)",
    )
    panel_sound_volume: int = Field(
        default=80,
        ge=0,
        le=100,
        description="Громкость звуков интерфейса и панели (0-100%)",
    )


class PeripheralsConfig(BaseModel):
    enabled: bool = Field(default=True, description="Включен ли мониторинг беспроводной периферии")
    poll_interval_sec: int = Field(default=45, ge=15, le=300, description="Интервал опроса (сек)")
    low_battery_threshold: int = Field(default=15, ge=5, le=50, description="Порог оповещения о низком заряде (%)")
    alert_sound_enabled: bool = Field(default=True, description="Звуковой сигнал при низком заряде")
    aliases: dict[str, str] = Field(default_factory=dict, description="Пользовательские алиасы device_id -> имя")
    categories: dict[str, Literal["mouse", "keyboard", "headset", "gamepad", "other"]] = Field(
        default_factory=dict,
        description="Переопределенные категории устройств",
    )
    hidden_devices: List[str] = Field(default_factory=list, description="Скрытые device_id")


class AppConfig(BaseModel):
    language: Literal["ru", "en"] = Field(
        default="ru",
        description="Язык интерфейса ('ru' | 'en')"
    )
    autostart: bool = Field(
        default=False,
        description="Автозапуск DuckDock при старте Windows",
    )
    ui_shell_mode: Literal["classic", "duckmain"] = Field(
        default="classic",
        description="Режим оболочки ('classic' | 'duckmain')",
    )
    ui_theme: Literal["obsidian", "duckmain"] = Field(
        default="obsidian",
        description="Тема оформления ('obsidian' | 'duckmain')",
    )
    display: DisplayConfig = Field(default_factory=DisplayConfig)
    layout: LayoutConfig = Field(default_factory=LayoutConfig)
    stealth: StealthConfig = Field(default_factory=StealthConfig)
    dimmer: DimmerConfig = Field(default_factory=DimmerConfig)
    disabled_modules: List[str] = Field(
        default_factory=list,
        description="Список отключённых module_id (скрываются из сайдбара, HomeView и DuckMainDock)",
    )
    tracked_apps: List[TrackedAppConfig] = Field(default_factory=list)
    media: MediaConfig = Field(default_factory=MediaConfig)
    telemetry: TelemetryConfig = Field(default_factory=TelemetryConfig)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    peripherals: PeripheralsConfig = Field(default_factory=PeripheralsConfig)
    duckmain: DuckMainConfig = Field(default_factory=DuckMainConfig)

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_carplay_dockplay(cls, data: Any) -> Any:
        """Миграция устаревших ключей dockplay/carplay -> duckmain при загрузке старого config.json."""
        if not isinstance(data, dict):
            return data
        migrated = dict(data)
        if "dockplay" in migrated:
            legacy_section = migrated.pop("dockplay")
            if "duckmain" not in migrated:
                migrated["duckmain"] = legacy_section
        if migrated.get("ui_shell_mode") == "carplay":
            migrated["ui_shell_mode"] = "duckmain"
        if migrated.get("ui_theme") == "carplay":
            migrated["ui_theme"] = "duckmain"
        return migrated

    @model_validator(mode="after")
    def _migrate_tracked_app_tab_indices(self) -> "AppConfig":
        """
        Миграция устаревших tab_index (5..6) у tracked_apps при расширении
        встроенных вкладок сайдбара с 5 (0..4) до 7 (0..6).
        """
        if any(app.tab_index in (5, 6) for app in self.tracked_apps):
            for app in self.tracked_apps:
                if app.tab_index >= 5:
                    app.tab_index += 2
        return self


def _resolve_config_path(config_path: Path | str | None = None) -> Path:
    """Разрешить путь к файлу конфигурации с учетом скомпилированного режима."""
    if config_path is not None:
        return Path(config_path)
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        exe_cfg = exe_dir / "config.json"
        if exe_cfg.exists() or os.access(exe_dir, os.W_OK):
            return exe_cfg
        appdata = os.environ.get("APPDATA")
        base_dir = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base_dir / "DuckDock" / "config.json"
    return Path(__file__).resolve().parents[1] / "config.json"


def resolve_config_dir(config_path: Path | str | None = None) -> Path:
    """Вернуть директорию хранения конфигурации (и пользовательских ресурсов, например обоев)."""
    return _resolve_config_path(config_path).parent


resolve_config_path = _resolve_config_path


def resolve_wallpaper_path(
    wallpaper_path: Optional[str],
    config_path: Path | str | None = None,
) -> Optional[Path]:
    """Разрешить путь к файлу обоев (абсолютный или относительный от resolve_config_dir)."""
    if not wallpaper_path or not wallpaper_path.strip():
        return None
    candidate = Path(wallpaper_path.strip())
    if candidate.is_absolute():
        return candidate
    return resolve_config_dir(config_path) / candidate


def load_config(config_path: Path | str | None = None) -> AppConfig:
    """Загрузить конфигурацию из файла config.json или вернуть дефолтную."""
    resolved_path = _resolve_config_path(config_path)

    if not resolved_path.exists():
        return AppConfig()

    try:
        with open(resolved_path, "r", encoding="utf-8") as f:
            content = f.read()
            return AppConfig.model_validate_json(content)
    except Exception as e:
        print(f"[!] Ошибка загрузки {resolved_path}: {e}. Используются значения по умолчанию.")
        return AppConfig()


def save_config(config: AppConfig, config_path: Path | str | None = None) -> bool:
    """
    Безопасное атомарное сохранение конфигурации в JSON-файл.
    Записывает во временный файл .tmp и атомарно заменяет целевой файл.
    """
    target_path = _resolve_config_path(config_path)
    tmp_path = target_path.parent / f"{target_path.name}.tmp"
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        json_data = config.model_dump_json(indent=2)
        tmp_path.write_text(json_data, encoding="utf-8")
        tmp_path.replace(target_path)
        return True
    except Exception as e:
        print(f"[!] Ошибка сохранения {target_path}: {e}")
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        return False


__all__ = [
    "DisplayConfig",
    "LayoutConfig",
    "StealthConfig",
    "DimmerConfig",
    "TrackedAppConfig",
    "MediaServiceConfig",
    "MediaConfig",
    "TelemetryCardConfig",
    "TelemetryConfig",
    "AudioConfig",
    "PeripheralsConfig",
    "DuckMainConfig",
    "AppConfig",
    "load_config",
    "save_config",
    "resolve_config_path",
    "resolve_config_dir",
    "resolve_wallpaper_path",
]
