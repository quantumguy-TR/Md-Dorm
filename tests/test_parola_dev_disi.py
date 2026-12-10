"""DEV dışı ortamda HTTPS üzerinden parola girişi OIDC olmadan açılır (10.12.2026 kararı)."""

from __future__ import annotations

import pytest

from mdorm.config import ConfigError, Settings

_DB = "postgresql+psycopg://u:p@db.example.invalid:5432/mdorm?sslmode=require"


def _ayar(**ek):
    ek.setdefault("allow_synthetic_oidc", False)
    ek.setdefault("host", "127.0.0.1")
    return Settings(env="TEST", port=8741, database_url=_DB, **ek)


def test_parola_ve_https_yeter():
    ayar = _ayar(auth_local=True, https_enabled=True)
    assert ayar.auth_local and not ayar.oidc_issuer


def test_https_yoksa_acilmaz():
    with pytest.raises(ConfigError):
        _ayar(auth_local=True, https_enabled=False)


def test_giris_yontemi_yoksa_acilmaz():
    with pytest.raises(ConfigError):
        _ayar()


def test_yarim_oidc_parolayla_ortulmez():
    with pytest.raises(ConfigError):
        _ayar(auth_local=True, https_enabled=True, oidc_issuer="http://kimlik.example.invalid")
