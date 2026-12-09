"""İzole prova test URL'si kurulum sırından türer. Sahte sır yazılmaz."""

from pathlib import Path

import pytest

from tests.conftest import _retarget_database, ensure_test_urls


def test_sira_yoksa_acik_hata(tmp_path: Path):
    with pytest.raises(RuntimeError) as raised:
        ensure_test_urls(tmp_path, {})
    assert "Sahte sır yazılmadı" in str(raised.value)
    assert "mdorm_dev" not in str(raised.value)


def test_kurulum_sirindan_mdorm_test_turer(tmp_path: Path):
    secret = tmp_path / "secrets" / "mdorm-dev.env"
    secret.parent.mkdir()
    secret.write_text(
        "MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:gizli@127.0.0.1:55572/mdorm_dev\n"
        "MDORM_DATABASE_URL_OWNER=postgresql+psycopg://mdorm_owner:gizli@127.0.0.1:55572/mdorm_dev\n",
        encoding="utf-8",
    )
    env = {"MDORM_INSTALL_ROOT": str(tmp_path)}
    ensure_test_urls(tmp_path / "paket-yok", env)
    assert env["MDORM_TEST_DATABASE_URL"].endswith("/mdorm_test")
    assert env["MDORM_TEST_DATABASE_URL_OWNER"].endswith("/mdorm_test")
    assert ":55572/" in env["MDORM_TEST_DATABASE_URL_OWNER"]
    assert _retarget_database("postgresql://u:p@h:1/mdorm_dev", "mdorm_test").endswith("/mdorm_test")
