"""
Pydantic v2 DTO для подсистемы Universal Media & SMTC Hub.
"""
from typing import Literal, Optional

from pydantic import BaseModel


class MediaTrackState(BaseModel):
    """Унифицированное состояние текущего медиа-трека."""

    title: str = ""
    artist: str = ""
    album: str = ""
    source_app: str = ""
    source_kind: Literal["embedded", "smtc"] = "smtc"
    is_playing: bool = False
    thumbnail_b64: Optional[str] = None
    position_ms: int = 0
    duration_ms: int = 0
    shuffle_active: Optional[bool] = None
    repeat_mode: Literal["none", "track", "list"] = "none"
    like_state: Literal["none", "like", "dislike"] = "none"
    can_seek: bool = False
    can_shuffle: bool = False
    can_repeat: bool = False
    can_like: bool = False


class SmtcSessionInfo(BaseModel):
    """Информация об активной системной SMTC-сессии."""

    session_id: str
    app_id: str
    display_name: str
    is_playing: bool = False
    is_current: bool = False


class WebAppSpec(BaseModel):
    """Конфигурация параметризованного веб-модуля для WebAppView."""

    module_id: str
    default_url: str
    title_key: str
    source_name: str
    custom_title: Optional[str] = None
