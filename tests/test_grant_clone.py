"""Baştaki kopyada 02_grant_app.sql yetkiyi yeniden verir. Elle GRANT yoktur."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from mdorm.config import Settings
from mdorm.cutover import ATTEST_SQL
from mdorm.grants import expected_privileges, grant_report
from mdorm.main import create_app
from mdorm.taxonomy import import_taxonomy
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
from tests.test_belge import _contract, _party, _sample, headers

PASSWORD = "lab-not-a-production-secret"
ROOT = Path(__file__).resolve().parents[1]
COPY = "mdorm_restore_g134"


def _port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _engine(url: str):
    return create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1), pool_pre_ping=True)


def _quiet(text_value: str) -> str:
    return (text_value or "").replace(PASSWORD, "***")[-800:]


def test_yetki_listesi_0010_ve_delete_yok():
    items = expected_privileges()
    tables = {item[1] for item in items}
    assert {"contract_document", "contract_blob", "field_decision", "field_proposal", "clm_field_map", "contract_card", "signature_snapshot"} <= tables
    assert all(item[-1] != "DELETE" for item in items)
    columns = {item[2] for item in items if item[0] == "column" and item[1] == "contract_document"}
    assert columns == {"text_layer", "page_count", "ocr_status"}


def test_bastaki_kopya_grant_sonrasi_yukleme(tmp_path: Path):
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _port()
    data = tmp_path / "pgdata"
    sock_clause, sock_dir = unix_socket_clause()
    pw = tmp_path / "pw"
    pw.write_text(PASSWORD, encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, _quiet(init.stderr)
    conf = data / "postgresql.conf"
    conf.write_text(
        conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n",
        encoding="utf-8",
    )
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    log = tmp_path / "pg.log"
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    admin = None
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, _quiet(log.read_text(encoding="utf-8", errors="replace"))
        admin = _engine(f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/postgres")
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("CREATE ROLE mdorm_app LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("GRANT mdorm_app TO mdorm_loader"))
            conn.execute(text("GRANT mdorm_loader TO mdorm_owner"))
            conn.execute(
                text(
                    """
                    CREATE DATABASE mdorm_restore_g134
                      OWNER mdorm_owner
                      TEMPLATE template0
                      ENCODING 'UTF8'
                      LOCALE_PROVIDER icu
                      ICU_LOCALE 'tr-TR'
                    """
                )
            )
        copy_admin = _engine(f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/{COPY}")
        with copy_admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        attest = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", COPY, "-v", "ON_ERROR_STOP=1"],
            input=ATTEST_SQL,
            text=True,
            env={**os.environ, "PGPASSWORD": PASSWORD},
            capture_output=True,
            check=False,
        )
        assert attest.returncode == 0, _quiet(attest.stderr)
        env = os.environ.copy()
        env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/{COPY}"
        env["MDORM_MIGRATION_MODE"] = "klon"
        env["MDORM_MIGRATION_DATABASE"] = COPY
        env["MDORM_MIGRATION_PORT"] = str(port)
        env["MDORM_MIGRATION_DATA_DIRECTORY"] = str(data)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        env.pop("PGPASSWORD", None)
        upgraded = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert upgraded.returncode == 0, _quiet((upgraded.stderr or "") + (upgraded.stdout or ""))
        owner = _engine(f"postgresql://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/{COPY}")
        with owner.begin() as conn:
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            conn.execute(text("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM mdorm_app"))
        from mdorm.yerinde import packaged_head

        assert version == packaged_head()
        app_url = f"postgresql+psycopg://mdorm_app:{PASSWORD}@127.0.0.1:{port}/{COPY}"
        missing = grant_report(app_url)
        assert missing["uygun"] is False and missing["kod"] == "GRANT_EKSIK"
        assert any(item.startswith("contract_document") for item in missing["eksik"])
        assert "02_grant_app.sql" in missing["mesaj"]
        applied = subprocess.run(
            [
                psql,
                "-h",
                "127.0.0.1",
                "-p",
                str(port),
                "-U",
                "mdorm_owner",
                "-d",
                COPY,
                "-v",
                "ON_ERROR_STOP=1",
                "-v",
                f"mdorm_grant_database={COPY}",
                "-v",
                "mdorm_grant_mode=klon",
                "-f",
                str(ROOT / "deploy" / "sql" / "02_grant_app.sql"),
            ],
            env={**os.environ, "PGPASSWORD": PASSWORD},
            capture_output=True,
            text=True,
            check=False,
        )
        assert applied.returncode == 0, _quiet(applied.stderr)
        ready = grant_report(app_url)
        assert ready["uygun"] is True and ready["kod"] == "GRANT" and ready["eksik"] == [], ready["eksik"]
        with owner.begin() as conn:
            denied = conn.execute(text("SELECT has_table_privilege('mdorm_app', 'contract_document', 'DELETE')")).scalar()
            column = conn.execute(text("SELECT has_column_privilege('mdorm_app', 'contract_document', 'text_layer', 'UPDATE')")).scalar()
        assert denied is False and column is True
        with Session(owner) as session:
            _party(session, "sirket-a", "702")
            _contract(session, "sz-pdf", "sirket-a")
            import_taxonomy(session)
            session.commit()
        blobs = tmp_path / "blobs"
        settings = Settings(
            env="DEV",
            host="127.0.0.1",
            port=17641,
            database_url=app_url,
            allow_synthetic_oidc=True,
            bind_non_loopback=False,
            logo_write_enabled=False,
            external_live_calls=False,
            blob_root=str(blobs),
            karar_bilet="",
            karar_bilet_dosya=None,
        )
        app = create_app(settings)
        pdf = _sample(sentetik_vkn(), sentetik_tckn(), "1234567890123456")
        with TestClient(app) as client:
            own = headers(client, "POZ-MDM-UZMAN-01")
            uploaded = client.post(
                "/v1/sozlesmeler/sz-pdf/belgeler",
                files={"dosya": ("sozlesme.pdf", pdf, "application/pdf")},
                data={"veri_sinifi": "TICARI"},
                headers=own,
            )
            assert uploaded.status_code == 200, uploaded.text
            document = uploaded.json()["id"]
            parsed = client.post(f"/v1/sozlesmeler/belgeler/{document}/ayristir", headers=own)
            assert parsed.status_code == 200 and parsed.json()["karar"] is False
            suggestions = client.get("/v1/sozlesmeler/sz-pdf/oneriler", headers=own)
            assert suggestions.status_code == 200 and suggestions.json()["oneriler"]
            full = client.get(f"/v1/sozlesmeler/belgeler/{document}/pdf", headers=own)
            assert full.status_code == 200 and full.content.startswith(b"%PDF-")
            partial = client.get(f"/v1/sozlesmeler/belgeler/{document}/pdf", headers={**own, "Range": "bytes=0-3"})
            assert partial.status_code == 206 and partial.content == b"%PDF"
        owner.dispose()
        copy_admin.dispose()
    finally:
        if admin is not None:
            admin.dispose()
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
