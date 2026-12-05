"""
Совместимый re-export shim для MusicView.
Основная реализация перенесена в modules/media/music_view.py.
"""
from modules.media.music_view import MusicView, build_music_qss

__all__ = ["MusicView", "build_music_qss"]
