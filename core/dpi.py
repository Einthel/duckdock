"""
Инициализация Per-Monitor DPI Awareness V2 в Windows 10/11.
Должна вызываться до создания QApplication.
"""
import sys
import ctypes

# Значение DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 в WinUser.h: ((DPI_AWARENESS_CONTEXT)-4)
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4

def init_dpi_awareness() -> bool:
    """
    Установить режим Per-Monitor DPI Awareness V2 для корректной работы координат 800x600.
    Возвращает True в случае успеха, False при ошибке или на не-Windows системах.
    """
    if sys.platform != "win32":
        return False

    # 1. Попытка через user32.SetProcessDpiAwarenessContext (Windows 10 1703+)
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            result = user32.SetProcessDpiAwarenessContext(
                ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
            )
            if result:
                return True
    except Exception as e:
        print(f"[!] Предупреждение SetProcessDpiAwarenessContext: {e}")

    # 2. Fallback через shcore.SetProcessDpiAwareness (Windows 8.1 / 10 early)
    try:
        shcore = ctypes.windll.shcore
        if hasattr(shcore, "SetProcessDpiAwareness"):
            # 2 = PROCESS_PER_MONITOR_DPI_AWARE
            hr = shcore.SetProcessDpiAwareness(2)
            return hr == 0
    except Exception as e:
        print(f"[!] Предупреждение SetProcessDpiAwareness: {e}")

    # 3. Fallback через старый user32.SetProcessDPIAware (Windows Vista+)
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "SetProcessDPIAware"):
            return bool(user32.SetProcessDPIAware())
    except Exception as e:
        print(f"[!] Предупреждение SetProcessDPIAware: {e}")

    return False


def get_dpi_awareness_status() -> str:
    """
    Вернуть текущий статус Per-Monitor DPI Awareness без побочных эффектов.
    Безопасно на не-Windows системах.
    """
    if sys.platform != "win32":
        return "Non-Windows"

    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "GetThreadDpiAwarenessContext") and hasattr(
            user32, "AreDpiAwarenessContextsEqual"
        ):
            user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.AreDpiAwarenessContextsEqual.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            user32.AreDpiAwarenessContextsEqual.restype = ctypes.c_bool
            ctx = user32.GetThreadDpiAwarenessContext()
            if ctx:
                contexts = (
                    (-4, "Per-Monitor V2"),
                    (-3, "Per-Monitor Aware"),
                    (-2, "System Aware"),
                    (-1, "Unaware"),
                    (-5, "Unaware (GDI Scaled)"),
                )
                for val, label in contexts:
                    if user32.AreDpiAwarenessContextsEqual(ctx, ctypes.c_void_p(val)):
                        return label
    except Exception:
        pass

    try:
        shcore = ctypes.windll.shcore
        if hasattr(shcore, "GetProcessDpiAwareness"):
            awareness = ctypes.c_int(0)
            hr = shcore.GetProcessDpiAwareness(0, ctypes.byref(awareness))
            if hr == 0:
                return {
                    0: "Unaware",
                    1: "System Aware",
                    2: "Per-Monitor Aware",
                }.get(awareness.value, f"Unknown ({awareness.value})")
    except Exception:
        pass

    return "Unknown"
