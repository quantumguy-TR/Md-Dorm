"""0.1.100: sürüm onayı, yasak ad ve 0.1.98 çift yayın göçü."""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]


def _baslik(client, pozisyon: str) -> dict:
    from ulid import ULID

    from mdorm.security import fixture_by_position

    token = client.app.state.tokens.issue(fixture_by_position(pozisyon), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def test_yayinlanmis_adin_yeni_surumu_onaylanir(client):
    acik = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "Kalem", "tip": "metin", "zorunlu": False},
    )
    assert acik.status_code == 202, acik.text
    onay = client.post(
        f"/v1/approvals/{acik.json()['gorev']}/decision",
        headers=_baslik(client, "POZ-MDM-KONTROL-01"),
        json={"decision": "ONAY", "reason": "ilk surum"},
    )
    assert onay.status_code == 200 and onay.json()["durum"] == "YAYIN"
    ikinci = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "Kalem", "tip": "metin", "zorunlu": False},
    )
    assert ikinci.status_code == 202, ikinci.text
    assert ikinci.json()["surum"] == 2
    onay2 = client.post(
        f"/v1/approvals/{ikinci.json()['gorev']}/decision",
        headers=_baslik(client, "POZ-MDM-KONTROL-01"),
        json={"decision": "ONAY", "reason": "ikinci surum"},
    )
    assert onay2.status_code == 200, onay2.text
    assert onay2.json()["gorev_durumu"] == "ONAYLANDI"
    buyuk = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "KALEM", "tip": "metin", "zorunlu": False},
    )
    assert buyuk.status_code == 202 and buyuk.json()["surum"] == 3
    bekleyen = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "kalem", "tip": "metin", "zorunlu": False},
    )
    assert bekleyen.status_code == 409 and bekleyen.json()["kod"] == "MUKERRER"


def test_yasak_ad_ve_mesru_ad(client):
    from mdorm.katalog import _yasak_anahtar

    reddedilen = (
        "P.R.M 01",
        "V.K.N.",
        "T.C.K.N",
        "p-r-m",
        "P\u200bRM",
        "PRM01",
        "VKNNo",
        "Esikdeger",
        "Eşikler",
        "Kredi eşiği",
        "Onay pozisyonu",
        "Ödemeler",
        "РRM",
    )
    for ad in reddedilen:
        assert _yasak_anahtar(ad), ad
        cevap = client.post(
            "/v1/oznitelikler",
            headers=_baslik(client, "POZ-MDM-UZMAN-01"),
            json={"alan_ad": "Finans", "ad": ad, "tip": "metin", "zorunlu": False},
        )
        assert cevap.status_code == 422 and cevap.json()["kod"] == "PARAMETRE", ad
    for ad in ("Teminat Mektupları", "Canlı Maliyet", "Kalite", "Nakliye", "Online Tahsilat", "Grup Yönetim", "İpotek", "Rota", "Bordro", "Fiyatlama Ağacı"):
        assert not _yasak_anahtar(ad), ad


def test_098_cift_yayin_gocu_durur_ve_prova_yazilmaz(tmp_path):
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
    assert init.returncode == 0, init.stderr[-300:]
    clause, sock_dir = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    name = "mdorm_goc_098"
    owner = f"postgresql+psycopg://mdorm_owner:{password}@127.0.0.1:{port}/{name}"
    config = Config(str(ROOT / "alembic.ini"))
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_DATABASE_URL_OWNER"] = owner
    os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
    log = tmp_path / "pg.log"
    prova = tmp_path / "yerinde-prova.json"
    try:
        assert start_postgres(pg_ctl, data, log).returncode == 0
        def sql(statement, database="postgres"):
            done = subprocess.run(
                [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", database, "-v", "ON_ERROR_STOP=1", "-c", statement],
                env={**os.environ, "PGPASSWORD": password},
                capture_output=True,
                text=True,
                check=False,
            )
            assert done.returncode == 0, done.stderr[-300:]
        sql(f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{password}'")
        sql(f"CREATE ROLE mdorm_app LOGIN PASSWORD '{password}'")
        sql("CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        sql("GRANT mdorm_app TO mdorm_loader")
        sql("GRANT mdorm_loader TO mdorm_owner")
        sql(f"CREATE DATABASE {name} OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for extension in ("pg_trgm", "unaccent", "btree_gist"):
            sql(f"CREATE EXTENSION IF NOT EXISTS {extension}", name)
        command.upgrade(config, "0030_oznitelik_kilit")
        engine = create_engine(owner)
        with engine.begin() as conn:
            alan = conn.execute(text("SELECT id FROM alan_karti LIMIT 1")).scalar()
            for surum, kimlik in ((1, "cift-a"), (2, "cift-b")):
                conn.execute(
                    text(
                        """
                        INSERT INTO oznitelik_tanimi (
                          id, alan_karti_id, ad, tip, zorunluluk, dogrulama, kaynak, durum, surum,
                          talep_eden, talep_pozisyon, created_at
                        ) VALUES (
                          :id, :alan, 'Ayni Ad', 'metin', 'istege_bagli', 'yok', 'talep', 'YAYIN', :surum,
                          'biri', 'POZ', CURRENT_TIMESTAMP
                        )
                        """
                    ),
                    {"id": kimlik, "alan": alan, "surum": surum},
                )
        with pytest.raises(Exception) as durdu:
            command.upgrade(config, "head")
        assert "ayni adin birden fazla yayin satiri" in str(durdu.value)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0030_oznitelik_kilit"
        assert not prova.exists()
        goc = (ROOT / "deploy" / "windows" / "Goc-MDORM.ps1").read_text(encoding="utf-8-sig")
        assert "Göç başarısız." in goc and "Stderr" in goc
        engine.dispose()
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
        else:
            os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
