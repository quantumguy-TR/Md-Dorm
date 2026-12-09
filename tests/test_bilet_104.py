"""0.1.104: bilet kurulumda, sahte imza ve geri alma yetkisi."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from mdorm.grants import DEV_BILET
from mdorm.validators import sentetik_vkn
from tests.test_altin_aday_101 import _baslik, _govde, _gonder

ROOT = Path(__file__).resolve().parents[1]


def test_sahte_imza_ve_bilet_okunamaz(client):
    engine = create_engine(client.app.state.settings.database_url)
    with engine.begin() as conn:
        try:
            conn.execute(text("SELECT gizli FROM mdorm_bilet"))
            okundu = True
        except DBAPIError:
            okundu = False
    assert okundu is False
    with engine.begin() as conn:
        try:
            conn.execute(text("SELECT mdorm_bilet_kur(:b)"), {"b": "a" * 32})
            yazdi = True
        except DBAPIError:
            yazdi = False
    assert yazdi is False
    with engine.begin() as conn:
        try:
            conn.execute(
                text("SELECT mdorm_istek_ac(:g, :i)"),
                {"g": '{"actor":"uydurma","nonce":"n","pozisyon":"P","roller":["ANA_VERI_BIRIMI"],"zaman":1}', "i": "0" * 64},
            )
            gecti = True
        except DBAPIError:
            gecti = False
    assert gecti is False
    with engine.begin() as conn:
        try:
            conn.execute(text("UPDATE oznitelik_tanimi SET talep_eden = 'baska' WHERE talep_eden IS NOT NULL"))
            degisti = "yazildi"
        except DBAPIError as exc:
            degisti = str(exc.orig)
    assert "talep eden degismez" in degisti
    assert client.app.state.settings.karar_bilet != DEV_BILET
    assert len(client.app.state.settings.karar_bilet) >= 32


def test_baslat_sahipsiz_surec_onaylar(client):
    env = os.environ.copy()
    env.pop("MDORM_DATABASE_URL_OWNER", None)
    env.pop("MDORM_KARAR_BILET", None)
    port = "18783"
    env["MDORM_PORT"] = port
    env["MDORM_HOST"] = "127.0.0.1"
    proc = subprocess.Popen([sys.executable, "-m", "mdorm.cli", "serve"], env=env, cwd=str(ROOT))
    try:
        saglik = None
        for _ in range(40):
            try:
                saglik = httpx.get(f"http://127.0.0.1:{port}/v1/health", timeout=0.5)
                if saglik.status_code in {200, 503}:
                    break
            except httpx.HTTPError:
                time.sleep(0.25)
        assert saglik is not None and saglik.status_code == 200, getattr(saglik, "text", "")
        assert saglik.json()["durum"] == "hazir"
        assert "MDORM_DATABASE_URL_OWNER" not in env
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_bilet_yoksa_saglik_503(client):
    eski = client.app.state.settings.karar_bilet
    client.app.state.settings.karar_bilet = ""
    try:
        yanit = client.get("/v1/health")
        assert yanit.status_code == 503 and yanit.json()["kod"] == "BILET_EKSIK"
    finally:
        client.app.state.settings.karar_bilet = eski


def test_rol_ayirici_ve_numara_oturumu(client):
    import hashlib
    import hmac
    import time

    from mdorm.jsonutil import canonical

    engine = create_engine(client.app.state.settings.database_url)
    with engine.begin() as conn:
        assert conn.execute(text("SELECT mdorm_rol_var('ANA_VERI_BIRIMI', 'ANA_VERI_BIRIMI')")).scalar() is True
        assert conn.execute(text("SELECT mdorm_rol_var('ANA_VERI_BIRIMI', 'ANA_VERI')")).scalar() is False
        assert conn.execute(text("SELECT mdorm_rol_var('ANA_VERI_BIRIMI', 'ANA_VERI_BIRIMI,X')")).scalar() is False
        assert conn.execute(text("SELECT mdorm_rol_var('ANA VERI', 'ANA')")).scalar() is False
    bilet = client.app.state.settings.karar_bilet
    nonce = "a" * 32
    govde = canonical({"actor": "u", "nonce": nonce, "pozisyon": "P", "roller": ["ANA_VERI_BIRIMI"], "zaman": int(time.time())})
    imza = hmac.new(bilet.encode("utf-8"), govde.encode("utf-8"), hashlib.sha256).hexdigest()
    with engine.begin() as ilk:
        ilk.execute(text("SELECT mdorm_istek_ac(:g, :i)"), {"g": govde, "i": imza})
        pid = ilk.execute(text("SELECT pg_backend_pid()")).scalar()
    diger = create_engine(client.app.state.settings.database_url)
    with diger.begin() as conn:
        try:
            conn.execute(text("SELECT mdorm_istek_ac(:g, :i)"), {"g": govde, "i": imza})
            baska = ""
        except DBAPIError as exc:
            baska = str(exc.orig)
    assert "istek kullanildi" in baska
    owner = create_engine(client.app.state.settings.database_url_owner)
    with owner.begin() as conn:
        conn.execute(text("UPDATE mdorm_istek_nonce SET olusturma = clock_timestamp() - interval '121 seconds' WHERE nonce = :n AND oturum = :p"), {"n": nonce, "p": pid})
    govde2 = canonical({"actor": "u", "nonce": nonce, "pozisyon": "P", "roller": ["ANA_VERI_BIRIMI"], "zaman": int(time.time())})
    imza2 = hmac.new(bilet.encode("utf-8"), govde2.encode("utf-8"), hashlib.sha256).hexdigest()
    with engine.connect() as conn:
        conn.execute(text("SELECT mdorm_istek_ac(:g, :i)"), {"g": govde2, "i": imza2})
        conn.rollback()


def test_yinelenen_anahtar_ve_nan_422(client):
    yanit = client.post(
        "/api/v1/taraf/altin-aday",
        content='{"yinelenenalan":1,"yinelenenalan":2}',
        headers={"content-type": "application/json", **_baslik(client, key="cift-anahtar")},
    )
    assert yanit.status_code == 422
    assert "yinelenenalan" not in yanit.text
    sayi = client.post(
        "/api/v1/taraf/altin-aday",
        content='{"a":NaN}',
        headers={"content-type": "application/json", **_baslik(client, key="nan-govde")},
    )
    assert sayi.status_code == 422
    assert "NaN" not in sayi.text


def test_ag_bilet_ile_surum(client):
    from pathlib import Path

    from mdorm.grants import bilet_dosyaya, bilet_uret

    bilet = bilet_uret()
    yol = Path(client.app.state.settings.karar_bilet_dosya).parent / "saglik.bilet"
    bilet_dosyaya(yol, bilet)
    client.app.state.settings.saglik_bilet_dosya = str(yol)
    client.app.state.settings.network_open = True
    try:
        kapali = client.get("/v1/health")
        assert kapali.json() == {"durum": "hazir"}
        assert "surum" not in kapali.text
        acik = client.get("/v1/health", headers={"X-MDORM-Yerel": bilet})
        assert acik.json()["durum"] == "hazir"
        assert acik.json()["surum"]
    finally:
        client.app.state.settings.network_open = False


def test_ag_acik_grant_yanit_vermez(client):
    owner = create_engine(client.app.state.settings.database_url_owner)
    with owner.begin() as conn:
        conn.execute(text("REVOKE SELECT ON alan_karti FROM mdorm_app"))
    client.app.state.settings.network_open = True
    try:
        yanit = client.get("/v1/health")
        assert yanit.status_code == 503
        assert yanit.content == b""
        assert "GRANT_EKSIK" not in yanit.text
    finally:
        client.app.state.settings.network_open = False
        with owner.begin() as conn:
            conn.execute(text("GRANT SELECT ON alan_karti TO mdorm_app"))


def test_ag_acik_saglik_kod_sizdirmaz(client):
    eski = client.app.state.settings.karar_bilet
    client.app.state.settings.karar_bilet = ""
    client.app.state.settings.network_open = True
    try:
        yanit = client.get("/v1/health")
        assert yanit.status_code == 503
        assert yanit.json() == {"durum": "yetkisiz"}
        assert "BILET_EKSIK" not in yanit.text
    finally:
        client.app.state.settings.network_open = False
        client.app.state.settings.karar_bilet = eski


def test_next_code_bp_disi(client):
    from datetime import datetime, timezone

    from mdorm.party import _next_code
    from mdorm.security import fixture_by_position

    raw = fixture_by_position("POZ-MDM-UZMAN-01")
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
                  data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
                  requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  'X-99', 'X-99', 'TUZEL', 'Sentetik', 'sentetik', 'TR', false, 'sentetik', 'AKTIF', 1,
                  'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
                  :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
                )
                """
            ),
            {"now": datetime.now(timezone.utc), "sub": raw["sub"], "pos": raw["position_code"]},
        )
        kod = _next_code(session)
        session.rollback()
    assert kod.startswith("BP-")
    assert "X-99" not in kod


def test_geri_alma_yeni_yetki_uc_senaryo():
    owner = os.environ["MDORM_DATABASE_URL_OWNER"]
    engine = create_engine(owner)
    grant = (ROOT / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    begin = grant.index("-- MDORM_GRANT_BODY_BEGIN")
    end = grant.index("-- MDORM_GRANT_BODY_END")
    body = grant[begin:end].split("\n", 1)[1]
    betik = (ROOT / "deploy" / "windows" / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "narrow_grant_file" not in betik
    assert betik.index("StagingRoot") < betik.index("grantKurulum") < betik.index("Invoke-MdrmGeriYetki") < betik.index("exit 2")
    assert "yerinde-geri-yetki.sql" in betik
    for senaryo in ("0033", "0035", "saglik"):
        with engine.begin() as conn:
            conn.execute(text("REVOKE SELECT ON alan_karti FROM mdorm_app"))
            conn.execute(text("DO $mdorm_geri$\nDECLARE\n  rel regclass;\nBEGIN\n" + body + "\nEND\n$mdorm_geri$;"))
            ok = conn.execute(text("SELECT has_table_privilege('mdorm_app', 'alan_karti', 'SELECT')")).scalar()
        assert ok is True, senaryo
