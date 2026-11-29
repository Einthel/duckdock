"""
Детерминированная маршрутизация подформ и генерация дефолтных параметров примитивов DuckDeck.
"""
from __future__ import annotations

from typing import Any, Optional


def resolve_subform_route(
    action_type: str, params: Optional[dict[str, Any]] = None
) -> tuple[int, str, dict[str, Any]]:
    """
    Прямая детерминированная маршрутизация подформ инспектора (0..7 для 8 примитивов, 8 для unconfigured).
    """
    raw = (action_type or "").strip().lower().replace(" ", "_")
    p: dict[str, Any] = dict(params) if params else {}

    if raw in ("unconfigured", "none", ""):
        return 8, "unconfigured", p

    if raw in ("hotkey", "shortcut", "hotkey_switch"):
        if raw == "hotkey_switch":
            p.setdefault("mode", "toggle")
        return 0, "hotkey", p

    if raw in (
        "launch",
        "website",
        "open_website",
        "web",
        "url",
        "open_app",
        "open_application",
        "open_path",
        "http_request",
    ):
        if raw in ("website", "open_website", "web", "url", "http_request"):
            p.setdefault("kind", "url")
            if "url" in p and "target" not in p:
                p["target"] = p["url"]
        elif raw == "open_path":
            p.setdefault("kind", "file")
            if "path" in p and "target" not in p:
                p["target"] = p["path"]
        elif raw in ("open_app", "open_application"):
            p.setdefault("kind", "app")
            if "executable" in p and "target" not in p:
                p["target"] = p["executable"]
        return 1, "launch", p

    if raw in (
        "audio",
        "volume_control",
        "audio_device",
        "auto_software_vol",
        "master_volume_control",
        "mic_mute_control",
        "mute_audio",
        "volume_up",
        "volume_down",
        "output_device_toggle",
        "toggle_device",
    ):
        if raw in ("output_device_toggle", "toggle_device", "audio_device"):
            p.setdefault("target", "device")
            p.setdefault("command", "toggle_device")
            p.setdefault("mode", "toggle")
        elif raw == "auto_software_vol":
            p.setdefault("target", "focus_app")
            p.setdefault("command", "toggle_mute")
        elif raw in ("master_volume_control", "mute_audio"):
            p.setdefault("target", "master")
            p.setdefault("command", "toggle_mute")
        elif raw == "mic_mute_control":
            p.setdefault("target", "mic")
            p.setdefault("command", "toggle_mute")
        elif raw == "volume_up":
            p.setdefault("target", "master")
            p.setdefault("command", "volume_up")
        elif raw == "volume_down":
            p.setdefault("target", "master")
            p.setdefault("command", "volume_down")
        return 2, "audio", p

    if raw in ("media", "multimedia", "media_control"):
        return 3, "media", p

    if raw in ("text", "text_macro", "macro_text", "paste_text"):
        return 4, "text", p

    if raw in (
        "system",
        "system_command",
        "screenshot",
        "close_window",
        "dimmer",
        "toggle_dimmer",
        "lock_pc",
        "lock_workstation",
        "sleep_display",
    ):
        if raw == "screenshot":
            p.setdefault("command", "screenshot")
        elif raw == "close_window":
            p.setdefault("command", "close_window")
        elif raw in ("dimmer", "toggle_dimmer"):
            p.setdefault("command", "toggle_dimmer")
        elif raw in ("lock_pc", "lock_workstation"):
            p.setdefault("command", "lock_workstation")
        elif raw == "sleep_display":
            p.setdefault("command", "sleep_display")
        return 5, "system", p

    if raw in ("deck_nav", "navigation", "prev_page", "next_page", "goto_page", "folder_back"):
        if raw in ("prev_page", "next_page", "goto_page", "folder_back"):
            p.setdefault("target", raw)
        return 6, "deck_nav", p

    if raw in ("macro", "multi_action", "multi_action_switch"):
        return 7, "macro", p

    return 8, "unconfigured", p


def default_params_for_type(action_key: Optional[str]) -> dict[str, Any]:
    """Возвращает эталонные дефолтные параметры для 8 базовых примитивов."""
    key = (action_key or "").strip().lower()
    if key == "hotkey":
        return {"mode": "press", "keys": [], "toggle_keys": []}
    if key == "launch":
        return {"kind": "app", "target": ""}
    if key == "audio":
        return {"target": "master", "command": "toggle_mute", "step_percent": 5}
    if key == "media":
        return {"command": "play_pause"}
    if key == "text":
        return {"text": "", "send_enter": False}
    if key == "system":
        return {"command": "toggle_dimmer"}
    if key == "deck_nav":
        return {"target": "next_page"}
    if key == "macro":
        return {"steps": [], "delay_ms": 50}
    return {}
