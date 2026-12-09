"""Etkileşimsiz indirme, hazır arşiv, özet uyuşmazlığı ve yarım durum."""

from pathlib import Path

from mdorm.pg_artifact import EDB_PG16_SHA256
from mdorm.pg_bootstrap import plan_pg_bootstrap

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "windows"


def _plan(**overrides):
    facts = dict(
        incoming_exists=True,
        incoming_is_directory=True,
        incoming_reparse=False,
        zip_exists=True,
        zip_sha256=EDB_PG16_SHA256,
        official_sha256="",
        pgdata_exists=False,
        secrets_exists=False,
        pgsql_exists=False,
        unpack_exists=False,
        unpack_entries=[],
        allow_download=True,
        archive_supplied=False,
    )
    facts.update(overrides)
    return plan_pg_bootstrap(**facts)


def test_etkilesimsiz_istek_use_basic_parsing_zorunlu():
    ortak = (ROOT / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "UseBasicParsing" in ortak
    assert "SilentlyContinue" in ortak
    assert "SkipCertificateCheck" not in ortak
    for path in ROOT.glob("*.ps1"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "Invoke-WebRequest" in line and "function Invoke-MdrmWeb" not in line:
                assert "UseBasicParsing" in line


def test_hazir_arsiv_ve_incoming_yeniden_indirilmez():
    first = _plan()
    assert first["uygun"] is True
    assert first["reuse_zip"] is True
    assert first["download_zip"] is False
    assert first["create_incoming"] is False
    assert first["fetch_official"] is True
    second = _plan(official_sha256=EDB_PG16_SHA256)
    assert second["reuse_zip"] is True
    assert second["download_zip"] is False
    assert second["extract"] is True
    assert second["initdb"] is True


def test_ozet_uyusmazsa_dosya_degistirilmez():
    report = _plan(zip_sha256="0" * 64, official_sha256=EDB_PG16_SHA256)
    assert report["uygun"] is False
    assert report["kod"] == "ARSIV_OZET"
    assert report["download_zip"] is False
    assert report["extract"] is False
    official = _plan(official_sha256="ab" * 32)
    assert official["uygun"] is False
    assert official["kod"] == "RESMI_OZET"
    assert official["extract"] is False


def test_yarim_pgdata_veya_sir_uzerine_yazilmaz():
    for flag in ("pgdata_exists", "secrets_exists", "pgsql_exists"):
        report = _plan(**{flag: True})
        assert report["uygun"] is False
        assert report["initdb"] is False
        assert report["download_zip"] is False
        assert report["remove_own_unpack"] is False
    foreign = _plan(unpack_exists=True, unpack_entries=["notlar.txt"])
    assert foreign["kod"] == "UNPACK_YABANCI"
    own = _plan(official_sha256=EDB_PG16_SHA256, unpack_exists=True, unpack_entries=["pgsql\\bin\\initdb.exe"])
    assert own["uygun"] is True
    assert own["remove_own_unpack"] is True
