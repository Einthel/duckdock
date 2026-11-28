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


class SmtcSessionInfo(BaseModel):
    """Информация об активной системной SMTC-сессии."""

    session_id: str
    app_id: str
    display_name: str
    is_playing: bool = False
    is_current: bool = False
