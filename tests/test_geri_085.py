"""0.1.85 geri alma. pg_restore yetkiyi siler; resmi grant ve sağlık olmadan ESIT yok."""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from sqlalchemy import text

from mdorm.grants import grant_report_database
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
LAB_PASSWORD = "lab-not-a-production-secret"
APP_URL = "postgresql+psycopg://mdorm_app:{password}@127.0.0.1:{port}/mdorm_dev"


def _pwsh() -> str:
    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Geri alma çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _bos_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _psql(psql: str, port: int, user: str, database: str, sql: str) -> None:
    env = os.environ.copy()
    env["PGPASSWORD"] = LAB_PASSWORD
    done = subprocess.run(
        [psql, "-h", "127.0.0.1", "-p", str(port), "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-c", sql],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout or "psql")[-400:])


def _python_shim(runtime: Path) -> None:
    exe = runtime / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True)
    if os.name == "nt":
        src = Path(sys.executable)
        shutil.copy2(src, exe)
        cfg = src.parent / "pyvenv.cfg"
        if cfg.is_file():
            shutil.copy2(cfg, exe.parent / "pyvenv.cfg")
        return
    exe.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n', encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)


def test_betikler_esit_oncesi_saglik_ve_prova_kirigi():
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    baslat = (WIN / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    guncelle = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    assert "Clear-MdrmProvaOrtami" in baslat
    assert baslat.index("Clear-MdrmProvaOrtami") < baslat.index("Start-Process")
    assert "apply_grant_file" in ortak
    assert "yerinde-onceki-grant.sql" in (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "02_grant_app.sql" in ortak
    assert "Prova kaplama kirildi" in guncelle
    assert yukselt.index("KALDI. Geri alinan surum ayaga kalkmadi") < yukselt.index('Write-Output "Geri alma ESIT"\n            exit 2')
    assert "yerinde bayragi olmadan baslatilmadi" in yukselt


def test_yukselt_kirik_geri_al_saglik(tmp_path: Path):
    pwsh = _pwsh()
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _bos_port()
    app_port = _bos_port()
    data = tmp_path / "pgdata"
    dump = tmp_path / "onceki.dump"
    runtime = tmp_path / "kurulum"
    _python_shim(runtime)
    (runtime / "backup").mkdir(parents=True)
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
    assert init.returncode == 0, (init.stderr or "")[-500:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    pg_dump = str(lab_tool(initdb, "pg_dump"))
    pg_restore = str(lab_tool(initdb, "pg_restore"))
    log = tmp_path / "pg.log"
    owner_url = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/mdorm_dev"
    app_url = APP_URL.format(password=LAB_PASSWORD, port=port)
    server = None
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
        granted = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-v", "ON_ERROR_STOP=1", "-v", "mdorm_grant_database=mdorm_dev", "-v", "mdorm_grant_mode=yerinde", "-f", str(ROOT / "deploy" / "sql" / "02_grant_app.sql")],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert granted.returncode == 0, (granted.stderr or "")[-400:]
        assert grant_report_database(app_url, "mdorm_dev")["uygun"] is True
        dumped = subprocess.run(
            [pg_dump, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-Fc", "--no-comments", "-f", str(dump)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert dumped.returncode == 0, (dumped.stderr or "")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_restore_kontrol OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_restore_kontrol", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        bare = subprocess.run(
            [pg_restore, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_restore_kontrol", "--no-owner", "--no-privileges", str(dump)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert bare.returncode == 0, (bare.stderr or "")[-400:]
        kontrol = grant_report_database(app_url, "mdorm_restore_kontrol")
        assert kontrol["uygun"] is False and kontrol["kod"] == "GRANT_EKSIK"
        uzanti = sorted(["btree_gist", "pgcrypto", "pg_trgm", "unaccent"])
        acl = tmp_path / "uzanti.json"
        acl.write_text(
            json.dumps({"uzanti": uzanti, "uzanti_sha256": hashlib.sha256("\n".join(uzanti).encode("ascii")).hexdigest()}),
            encoding="utf-8",
        )
        driver = tmp_path / "geri.ps1"
        write_ps1(
            driver,
            r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RUNTIME
$env:MDORM_PROVA_SAGLIK_HATASI = "1"
$env:MDORM_PROVA_KAPLAMADA_KIR = "mdorm/api.py"
$sonuc = Invoke-MdrmYerindeRestore -Psql $env:MDORM_PSQL -PgRestore $env:MDORM_PG_RESTORE -PlainDump $env:MDORM_DUMP -Port ([int]$env:MDORM_PG_PORT) -SuperPassword $env:MDORM_PG_SUPER_PASSWORD -OwnerPassword $env:MDORM_DB_OWNER_PASSWORD -LogPath $env:MDORM_LOG -SqlPath $env:MDORM_SQL -GrantSql $env:MDORM_GRANT -AppUrl $env:MDORM_APP_URL -OwnerUrl $env:MDORM_OWNER_URL -AclDosya $env:MDORM_ACL -TimeoutSec 180
Clear-MdrmProvaOrtami
if ($env:MDORM_PROVA_SAGLIK_HATASI) { throw "prova ortami duruyor" }
if ($env:MDORM_PROVA_KAPLAMADA_KIR) { throw "prova kirigi duruyor" }
Write-Output ("SIDE=" + [string]$sonuc.Side)
""",
        )
        child = os.environ.copy()
        child.update(
            {
                "MDORM_TEST_ROOT": str(ROOT),
                "MDORM_RUNTIME": str(runtime),
                "MDORM_PSQL": psql,
                "MDORM_PG_RESTORE": pg_restore,
                "MDORM_DUMP": str(dump),
                "MDORM_PG_PORT": str(port),
                "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD,
                "MDORM_DB_OWNER_PASSWORD": LAB_PASSWORD,
                "MDORM_LOG": str(runtime / "backup" / "pg-restore.log"),
                "MDORM_SQL": str(runtime / "backup" / "yerinde-geri.sql"),
                "MDORM_GRANT": str(ROOT / "deploy" / "sql" / "02_grant_app.sql"),
                "MDORM_APP_URL": app_url,
                "MDORM_OWNER_URL": owner_url,
                "MDORM_ACL": str(acl),
                "PYTHONPATH": str(ROOT),
            }
        )
        restored = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=child, check=False)
        assert restored.returncode == 0, (restored.stdout + restored.stderr)[-800:]
        side = ""
        for line in restored.stdout.splitlines():
            if line.startswith("SIDE="):
                side = line.split("=", 1)[1].strip()
        assert side.startswith("mdorm_swap_")
        rapor = grant_report_database(app_url, side)
        assert rapor["uygun"] is True and rapor["kod"] != "GRANT_EKSIK"
        from mdorm.grants import bilet_dosyaya, bilet_kur_sahip, bilet_uret, grant_url_for_database

        bilet = bilet_uret()
        bilet_yol = runtime / "sir" / "karar.bilet"
        bilet_dosyaya(bilet_yol, bilet)
        bilet_kur_sahip(grant_url_for_database(owner_url, side), bilet)
        from mdorm.db import make_engine

        probe = make_engine(grant_url_for_database(app_url, side))
        try:
            with probe.connect() as conn:
                uygun = conn.execute(text("SELECT mdorm_bilet_uygun(:b)"), {"b": bilet}).scalar()
        finally:
            probe.dispose()
        assert uygun is True
        serve_env = os.environ.copy()
        serve_env["MDORM_DATABASE_URL"] = grant_url_for_database(app_url, side)
        serve_env["MDORM_KARAR_BILET_DOSYA"] = str(bilet_yol)
        serve_env["MDORM_PORT"] = str(app_port)
        serve_env["MDORM_HOST"] = "127.0.0.1"
        serve_env["MDORM_ENV"] = "DEV"
        serve_env["MDORM_EXTERNAL_LIVE_CALLS"] = "0"
        serve_env.pop("MDORM_PROVA_SAGLIK_HATASI", None)
        serve_env.pop("MDORM_PROVA_KAPLAMADA_KIR", None)
        serve_env.pop("MDORM_DATABASE_URL_OWNER", None)
        serve_env.pop("MDORM_KARAR_BILET", None)
        err = tmp_path / "app.err"
        server = subprocess.Popen(
            [sys.executable, "-m", "mdorm.cli", "serve"],
            cwd=str(ROOT),
            env=serve_env,
            stdout=subprocess.DEVNULL,
            stderr=err.open("w", encoding="utf-8"),
        )
        deadline = time.time() + 20
        body = ""
        while time.time() < deadline:
            if server.poll() is not None:
                break
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{app_port}/v1/health", timeout=2) as response:
                    body = response.read().decode("utf-8")
                    if response.status == 200:
                        break
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
                if exc.code == 200:
                    break
            except Exception:
                time.sleep(0.3)
        err_text = err.read_text(encoding="utf-8", errors="replace") if err.is_file() else ""
        assert "GRANT_EKSIK" not in err_text
        assert server.poll() is None, err_text[-400:]
        assert '"durum": "hazir"' in body or '"durum":"hazir"' in body, body or err_text[-400:]
        from mdorm import __version__

        assert __version__ in body
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
