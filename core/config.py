"""
Re-export Shim для обратной совместимости.
Модуль перенесен в core.config_schema.
"""
import sys
import core.config_schema as _config

globals().update({k: v for k, v in _config.__dict__.items() if not k.startswith("__")})

sys.modules[__name__] = _config
