"""0.1.105: geri alma yetkisi çalışma dosyasına yazılır ve psql ile uygulanır."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
from tests.powershell_host import write_ps1
from tests.test_geri_085 import LAB_PASSWORD, ROOT, _bos_port, _psql, _pwsh, _python_shim

SENARYO = ("0033", "0035", "0036", "dev-bilet", "saglik")


def test_bes_senaryo_ve_ikinci_deneme(tmp_path: Path):
    pwsh = _pwsh()
    initdb = initdb_path()
    if initdb is None:
        import pytest

        pytest.skip(lab_skip_message())
    port = _bos_port()
    data = tmp_path / "pgdata"
    runtime = tmp_path / "kurulum"
    _python_shim(runtime)
    sock_clause, sock_dir = unix_socket_clause()
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, (init.stderr or "")[-400:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    log = tmp_path / "pg.log"
    owner_url = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/mdorm_dev"
    paket = ROOT / "deploy" / "sql" / "02_grant_app.sql"
    paket_sha = hashlib.sha256(paket.read_bytes()).hexdigest()
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        env = os.environ.copy()
        env["PGPASSWORD"] = LAB_PASSWORD
        env["MDORM_DATABASE_URL_OWNER"] = owner_url
        env.pop("MDORM_MIGRATION_MODE", None)
        env.pop("MDORM_MIGRATION_DATABASE", None)
        upgraded = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert upgraded.returncode == 0, (upgraded.stderr or upgraded.stdout)[-500:]
        acl_yol = runtime / "backup" / "yerinde-onceki-acl.json"
        (runtime / "backup").mkdir(parents=True, exist_ok=True)
        snap = subprocess.run(
            [sys.executable, "-c", "import json,os,sys; from urllib.parse import quote; from mdorm.acl import acl_anlik; pw=quote(os.environ['MDORM_PG_SUPER_PASSWORD'], safe=''); url='postgresql+psycopg://mdorm_bootstrap:'+pw+'@127.0.0.1:'+os.environ['PGPORT']+'/mdorm_dev'; json.dump(acl_anlik(url,'mdorm_dev'), open(sys.argv[1],'w',encoding='utf-8'))", str(acl_yol)],
            env={**env, "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD, "PGPORT": str(port), "PYTHONPATH": str(ROOT)},
            capture_output=True,
            text=True,
        )
        assert snap.returncode == 0, (snap.stderr or "")[-400:]
        driver = tmp_path / "geri-yetki.ps1"
        write_ps1(
            driver,
            r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RUNTIME
Invoke-MdrmGeriYetki -GrantSql $env:MDORM_GRANT -WorkFile $env:MDORM_WORK_GRANT -Psql $env:MDORM_PSQL -Port ([int]$env:MDORM_PG_PORT) -Database "mdorm_dev" -AclDosya $env:MDORM_ACL
Assert-MdrmOverlayKaynak -Source $env:MDORM_GRANT -ExpectedHash $env:MDORM_GRANT_SHA -Relative "deploy/sql/02_grant_app.sql"
Write-Output "YETKI_ESIT"
""",
        )
        child = os.environ.copy()
        child.update(
            {
                "MDORM_TEST_ROOT": str(ROOT),
                "MDORM_RUNTIME": str(runtime),
                "MDORM_PSQL": psql,
                "MDORM_PG_PORT": str(port),
                "MDORM_GRANT": str(paket),
                "MDORM_GRANT_SHA": paket_sha,
                "MDORM_WORK_GRANT": str(runtime / "backup" / "yerinde-geri-yetki.sql"),
                "MDORM_DATABASE_URL_OWNER": owner_url,
                "MDORM_DB_OWNER_PASSWORD": LAB_PASSWORD,
                "MDORM_DB_APP_PASSWORD": LAB_PASSWORD,
                "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD,
                "PGPORT": str(port),
                "MDORM_ACL": str(runtime / "backup" / "yerinde-onceki-acl.json"),
                "PYTHONPATH": str(ROOT),
            }
        )
        for ad in SENARYO:
            _psql(psql, port, "mdorm_owner", "mdorm_dev", "REVOKE SELECT ON alan_karti FROM mdorm_app")
            done = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=child, check=False)
            assert done.returncode == 0, ad + "\n" + (done.stdout + done.stderr)[-800:]
            assert "YETKI_ESIT" in done.stdout
            assert hashlib.sha256(paket.read_bytes()).hexdigest() == paket_sha
        ikinci = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=child, check=False)
        assert ikinci.returncode == 0, (ikinci.stdout + ikinci.stderr)[-800:]
        assert "YETKI_ESIT" in ikinci.stdout
        assert hashlib.sha256(paket.read_bytes()).hexdigest() == paket_sha
        assert "Kaynak özeti uyuşmuyor" not in (ikinci.stdout + ikinci.stderr)
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
