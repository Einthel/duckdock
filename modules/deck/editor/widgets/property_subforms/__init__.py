"""
Подформы параметров действий инспектора свойств кнопки DuckDeck.
"""
from modules.deck.editor.widgets.property_subforms.audio_media_subforms import (
    AudioSubform,
    MediaSubform,
)
from modules.deck.editor.widgets.property_subforms.color_accent_picker import ColorAccentPicker
from modules.deck.editor.widgets.property_subforms.constants import (
    ACCENT_COLORS,
    ACTION_PRIMITIVE_KEYS,
    AUDIO_CATEGORY_KEYS,
    AUDIO_DEVICE_MODE_KEYS,
    CLICK_SOUND_KEYS,
    HOTKEY_MODE_KEYS,
    LAUNCH_KIND_KEYS,
    MEDIA_COMMAND_KEYS,
    SCREENSHOT_TARGET_KEYS,
    STATUS_SOURCE_KEYS,
    SYSTEM_COMMAND_KEYS,
    VOLUME_ACTION_KEYS,
    VOLUME_TARGET_KEYS,
    _format_keys_list,
    _parse_keys_list,
)
from modules.deck.editor.widgets.property_subforms.input_subforms import (
    HotkeySubform,
    LaunchSubform,
    TextSubform,
)
from modules.deck.editor.widgets.property_subforms.routing import (
    default_params_for_type,
    resolve_subform_route,
)
from modules.deck.editor.widgets.property_subforms.system_deck_subforms import (
    DeckNavSubform,
    MacroSubform,
    SystemSubform,
    UnconfiguredSubform,
)

# Семантические псевдонимы
PathUrlSubform = LaunchSubform
MultimediaSubform = MediaSubform
TextMacroSubform = TextSubform
NoParamsSubform = MacroSubform

__all__ = [
    "ACCENT_COLORS",
    "ACTION_PRIMITIVE_KEYS",
    "STATUS_SOURCE_KEYS",
    "CLICK_SOUND_KEYS",
    "HOTKEY_MODE_KEYS",
    "LAUNCH_KIND_KEYS",
    "AUDIO_CATEGORY_KEYS",
    "VOLUME_TARGET_KEYS",
    "VOLUME_ACTION_KEYS",
    "AUDIO_DEVICE_MODE_KEYS",
    "MEDIA_COMMAND_KEYS",
    "SYSTEM_COMMAND_KEYS",
    "SCREENSHOT_TARGET_KEYS",
    "_parse_keys_list",
    "_format_keys_list",
    "ColorAccentPicker",
    "HotkeySubform",
    "LaunchSubform",
    "AudioSubform",
    "MediaSubform",
    "TextSubform",
    "SystemSubform",
    "DeckNavSubform",
    "MacroSubform",
    "UnconfiguredSubform",
    "PathUrlSubform",
    "MultimediaSubform",
    "TextMacroSubform",
    "NoParamsSubform",
    "resolve_subform_route",
    "default_params_for_type",
]
