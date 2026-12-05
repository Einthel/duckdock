"""
Подсистема медиа, браузерного профиля и YouTube Music для DuckDock.
"""
from modules.media.interceptor import (
    AdBlockInterceptor,
    DESKTOP_CHROME_UA,
    FIREFOX_UA,
)
from modules.media.web_profile import (
    WebProfileManager,
    MAX_DISK_CACHE_BYTES,
)
from modules.media.models import WebAppSpec
from modules.media.music_view import MusicView, build_music_qss
from modules.media.service import MediaService
from modules.media.view import MediaHubView, WebAppView, YouTubeView

__all__ = [
    "AdBlockInterceptor",
    "DESKTOP_CHROME_UA",
    "FIREFOX_UA",
    "WebProfileManager",
    "MAX_DISK_CACHE_BYTES",
    "MediaService",
    "MusicView",
    "WebAppSpec",
    "WebAppView",
    "MediaHubView",
    "YouTubeView",
    "build_music_qss",
]
