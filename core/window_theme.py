"""
Платформенные утилиты оформления окон (Win32 DWM).
"""
from __future__ import annotations

import ctypes
import sys
from typing import Any


def apply_immersive_dark_titlebar(window: Any) -> bool:
    """
    Применяет Win32 DWMWA_USE_IMMERSIVE_DARK_MODE к окну для нативного темного заголовка.
    Изолирован от сбоев платформы и безопасен для запуска на Linux/CI и в тестах.
    """
    if sys.platform != "win32":
        return False
    try:
        if not hasattr(window, "winId"):
            return False
        hwnd = int(window.winId())
        if not hwnd:
            return False

        # DWMWA_USE_IMMERSIVE_DARK_MODE:
        # 20 для Windows 11 и Windows 10 20H1+
        # 19 для Windows 10 1809 - 1909
        dwmwa_use_immersive_dark_mode = 20
        dwmwa_use_immersive_dark_mode_before_20h1 = 19

        value = ctypes.c_int(1)
        res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(dwmwa_use_immersive_dark_mode),
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        if res != 0:
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(dwmwa_use_immersive_dark_mode_before_20h1),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
        return res == 0
    except (OSError, AttributeError, Exception):
        return False


__all__ = ["apply_immersive_dark_titlebar"]
