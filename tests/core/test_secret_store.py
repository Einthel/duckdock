"""
Unit-тесты для core/secret_store.py (Windows DPAPI, изоляция и миграция из config.json).
"""
import pytest

from core.config_schema import AppConfig, load_config, save_config
from core.secret_store import (
    YANDEX_MUSIC_TOKEN_KEY,
    delete_secret,
    has_secret,
    load_secret,
    migrate_yandex_token_from_config,
    save_secret,
)


@pytest.mark.unit
@pytest.mark.win32
def test_secret_store_dpapi_roundtrip_and_encryption(tmp_path):
    secrets_file = tmp_path / "secrets.dpapi"
    secret = "y0_DPAPI_TEST_SECRET_123456"

    assert has_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) is False
    assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == ""

    assert save_secret(YANDEX_MUSIC_TOKEN_KEY, secret, secrets_path=secrets_file) is True
    assert secrets_file.exists()
    # В файле на диске секрет не должен храниться в открытом виде
    assert secret.encode("utf-8") not in secrets_file.read_bytes()

    assert has_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) is True
    assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == secret

    assert delete_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) is True
    assert has_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) is False
    assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == ""


@pytest.mark.unit
@pytest.mark.win32
def test_secret_store_corrupted_file_returns_empty(tmp_path):
    secrets_file = tmp_path / "corrupted.dpapi"
    secrets_file.write_bytes(b"not_a_valid_dpapi_blob")

    assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == ""
    assert has_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) is False


@pytest.mark.unit
@pytest.mark.win32
def test_migrate_yandex_token_from_config_clears_json(tmp_path):
    cfg_file = tmp_path / "config.json"
    secrets_file = tmp_path / "secrets.dpapi"

    cfg = AppConfig()
    cfg.media.yandex_music_token = "y0_LEGACY_PLAINTEXT_TOKEN"
    save_config(cfg, cfg_file)

    migrated = migrate_yandex_token_from_config(
        config_path=cfg_file,
        secrets_path=secrets_file,
    )
    assert migrated == "y0_LEGACY_PLAINTEXT_TOKEN"
    assert load_secret(YANDEX_MUSIC_TOKEN_KEY, secrets_path=secrets_file) == "y0_LEGACY_PLAINTEXT_TOKEN"

    reloaded_cfg = load_config(cfg_file)
    assert reloaded_cfg.media.yandex_music_token == ""
