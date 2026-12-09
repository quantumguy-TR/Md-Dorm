"""0.1.95: boş gövde 422 ve 0028 mükerrer öneri duruşu."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ROOT = Path = __import__("pathlib").Path
ROOT = Path(__file__).resolve().parents[1]
BOS_500 = (
    "/v1/anaveri/kritik-tarihler",
    "/v1/anaveri/teminat-baglari",
    "/v1/customer-packs",
    "/v1/legal-holds",
    "/v1/merges",
    "/v1/org-units",
    "/v1/org-units/succession",
    "/v1/products/ornek/categories",
)


def test_bos_govde_sekiz_uc_422(client):
    from tests.test_anaveri_hukuk import headers

    note = (ROOT / "docs" / "DEGISIKLIK-0.1.95.md").read_text(encoding="utf-8")
    for path in BOS_500:
        assert path.replace("/ornek", "/{product_id}") in note or path in note
        response = client.post(path, headers=headers(client, "POZ-MDM-UZMAN-01"), json={})
        assert response.status_code == 422, (path, response.status_code, response.text)
        assert response.json()["kod"] == "BICIM"


def test_mukerrer_acik_oneri_gocu_0027_de_kalir(tmp_path):
    """Taze PG16 kümesi. Önceki göç veritabanına dayanmaz."""
    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, start_postgres, stop_postgres, unix_socket_clause
    from mdorm.yerinde import kaydet_dogrulanmis_prova, packaged_head, prova_uygun

    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    import socket
    import subprocess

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
    sock_clause, sock_dir = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    name = "mdorm_prova_096"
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
        command.upgrade(config, "0027_nexus_dikey")
        engine = create_engine(owner)
        with engine.begin() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0027_nexus_dikey"
            now = datetime.now(timezone.utc)
            for index in (1, 2):
                conn.execute(
                    text(
                        """
                        INSERT INTO change_request (
                          id, entity_type, change_type, critical, payload, channel,
                          requested_by, requested_by_position, last_modified_by, status,
                          kkdm_package_id, source, created_at, updated_at
                        ) VALUES (
                          :id, 'kural_oneri', 2, false, CAST(:payload AS jsonb), 'API',
                          'svc-nexus', 'POZ-SVC-NEXUS', 'svc-nexus', 'ONAY_BEKLIYOR',
                          'mukerrer', 'NEXUS_ONERI', :now, :now
                        )
                        """
                    ),
                    {"id": f"mukerrer-{index}", "payload": '{"karar_id":"aabbccddeeff"}', "now": now},
                )
        prova = tmp_path / "yerinde-prova.json"
        red = kaydet_dogrulanmis_prova(
            prova,
            yedek_sha256="a" * 64,
            yedek_adi="db-taze.dump.aes",
            yedek_zamani=now.isoformat(),
            veritabani="mdorm_restore_096",
            klon_alembic="0027_nexus_dikey",
            bos_kapsam=None,
            now=now.isoformat(),
        )
        assert red["uygun"] is False and red["kod"] == "GOC" and not prova.exists()
        with pytest.raises(Exception) as caught:
            command.upgrade(config, "head")
        assert "mukerrer karar kimligi" in str(caught.value)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0027_nexus_dikey"
        eski = prova_uygun(
            {
                "yedek_sha256": "a" * 64,
                "yedek_adi": "db-eski.dump.aes",
                "yedek_zamani": "2020-01-01T00:00:00+00:00",
                "paket_sha256": "b" * 64,
                "veritabani": "mdorm_restore_096",
                "alembic": packaged_head(),
                "goc": True,
                "bos_kapsam": {"lokasyon_sayisi": 0, "lokasyon_kodlari": [], "org_sayisi": 0, "org_kodlari": []},
            },
            "a" * 64,
            now.isoformat(),
        )
        assert eski["kod"] == "ZAMAN"
        engine.dispose()
    finally:
        stop_postgres(pg_ctl, data)
        from tests.pg_lab import remove_socket_dir

        remove_socket_dir(sock_dir)
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
        else:
            os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
