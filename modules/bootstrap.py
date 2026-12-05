"""
Регистрация встроенных модулей DuckDock в ModuleHost.
Находится в слое modules/ для соблюдения The Dependency Rule (ui -> modules -> core).
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from core.module_host import ModuleContext, ModuleHost, ModulePlugin
from modules.audio.service import AudioManager
from modules.audio.settings_tab import AudioSettingsTab
from modules.audio.view import AudioMixerView
from modules.deck.editor.settings_tab import DeckSettingsTab
from modules.deck.view import DeckView
from modules.media.models import WebAppSpec
from modules.media.service import MediaService
from modules.media.settings_tab import MediaSettingsTab
from modules.media.view import WebAppView
from modules.peripherals.models import PeripheralsConfig as PeripheralsModuleConfig
from modules.peripherals.service import PeripheralsService
from modules.peripherals.settings_tab import PeripheralsSettingsTab
from modules.settings.center.duckmain_tab import DuckMainSettingsTab
from modules.telemetry.settings_tab import TelemetrySettingsTab
from modules.telemetry.view import SensorsView


def _build_audio_devices_provider(
    host: ModuleHost,
) -> Callable[[], list[tuple[str, str]]]:
    """Возвращает провайдер списка (id, name) аудиоустройств вывода через ModuleContext."""

    def _provider() -> list[tuple[str, str]]:
        mgr = host.context.get_service("audio_manager")
        if mgr is None:
            mgr = host.ensure_service("audio")
        if mgr is None or not hasattr(mgr, "get_playback_devices"):
            return []
        try:
            return [
                (getattr(d, "id", ""), getattr(d, "name", ""))
                for d in mgr.get_playback_devices()
            ]
        except Exception:
            return []

    return _provider


def bootstrap_builtin_modules(
    host: ModuleHost,
    parent: Optional[QWidget] = None,
    *,
    init_services: bool = True,
) -> ModuleHost:
    """
    Регистрирует встроенные модули (media/youtube/youtube_music/twitch, telemetry,
    deck, audio, peripherals, duckmain), их сервисы и вкладки настроек в ModuleHost.
    """
    service_urls = {svc.id: svc.url for svc in host.context.config.media.services if svc.url}

    def _create_media_service(ctx: ModuleContext) -> MediaService:
        return MediaService(parent=parent)

    def _create_audio_manager(ctx: ModuleContext) -> AudioManager:
        return AudioManager()

    def _create_peripherals_service(ctx: ModuleContext) -> PeripheralsService:
        cfg = PeripheralsModuleConfig.model_validate(ctx.config.peripherals.model_dump())
        return PeripheralsService(config=cfg, parent=parent)

    def _custom_web_view_factory(
        *,
        module_id: str,
        default_url: str,
        source_name: str,
        custom_title: str,
        view_parent: Optional[QWidget] = None,
    ) -> WebAppView:
        media_svc = host.context.get_service("media_service")
        if media_svc is None:
            media_svc = host.ensure_service("media")
        view = WebAppView(
            spec=WebAppSpec(
                module_id=module_id,
                default_url=default_url,
                title_key="media.header.youtube",
                source_name=source_name,
                custom_title=custom_title,
            ),
            media_service=media_svc,
            parent=view_parent if view_parent is not None else parent,
        )
        if view.focusPolicy() != Qt.NoFocus:
            view.setFocusPolicy(Qt.NoFocus)
        return view

    audio_devices_provider = _build_audio_devices_provider(host)
    host.context.register_service("audio_devices_provider", audio_devices_provider, replace=True)
    host.context.register_service("custom_web_view_factory", _custom_web_view_factory, replace=True)

    # 1. Media (сервис + вкладка настроек) и веб-приложения (youtube, youtube_music, twitch)
    host.register_plugin(
        ModulePlugin(
            module_id="media",
            service_factory=_create_media_service,
            service_name="media_service",
            settings_tab_factory=lambda ctx: MediaSettingsTab(),
            settings_tab_id="media",
            supports_hot_reload=False,
            reload_package="modules.media",
        ),
        replace=True,
    )

    host.register_plugin(
        ModulePlugin(
            module_id="youtube",
            view_factory=lambda ctx: WebAppView(
                spec=WebAppSpec(
                    module_id="youtube",
                    default_url=service_urls.get("youtube", "https://www.youtube.com"),
                    title_key="media.header.youtube",
                    source_name="YouTube",
                ),
                media_service=ctx.get_service("media_service") or host.ensure_service("media"),
                parent=parent,
            ),
            settings_tab_id="media",
            supports_hot_reload=False,
            reload_package="modules.media",
        ),
        replace=True,
    )

    host.register_plugin(
        ModulePlugin(
            module_id="youtube_music",
            view_factory=lambda ctx: WebAppView(
                spec=WebAppSpec(
                    module_id="youtube_music",
                    default_url=service_urls.get("youtube_music", "https://music.youtube.com"),
                    title_key="media.header.youtube_music",
                    source_name="YouTube Music",
                ),
                media_service=ctx.get_service("media_service") or host.ensure_service("media"),
                parent=parent,
            ),
            settings_tab_id="media",
            supports_hot_reload=False,
            reload_package="modules.media",
        ),
        replace=True,
    )

    host.register_plugin(
        ModulePlugin(
            module_id="twitch",
            view_factory=lambda ctx: WebAppView(
                spec=WebAppSpec(
                    module_id="twitch",
                    default_url=service_urls.get("twitch", "https://www.twitch.tv"),
                    title_key="media.header.twitch",
                    source_name="Twitch",
                ),
                media_service=ctx.get_service("media_service") or host.ensure_service("media"),
                parent=parent,
            ),
            settings_tab_id="media",
            supports_hot_reload=False,
            reload_package="modules.media",
        ),
        replace=True,
    )

    # 2. Telemetry (SensorsView + TelemetrySettingsTab)
    host.register_plugin(
        ModulePlugin(
            module_id="telemetry",
            view_factory=lambda ctx: SensorsView(parent),
            settings_tab_factory=lambda ctx: TelemetrySettingsTab(),
            settings_tab_id="telemetry",
            supports_hot_reload=False,
            reload_package="modules.telemetry",
        ),
        replace=True,
    )

    # 3. Audio (AudioManager сервис + AudioMixerView + AudioSettingsTab)
    host.register_plugin(
        ModulePlugin(
            module_id="audio",
            service_factory=_create_audio_manager,
            service_name="audio_manager",
            view_factory=lambda ctx: AudioMixerView(
                parent=parent,
                audio_manager=ctx.get_service("audio_manager") or host.ensure_service("audio"),
            ),
            settings_tab_factory=lambda ctx: AudioSettingsTab(),
            settings_tab_id="audio",
            supports_hot_reload=True,
            reload_package="modules.audio",
        ),
        replace=True,
    )

    # 4. DuckDeck (DeckView + DeckSettingsTab с audio_manager и audio_devices_provider из ModuleContext)
    host.register_plugin(
        ModulePlugin(
            module_id="deck",
            view_factory=lambda ctx: DeckView(
                parent=parent,
                workspace_width=ctx.config.layout.workspace_width,
            ),
            settings_tab_factory=lambda ctx: DeckSettingsTab(
                audio_manager=ctx.get_service("audio_manager") or host.ensure_service("audio"),
                audio_devices_provider=ctx.get_service("audio_devices_provider"),
            ),
            settings_tab_id="deck",
            supports_hot_reload=True,
            reload_package="modules.deck",
        ),
        replace=True,
    )

    # 5. Peripherals (PeripheralsService + PeripheralsSettingsTab)
    host.register_plugin(
        ModulePlugin(
            module_id="peripherals",
            service_factory=_create_peripherals_service,
            service_name="peripherals_service",
            settings_tab_factory=lambda ctx: PeripheralsSettingsTab(),
            settings_tab_id="peripherals",
            supports_hot_reload=True,
            reload_package="modules.peripherals",
        ),
        replace=True,
    )

    # 6. DuckMain (SettingsTab)
    host.register_plugin(
        ModulePlugin(
            module_id="duckmain",
            settings_tab_factory=lambda ctx: DuckMainSettingsTab(),
            settings_tab_id="duckmain",
            supports_hot_reload=True,
            reload_package="modules.settings.center.duckmain_tab",
        ),
        replace=True,
    )

    if init_services:
        host.ensure_all_services()

    return host


__all__ = ["bootstrap_builtin_modules"]
