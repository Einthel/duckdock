"""
Модуль переключения устройств воспроизведения Windows через COM-интерфейс IPolicyConfig.
Обеспечивает переключение дефолтного аудиоустройства (Наушники <-> Динамики)
без использования сторонних утилит с изоляцией COM-контекста.
"""
import logging
from ctypes import POINTER, c_int, c_int64, c_void_p
from ctypes.wintypes import DWORD, LPCWSTR
from typing import List, Optional

from modules.audio.models import AudioDeviceInfo

logger = logging.getLogger("duckdock.audio.platform.device_switcher")

try:
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
    from pycaw.pycaw import AudioUtilities
    PYCAW_AVAILABLE = True
except (ImportError, OSError, Exception):
    PYCAW_AVAILABLE = False
    AudioUtilities = None
    IUnknown = object
    GUID = None

# CLSID и IID недокументированного COM-интерфейса Windows IPolicyConfig
if PYCAW_AVAILABLE and GUID is not None:
    CLSID_PolicyConfigClient = GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
    IID_IPolicyConfig = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
else:
    CLSID_PolicyConfigClient = None
    IID_IPolicyConfig = None

# Windows Property Key для FriendlyName: {a45c254e-df1c-4efd-8020-67d146a850e0}, 14
PKEY_DEVICE_FRIENDLY_NAME = "{A45C254E-DF1C-4EFD-8020-67D146A850E0} 14"

# Роли аудиоустройств WASAPI (ERole)
ROLE_CONSOLE = 0
ROLE_MULTIMEDIA = 1
ROLE_COMMUNICATIONS = 2
ALL_ROLES = (ROLE_CONSOLE, ROLE_MULTIMEDIA, ROLE_COMMUNICATIONS)

# Флаг состояния устройства
DEVICE_STATE_ACTIVE = 1

# Префикс ID устройств вывода (eRender) и ввода (eCapture) в Windows
RENDER_DEVICE_PREFIX = "{0.0.0.00000000}."
CAPTURE_DEVICE_PREFIX = "{0.0.1.00000000}."

# Синонимы целевых ключевых слов (RU/EN) для циклического переключения устройств
_DEVICE_TARGET_ALIASES: dict[str, tuple[str, ...]] = {
    "наушники": ("наушники", "headphone", "headphones", "headset", "earphone", "earphones", "airpods"),
    "headphones": ("headphones", "headphone", "headset", "earphone", "earphones", "наушники", "airpods"),
    "headset": ("headset", "headphone", "headphones", "earphone", "earphones", "наушники", "airpods"),
    "динамики": ("динамики", "speaker", "speakers", "колонки"),
    "speakers": ("speakers", "speaker", "динамики", "колонки"),
    "колонки": ("колонки", "динамики", "speaker", "speakers"),
}


if PYCAW_AVAILABLE:
    class IPolicyConfig(IUnknown):
        """COM vtable интерфейса IPolicyConfig для Windows 10/11."""
        _iid_ = IID_IPolicyConfig
        _methods_ = [
            COMMETHOD([], HRESULT, "GetMixFormat",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["out"], POINTER(c_void_p), "ppFormat")),
            COMMETHOD([], HRESULT, "GetDeviceFormat",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], c_int, "bDefault"),
                      (["out"], POINTER(c_void_p), "ppFormat")),
            COMMETHOD([], HRESULT, "ResetDeviceFormat",
                      (["in"], LPCWSTR, "pszDeviceName")),
            COMMETHOD([], HRESULT, "SetDeviceFormat",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], c_void_p, "pEndpointFormat"),
                      (["in"], c_void_p, "pMixFormat")),
            COMMETHOD([], HRESULT, "GetProcessingPeriod",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], c_int, "bDefault"),
                      (["out"], POINTER(c_int64), "pmftDefaultPeriod"),
                      (["out"], POINTER(c_int64), "pmftMinimumPeriod")),
            COMMETHOD([], HRESULT, "SetProcessingPeriod",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], POINTER(c_int64), "pmftPeriod")),
            COMMETHOD([], HRESULT, "GetShareMode",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["out"], POINTER(c_int), "pMode")),
            COMMETHOD([], HRESULT, "SetShareMode",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], c_int, "mode")),
            COMMETHOD([], HRESULT, "GetPropertyValue",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], c_void_p, "pKey"),
                      (["out"], c_void_p, "pv")),
            COMMETHOD([], HRESULT, "SetPropertyValue",
                      (["in"], LPCWSTR, "pszDeviceName"),
                      (["in"], c_void_p, "pKey"),
                      (["in"], c_void_p, "pv")),
            COMMETHOD([], HRESULT, "SetDefaultEndpoint",
                      (["in"], LPCWSTR, "wszDeviceId"),
                      (["in"], DWORD, "eRole")),
            COMMETHOD([], HRESULT, "SetEndpointVisibility",
                      (["in"], LPCWSTR, "wszDeviceId"),
                      (["in"], c_int, "bVisible")),
        ]
else:
    IPolicyConfig = None


def _ensure_com_init() -> bool:
    """Гарантирует инициализацию COM для текущего потока. Возвращает True при успехе."""
    if PYCAW_AVAILABLE:
        try:
            hr = comtypes.CoInitialize()
            return not (isinstance(hr, int) and hr < 0)
        except Exception:
            pass
    return False


def _uninit_com(com_initialized: bool) -> None:
    """Сбалансированное освобождение COM для текущего потока."""
    if com_initialized and PYCAW_AVAILABLE:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def get_default_playback_device_id() -> Optional[str]:
    """Возвращает системный ID активного по умолчанию устройства вывода."""
    if not PYCAW_AVAILABLE or AudioUtilities is None:
        return None
    com_inited = _ensure_com_init()
    try:
        spk = AudioUtilities.GetSpeakers()
        if spk is not None:
            if hasattr(spk, "GetId"):
                return spk.GetId()
            if hasattr(spk, "id"):
                return spk.id
    except Exception as e:
        logger.debug(f"Не удалось получить ID дефолтных динамиков: {e}")
    finally:
        _uninit_com(com_inited)
    return None


def get_default_capture_device_id() -> Optional[str]:
    """Возвращает системный ID активного по умолчанию устройства ввода (микрофона)."""
    if not PYCAW_AVAILABLE or AudioUtilities is None:
        return None
    com_inited = _ensure_com_init()
    try:
        if hasattr(AudioUtilities, "GetMicrophone"):
            mic = AudioUtilities.GetMicrophone()
            if mic is not None:
                if hasattr(mic, "GetId"):
                    return mic.GetId()
                if hasattr(mic, "id"):
                    return mic.id
        enumerator = AudioUtilities.GetDeviceEnumerator()
        if enumerator is not None:
            mic_dev = enumerator.GetDefaultAudioEndpoint(1, ROLE_CONSOLE)
            if mic_dev is not None and hasattr(mic_dev, "GetId"):
                return mic_dev.GetId()
    except Exception as e:
        logger.debug(f"Не удалось получить ID дефолтного микрофона: {e}")
    finally:
        _uninit_com(com_inited)
    return None


def _enumerate_devices(prefix: str, default_id: Optional[str]) -> List[AudioDeviceInfo]:
    """
    Общий перечислитель активных аудиоустройств WASAPI по префиксу ID
    ({0.0.0.00000000}. для eRender, {0.0.1.00000000}. для eCapture).
    """
    if not PYCAW_AVAILABLE or AudioUtilities is None:
        return []

    com_inited = _ensure_com_init()
    devices_list: List[AudioDeviceInfo] = []
    try:
        raw_devices = AudioUtilities.GetAllDevices()

        for d in raw_devices:
            try:
                state_val = getattr(d.state, "value", d.state)
                if state_val != DEVICE_STATE_ACTIVE:
                    continue

                dev_id = getattr(d, "id", None)
                if not dev_id and hasattr(d, "GetId"):
                    dev_id = d.GetId()

                if not dev_id or not dev_id.startswith(prefix):
                    continue

                name = getattr(d, "FriendlyName", None)
                if not name and hasattr(d, "properties"):
                    name = d.properties.get(PKEY_DEVICE_FRIENDLY_NAME)
                if not name:
                    name = "Audio Device"

                devices_list.append(
                    AudioDeviceInfo(
                        id=dev_id,
                        name=name,
                        is_default=(dev_id == default_id),
                        state=int(state_val),
                    )
                )
            except Exception as item_err:
                logger.debug(f"Ошибка при разборе аудиоустройства: {item_err}")
                continue

    except Exception as e:
        logger.error(f"Ошибка получения списка аудиоустройств ({prefix}): {e}")
    finally:
        _uninit_com(com_inited)

    return devices_list


def get_playback_devices() -> List[AudioDeviceInfo]:
    """Возвращает список всех активных устройств воспроизведения (eRender)."""
    return _enumerate_devices(RENDER_DEVICE_PREFIX, get_default_playback_device_id())


def get_capture_devices() -> List[AudioDeviceInfo]:
    """Возвращает список всех активных устройств ввода/микрофонов (eCapture)."""
    return _enumerate_devices(CAPTURE_DEVICE_PREFIX, get_default_capture_device_id())


def switch_default_device(device_id: str) -> bool:
    """
    Устанавливает указанное аудиоустройство как дефолтное для всех ролей
    (eConsole, eMultimedia, eCommunications) через COM IPolicyConfig.
    """
    if not PYCAW_AVAILABLE or IPolicyConfig is None:
        logger.error("COM / pycaw недоступен для смены аудиоустройства")
        return False

    com_initialized = False
    try:
        hr = comtypes.CoInitialize()
        com_initialized = not (isinstance(hr, int) and hr < 0)
    except Exception:
        com_initialized = False

    try:
        policy = comtypes.CoCreateInstance(
            CLSID_PolicyConfigClient,
            IPolicyConfig,
            comtypes.CLSCTX_ALL,
        )

        for role in ALL_ROLES:
            hr = policy.SetDefaultEndpoint(device_id, role)
            if hr != 0:
                logger.warning(f"SetDefaultEndpoint role={role} returned hr={hr}")

        logger.info(f"Успешно переключено аудиоустройство по умолчанию на: {device_id}")
        return True
    except Exception as e:
        logger.error(f"Исключение при вызове IPolicyConfig.SetDefaultEndpoint: {e}")
        return False
    finally:
        if com_initialized:
            try:
                comtypes.CoUninitialize()
            except Exception:
                pass


def toggle_audio_device(targets: Optional[List[str]] = None) -> Optional[AudioDeviceInfo]:
    """
    Циклически переключает аудиоустройство между списком целевых фильтров targets
    (например ['Наушники', 'Динамики'] или ['Headset', 'Creative']).
    Если targets не передан, циклически переключает между всеми доступными устройствами.
    Возвращает информацию о вновь активированном устройстве.
    """
    devices = get_playback_devices()
    if not devices:
        logger.warning("Нет доступных активных устройств воспроизведения")
        return None

    if len(devices) == 1:
        return devices[0]

    # Определяем текущее дефолтное устройство
    current_default = next((d for d in devices if d.is_default), None)
    current_id = current_default.id if current_default else devices[0].id

    # Фильтруем устройства, если задан список целей
    candidate_devices: List[AudioDeviceInfo] = []
    if targets:
        for t in targets:
            t_lower = (t or "").strip().lower()
            if not t_lower:
                continue
            matched = [d for d in devices if t_lower in d.name.lower()]
            if not matched and t_lower in _DEVICE_TARGET_ALIASES:
                aliases = _DEVICE_TARGET_ALIASES[t_lower]
                matched = [
                    d for d in devices
                    if any(alias in d.name.lower() for alias in aliases)
                ]
            for m in matched:
                if m not in candidate_devices:
                    candidate_devices.append(m)

    # Защита от залипания на одном устройстве: если цели не найдены или совпал только
    # текущий активный выход (например, из-за локализации имени второго устройства),
    # переключаемся между всеми активными устройствами.
    if not candidate_devices or (
        len(candidate_devices) == 1
        and candidate_devices[0].id == current_id
        and len(devices) >= 2
    ):
        candidate_devices = devices

    # Находим индекс текущего устройства среди кандидатов
    curr_idx = -1
    for idx, d in enumerate(candidate_devices):
        if d.id == current_id:
            curr_idx = idx
            break

    # Следующее устройство в циклическом порядке
    next_idx = (curr_idx + 1) % len(candidate_devices)
    target_dev = candidate_devices[next_idx]

    success = switch_default_device(target_dev.id)
    if success:
        target_dev.is_default = True
        return target_dev
    return None


__all__ = [
    "CLSID_PolicyConfigClient",
    "IID_IPolicyConfig",
    "IPolicyConfig",
    "PKEY_DEVICE_FRIENDLY_NAME",
    "ROLE_CONSOLE",
    "ROLE_MULTIMEDIA",
    "ROLE_COMMUNICATIONS",
    "ALL_ROLES",
    "DEVICE_STATE_ACTIVE",
    "RENDER_DEVICE_PREFIX",
    "CAPTURE_DEVICE_PREFIX",
    "get_default_playback_device_id",
    "get_default_capture_device_id",
    "get_playback_devices",
    "get_capture_devices",
    "switch_default_device",
    "toggle_audio_device",
]
