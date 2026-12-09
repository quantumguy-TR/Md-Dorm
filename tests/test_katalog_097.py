"""0.1.97: alan kartı meta-modeli ve 41/41a katalog. Belgede olmayan satır üretilmez."""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from mdorm.katalog import kci_kimlikleri, kaynak
from mdorm.party import utcnow
from mdorm.security import fixture_by_position

ROOT = Path(__file__).resolve().parents[1]


def _baslik(client, pozisyon: str) -> dict:
    from ulid import ULID

    from mdorm.security import fixture_by_position

    token = client.app.state.tokens.issue(fixture_by_position(pozisyon), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def test_katalog_belgedeki_satirlari_sayar(client):
    govde = kaynak()
    oge = sum(len(alan["ogeler"]) for alan in govde["alanlar"])
    kimlik = kci_kimlikleri(govde)
    ozet = client.get("/v1/katalog", headers=_baslik(client, "POZ-MDM-UZMAN-01"))
    assert ozet.status_code == 200, ozet.text
    sayim = ozet.json()
    assert sayim["alan"] == 13
    assert sayim["oznitelik"] >= oge
    assert sayim["kural"] == 10
    assert sayim["olay"] == 30
    assert sayim["kci"] == len(kimlik) == 60
    bosluk = {satir["konu"]: satir for satir in sayim["bosluk"]}
    assert bosluk["kci_kimlik"]["eksik"] == 14
    assert bosluk["oznitelik_tip"]["eksik"] == oge
    assert "belgede yok" in bosluk["kci_kimlik"]["not_metin"]
    assert bosluk["parametre_degeri"]["not_metin"].startswith("PRM")
    kurallar = client.get("/v1/kural-aileleri", headers=_baslik(client, "POZ-MDM-UZMAN-01")).json()["kurallar"]
    assert [satir["kod"] for satir in kurallar] == [f"R{no}" for no in range(1, 11)]
    assert kurallar[0]["ad"] == "Sözleşme limit kartı"
    assert kurallar[3]["ad"] == "Parametre Kataloğu (PRM) ve operasyon eşikleri"
    olaylar = client.get("/v1/olay-katalogu", headers=_baslik(client, "POZ-MDM-UZMAN-01")).json()["olaylar"]
    assert len(olaylar) == 30
    assert olaylar[0]["kod"] == "EV-CT-01" or any(satir["kod"] == "EV-KC-01" for satir in olaylar)
    assert all(satir["kod"].startswith("EV-") for satir in olaylar)
    kci = client.get("/v1/kci-kimlikleri", headers=_baslik(client, "POZ-MDM-UZMAN-01")).json()["kimlikler"]
    assert {satir["kod"] for satir in kci} == {satir["kod"] for satir in kimlik}
    assert "KCI-TKK-2" not in {satir["kod"] for satir in kci}
    kartlar = client.get("/v1/alan-kartlari", headers=_baslik(client, "POZ-MDM-UZMAN-01"))
    assert kartlar.status_code == 200 and len(kartlar.json()["alanlar"]) == 13
    assert all("\n" not in satir["ad"] and "\r" not in satir["ad"] for satir in kartlar.json()["alanlar"])
    hukuk = next(satir["ad"] for satir in kartlar.json()["alanlar"] if satir["ad"].startswith("Hukuk"))
    assert hukuk == "Hukuk ve Legal Operasyonlar (Sözleşme Yönetimi)"
    finans = client.get("/v1/oznitelikler", params={"alan_ad": "Finans"}, headers=_baslik(client, "POZ-MDM-UZMAN-01"))
    assert finans.status_code == 200
    belge = [satir for satir in finans.json()["oznitelikler"] if satir["kaynak"] == "belge"]
    assert len(belge) == 10
    assert all(satir["tip"] == "belgede yok" and satir["zorunluluk"] == "belgede yok" for satir in belge)
    with client.app.state.session_factory() as session:
        degerler = session.execute(text("SELECT code, value FROM parameter_definition ORDER BY code")).all()
    assert [satir.code for satir in degerler] == ["PRM-MDM-02", "PRM-MDM-04", "PRM-PAY-04"]
    assert all(satir.value is None for satir in degerler)


def test_yeni_oznitelik_dort_gozle_yayinlanir_ve_tabloya_sutun_eklemez(client):
    # /v1/oznitelikler/{oznitelik_id}/yayin
    with client.app.state.session_factory() as session:
        once = {
            ad: session.execute(
                text("SELECT count(*) FROM information_schema.columns WHERE table_name = :ad"),
                {"ad": ad},
            ).scalar()
            for ad in ("party", "product", "org_unit", "bank_master")
        }
    ret = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-CIFT-01"),
        json={"alan_ad": "Finans", "ad": "Sentetik tahsilat notu", "tip": "tam_sayi", "zorunlu": True, "esik": 90},
    )
    assert ret.status_code == 422 and ret.json()["kod"] == "PARAMETRE"
    acik = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-CIFT-01"),
        json={"alan_ad": "Finans", "ad": "Sentetik tahsilat notu", "tip": "tam_sayi", "zorunlu": True, "dogrulama": "bos_olamaz"},
    )
    assert acik.status_code == 202, acik.text
    kimlik = acik.json()["id"]
    kendi = client.post(f"/v1/oznitelikler/{kimlik}/yayin", headers=_baslik(client, "POZ-MDM-CIFT-01"), json={})
    assert kendi.status_code == 403 and kendi.json()["kod"] == "DORT_GOZ"
    yayin = client.post(f"/v1/oznitelikler/{kimlik}/yayin", headers=_baslik(client, "POZ-MDM-KONTROL-01"), json={})
    assert yayin.status_code == 200 and yayin.json()["durum"] == "YAYIN"
    with client.app.state.session_factory() as session:
        raw = fixture_by_position("POZ-MDM-UZMAN-01")
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
                  data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
                  requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  'sentetik-097', 'sentetik-097', 'TUZEL', 'Sentetik Taraf', 'sentetik taraf', 'TR', false, 'sentetik', 'AKTIF', 1,
                  'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
                  :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
                )
                """
            ),
            {"now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
        )
        session.commit()
    eski = client.get("/v1/oznitelikler", params={"alan_ad": "Finans"}, headers=_baslik(client, "POZ-MDM-UZMAN-01")).json()
    belge_id = next(satir["id"] for satir in eski["oznitelikler"] if satir["ad"] == "Bankalar")
    reddedildi = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": belge_id, "varlik_turu": "party", "varlik_id": "sentetik-097", "deger": "x"},
    )
    assert reddedildi.status_code == 422 and reddedildi.json()["kod"] == "BELGEDE_YOK"
    yazildi = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "sentetik-097", "deger": 12},
    )
    assert yazildi.status_code == 201, yazildi.text
    with client.app.state.session_factory() as session:
        sonra = {
            ad: session.execute(
                text("SELECT count(*) FROM information_schema.columns WHERE table_name = :ad"),
                {"ad": ad},
            ).scalar()
            for ad in once
        }
        deger = session.execute(text("SELECT deger_metin FROM oznitelik_deger WHERE id = :id"), {"id": yazildi.json()["id"]}).scalar()
    assert sonra == once
    assert deger == "12"


def test_0029_0028_uzerinde_ileri_ve_geri(tmp_path):
    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause

    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    data = tmp_path / "pgdata"
    password = "lab-not-a-production-secret"
    pw = tmp_path / "pw"
    pw.write_text(password, encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, init.stderr[-400:]
    clause, sock_dir = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    name = "mdorm_katalog_097"
    owner = f"postgresql+psycopg://mdorm_owner:{password}@127.0.0.1:{port}/{name}"
    config = Config(str(ROOT / "alembic.ini"))
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_DATABASE_URL_OWNER"] = owner
    os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
    log = tmp_path / "pg.log"
    try:
        assert start_postgres(pg_ctl, data, log).returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]

        def sql(user, database, statement):
            done = subprocess.run(
                [psql, "-h", "127.0.0.1", "-p", str(port), "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-c", statement],
                env={**os.environ, "PGPASSWORD": password},
                capture_output=True,
                text=True,
                check=False,
            )
            assert done.returncode == 0, done.stderr[-400:]

        sql("mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{password}'")
        sql("mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        sql("mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        sql("mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        sql("mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        sql("mdorm_bootstrap", "postgres", f"CREATE DATABASE {name} OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for extension in ("pg_trgm", "unaccent", "btree_gist"):
            sql("mdorm_bootstrap", name, f"CREATE EXTENSION IF NOT EXISTS {extension}")
        command.upgrade(config, "0028_kural_karar")
        engine = create_engine(owner)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0028_kural_karar"
            assert conn.execute(text("SELECT to_regclass('public.alan_karti')")).scalar() is None
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM alan_karti")).scalar() == 13
            assert conn.execute(text("SELECT count(*) FROM kural_ailesi")).scalar() == 10
            assert conn.execute(text("SELECT count(*) FROM olay_katalogu")).scalar() == 30
            assert conn.execute(text("SELECT count(*) FROM kci_kimlik")).scalar() == 60
            assert conn.execute(text("SELECT count(*) FROM party")).scalar() == 0
            assert "\n" not in "".join(conn.execute(text("SELECT ad FROM alan_karti")).scalars())
            from mdorm.yerinde import packaged_head

            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == packaged_head()
            assert conn.execute(text("SELECT to_regclass('public.altin_aday')")).scalar() is not None
        command.downgrade(config, "0036_bilet_dosya")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0036_bilet_dosya"
            assert conn.execute(text("SELECT to_regprocedure('public.mdorm_rol_var(text,text)')")).scalar() is not None
        command.downgrade(config, "0035_karar_oturum")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0035_karar_oturum"
            assert conn.execute(text("SELECT to_regprocedure('public.mdorm_rol_var(text,text)')")).scalar() is not None
        command.downgrade(config, "0034_karar_kilit")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0034_karar_kilit"
            assert conn.execute(text("SELECT to_regprocedure('public.mdorm_altin_oneri(text,text,text,text,timestamptz)')")).scalar() is not None
        command.downgrade(config, "0033_altin_aday")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0033_altin_aday"
        command.downgrade(config, "0032_surum_tekillik")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0032_surum_tekillik"
            assert conn.execute(text("SELECT to_regclass('public.altin_aday')")).scalar() is None
        command.downgrade(config, "0031_yazma_kilit")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0031_yazma_kilit"
            assert conn.execute(text("SELECT to_regclass('public.oznitelik_ad_norm_yayin')")).scalar() is not None
        command.downgrade(config, "0030_oznitelik_kilit")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0030_oznitelik_kilit"
            assert conn.execute(text("SELECT to_regclass('public.oznitelik_ad_norm_yayin')")).scalar() is None
            assert "\n" not in "".join(conn.execute(text("SELECT ad FROM alan_karti")).scalars())
        command.downgrade(config, "0029_alan_katalog")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0029_alan_katalog"
            assert "\n" in "".join(conn.execute(text("SELECT ad FROM alan_karti")).scalars())
            assert conn.execute(text("SELECT count(*) FROM kci_kimlik")).scalar() == 60
        command.upgrade(config, "head")
        with engine.connect() as conn:
            from mdorm.yerinde import packaged_head

            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == packaged_head()
            assert conn.execute(text("SELECT count(*) FROM alan_karti")).scalar() == 13
        with engine.begin() as conn:
            oznitelik = conn.execute(text("SELECT id FROM oznitelik_tanimi WHERE kaynak = 'belge' LIMIT 1")).scalar()
            conn.execute(
                text(
                    """
                    INSERT INTO oznitelik_deger (id, oznitelik_id, varlik_turu, varlik_id, deger_metin, kaydeden, kayit_zamani)
                    VALUES ('kullanici-097', :oznitelik, 'party', 'yok', '1', 'test', CURRENT_TIMESTAMP)
                    """
                ),
                {"oznitelik": oznitelik},
            )
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        with pytest.raises(Exception) as durdu:
            command.downgrade(config, "0028_kural_karar")
        assert "Yikici geri alma kapali" in str(durdu.value)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM oznitelik_deger")).scalar() == 1
        os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
        command.downgrade(config, "0028_kural_karar")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0028_kural_karar"
            assert conn.execute(text("SELECT to_regclass('public.alan_karti')")).scalar() is None
            assert conn.execute(text("SELECT to_regclass('public.kci_kimlik')")).scalar() is None
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM olay_katalogu")).scalar() == 30
        engine.dispose()
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
        else:
            os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
