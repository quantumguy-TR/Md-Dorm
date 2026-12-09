"""0.1.128. Taslak kapı sütunu ve süper kullanıcı grant yolu."""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import create_engine, text

from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_vkn
from tests.test_e2e import party_body, write
from tests.test_ilerleme_117 import _principal
from tests.test_ilerleme_123 import _katalog, _taraf


def _bearer(client, position: str, key: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def test_taslak_kapi_ve_aktivasyon_eklenemez(client):
    from mdorm.altin_aday import _istek

    koyuncu, _ = _taraf(client, "Sentetik Taslak Koyuncu", grup_ici=True)
    hedef, _ = _taraf(client, "Sentetik Taslak Hedef")
    _katalog(client)
    with client.app.state.session_factory() as session:
        actor = _principal("POZ-MDM-UZMAN-01")
        denemeler = (
            (
                "soz-kapi-128",
                "gate1, gate2, aktivasyon_party_id, aktivasyon_aday_id",
                "'GECTI', 'GECTI', NULL, NULL",
            ),
            (
                "soz-ad-128",
                "gate1, gate2, aktivasyon_party_id, aktivasyon_aday_id",
                "'BEKLIYOR', 'BEKLIYOR', :hedef, NULL",
            ),
        )
        for kimlik, sutun, deger in denemeler:
            _istek(session, actor)
            try:
                session.execute(
                    text(
                        f"""
                        INSERT INTO contract_card (
                          id, code, party_a, party_b, karsi_taraf_id, type_code, status,
                          {sutun}, valid_from, version, requested_by, requested_by_position
                        ) VALUES (
                          :id, :id, :koyuncu, :hedef, :koyuncu, 'SENTETIK', 'TASLAK',
                          {deger}, CURRENT_DATE, 1, :istek, 'POZ-MDM-UZMAN-01'
                        )
                        """
                    ),
                    {"id": kimlik, "koyuncu": koyuncu, "hedef": hedef, "istek": actor.sub},
                )
                raise AssertionError("taslak sutun yazildi")
            except Exception as exc:
                assert "kart yazilamaz" in str(getattr(exc, "orig", exc))
            session.rollback()
    acik = client.post(
        "/v1/contracts",
        json={
            "code": "soz-onaysiz-128",
            "party_a": koyuncu,
            "party_b": hedef,
            "type_code": "SENTETIK",
            "valid_from": "2026-01-01",
        },
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-onaysiz-128"),
    )
    assert acik.status_code == 201, acik.text
    kart = acik.json()["id"]
    kapi2 = client.post(
        f"/v1/contracts/{kart}/gates/KAPI2",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kapi2-onaysiz-128"),
    )
    assert kapi2.status_code == 409, kapi2.text
    assert kapi2.json()["kod"] == "DORT_GOZ"
    assert client.post(
        f"/v1/contracts/{kart}/onayla",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "onay-128"),
    ).status_code == 200
    erken = client.post(
        f"/v1/contracts/{kart}/gates/KAPI2",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kapi2-erken-128"),
    )
    assert erken.status_code == 409, erken.text
    assert client.post(
        f"/v1/contracts/{kart}/gates/KAPI1",
        headers=_bearer(client, "POZ-HUKUK-01", "kapi1-128"),
    ).status_code == 200
    tamam = client.post(
        f"/v1/contracts/{kart}/gates/KAPI2",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kapi2-tam-128"),
    )
    assert tamam.status_code == 200 and tamam.json()["status"] == "YURURLUKTE", tamam.text


def test_kredi_esigi_aralik_disi_422(client):
    for deger in ("1e140000", "1e-140000"):
        govde = party_body(sentetik_vkn())
        govde["payload"]["kredi_esik"] = deger
        yanit = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
        assert yanit.status_code == 422 and yanit.json()["kod"] == "BICIM", yanit.text


def test_superuser_0125_sonrasi_sahip_grant(tmp_path):
    from alembic import command
    from alembic.config import Config

    from tests.pg_lab import initdb_path, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
    from tests.test_geri_085 import LAB_PASSWORD

    initdb = initdb_path()
    assert initdb is not None
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    data = tmp_path / "pg"
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"],
        capture_output=True,
        text=True,
    )
    assert init.returncode == 0, (init.stderr or "")[-300:]
    clause, sock_dir = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    quoted = quote(LAB_PASSWORD, safe="")
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    betik = str(Path(__file__).resolve().parents[1] / "deploy" / "sql" / "02_grant_app.sql")
    eski = os.environ.get("MDORM_DATABASE_URL_OWNER")
    env = {**os.environ, "PGPASSWORD": LAB_PASSWORD}
    try:
        assert start_postgres(pg_ctl, data, tmp_path / "pg.log").returncode == 0

        def sql(kullanici: str, veritabani: str, komut: str) -> None:
            done = subprocess.run(
                [psql, "-h", "127.0.0.1", "-p", str(port), "-U", kullanici, "-d", veritabani, "-v", "ON_ERROR_STOP=1", "-c", komut],
                env=env,
                capture_output=True,
                text=True,
            )
            assert done.returncode == 0, (done.stderr or "")[-400:]

        sql("mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}'")
        sql("mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}'")
        sql("mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        sql("mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        sql("mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        sql("mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pgcrypto", "pg_trgm", "unaccent", "btree_gist"):
            sql("mdorm_bootstrap", "mdorm_dev", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        sahip_url = f"postgresql+psycopg://mdorm_owner:{quoted}@127.0.0.1:{port}/mdorm_dev"
        os.environ["MDORM_DATABASE_URL_OWNER"] = sahip_url
        command.upgrade(cfg, "0051_aday_ad")
        sql("mdorm_owner", "mdorm_dev", "DROP TABLE IF EXISTS mdorm_acl_kopya")
        os.environ["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_bootstrap:{quoted}@127.0.0.1:{port}/mdorm_dev"
        command.upgrade(cfg, "head")
        grant = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-v", "ON_ERROR_STOP=1", "-v", "mdorm_grant_database=mdorm_dev", "-v", "mdorm_grant_mode=yerinde", "-f", betik],
            env=env,
            capture_output=True,
            text=True,
        )
        assert grant.returncode == 0, (grant.stderr or "")[-500:]
        with create_engine(sahip_url).connect() as conn:
            sahip = conn.execute(text("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = 'mdorm_acl_kopya'")).scalar()
        assert sahip == "mdorm_owner"
    finally:
        if eski is None:
            os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
        else:
            os.environ["MDORM_DATABASE_URL_OWNER"] = eski
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
