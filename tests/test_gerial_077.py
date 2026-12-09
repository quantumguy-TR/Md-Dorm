"""0.1.77 geri alma. pg_restore borusuz, süre sınırlı ve yalnız proje portuna gider."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
SENTINEL = "sentetik-parola-degil"


def _pwsh() -> str:
    found = shutil.which("pwsh")
    for path in (found, "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Geri alma zinciri çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def test_kaplama_kaydi_geri_almadan_sonra_durur(tmp_path: Path):
    pwsh = _pwsh()
    runtime = tmp_path / "runtime"
    snap = runtime / "backup" / "0.1.76.dev0-ornek"
    snap.mkdir(parents=True)
    kayit = runtime / "backup" / "kaplama-kok.txt"
    kayit.write_text(str(snap) + "\n", encoding="utf-8")
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$ilk = Resolve-MdrmKaplamaKok -RuntimeRoot $env:MDORM_TEST_RUNTIME
$iki = Resolve-MdrmKaplamaKok -RuntimeRoot $env:MDORM_TEST_RUNTIME
if ($ilk -ne $iki) { throw "ikinci okuma farkli" }
if (-not (Test-Path -LiteralPath (Join-Path $env:MDORM_TEST_RUNTIME "backup\kaplama-kok.txt"))) { throw "kayit silindi" }
Write-Output "DURUYOR"
""",
    )
    env = os.environ.copy()
    env["MDORM_TEST_ROOT"] = str(ROOT)
    env["MDORM_TEST_RUNTIME"] = str(runtime)
    proc = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "DURUYOR"
    assert kayit.is_file()


def test_geri_al_pg_restore_native_ve_port():
    geri = (WIN / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8-sig")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "Invoke-MdrmYerindeRestore" in geri
    assert "mdorm.gerial\",\"esitle" in geri or "mdorm.gerial esitle" in geri or '"esitle"' in geri
    assert "pg-restore.log" in geri
    assert "-TimeoutSec $ZamanAsimiSaniye" in geri
    assert "function Invoke-MdrmYerindeRestore" in ortak
    assert '"--no-owner","--no-privileges"' in ortak
    assert "SELECT inet_server_port()" in ortak
    assert "datname = '$Side'" in ortak
    assert "mdorm_dev bu adimda silinmez" in ortak


def test_pwsh_takas_yukleme_log_ve_port(tmp_path: Path):
    pwsh = _pwsh()
    runtime = tmp_path / "runtime"
    (runtime / ".venv" / "Scripts").mkdir(parents=True)
    (runtime / "backup").mkdir()
    fake_py = r"""#!/usr/bin/env python3
import sys
data = sys.stdin.read()
if "mdorm.acl" in sys.argv:
    sys.stdout.write("btree_gist\npg_trgm\nunaccent\n")
    raise SystemExit(0)
if "filter-list" in sys.argv:
    sys.stdout.write(data if data.endswith("\n") else data + "\n")
    raise SystemExit(0)
if "apply_grant_file" in " ".join(sys.argv) or "grant_report_database" in " ".join(sys.argv):
    sys.stdout.write('{"uygun": true, "kod": "GRANT", "mesaj": "tam", "eksik": []}\n')
    raise SystemExit(0)
raise SystemExit(2)
"""
    fake_psql = r"""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
open(os.environ["MDORM_FAKE_LOG"], "a", encoding="utf-8").write("PSQL " + " ".join(args) + "\n")
if "inet_server_port" in " ".join(args):
    print(args[args.index("-p") + 1])
raise SystemExit(0)
"""
    fake_restore = r"""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
open(os.environ["MDORM_FAKE_LOG"], "a", encoding="utf-8").write("RESTORE " + " ".join(args) + "\n")
if "-l" in args:
    print(";")
    raise SystemExit(0)
if "-f" in args:
    path = args[args.index("-f") + 1]
    open(path, "w", encoding="utf-8").write("COPY public.ornek (\n\\.\n")
    raise SystemExit(0)
sys.stderr.write("restore-ok\n")
raise SystemExit(0)
"""
    py = runtime / ".venv" / "Scripts" / "python.exe"
    psql = tmp_path / "psql"
    restore = tmp_path / "pg_restore"
    for path, body in ((py, fake_py), (psql, fake_psql), (restore, fake_restore)):
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
    (runtime / "backup" / "yerinde-geri.dump").write_bytes(b"PGDMP")
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_TEST_RUNTIME
$backup = Join-Path $env:MDORM_TEST_RUNTIME "backup"
$sonuc = Invoke-MdrmYerindeRestore -Psql $env:MDORM_FAKE_PSQL -PgRestore $env:MDORM_FAKE_RESTORE -PlainDump (Join-Path $backup "yerinde-geri.dump") -Port 55572 -SuperPassword $env:MDORM_SENTINEL -OwnerPassword $env:MDORM_SENTINEL -LogPath (Join-Path $backup "pg-restore.log") -SqlPath (Join-Path $backup "yerinde-geri.sql") -GrantSql $env:MDORM_GRANT -AppUrl $env:MDORM_APP_URL -OwnerUrl $env:MDORM_OWNER_URL -TimeoutSec 30
if ($sonuc.ExitCode -ne 0) { throw "yukleme dustu" }
if ($sonuc.Side -notmatch '^mdorm_swap_[0-9a-f]{6}$') { throw "takas adi yok" }
Write-Output "TAMAM"
""",
    )
    env = os.environ.copy()
    env.update(
        {
            "MDORM_TEST_ROOT": str(ROOT),
            "MDORM_TEST_RUNTIME": str(runtime),
            "MDORM_FAKE_PSQL": str(psql),
            "MDORM_FAKE_RESTORE": str(restore),
            "MDORM_FAKE_LOG": str(tmp_path / "fake.log"),
            "MDORM_SENTINEL": SENTINEL,
            "MDORM_GRANT": str(ROOT / "deploy" / "sql" / "02_grant_app.sql"),
            "MDORM_APP_URL": "postgresql+psycopg://mdorm_app:sentetik-parola-degil@127.0.0.1:55572/mdorm_dev",
            "MDORM_OWNER_URL": "postgresql+psycopg://mdorm_owner:sentetik-parola-degil@127.0.0.1:55572/mdorm_dev",
        }
    )
    proc = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "TAMAM"
    fake = (tmp_path / "fake.log").read_text(encoding="utf-8")
    assert "PSQL -h 127.0.0.1 -p 55572" in fake
    assert "datname = 'mdorm_swap_" in fake
    assert "RESTORE -h 127.0.0.1 -p 55572" in fake
    assert "--no-owner --no-privileges" in fake
    assert "mdorm_dev" not in fake
    log = (runtime / "backup" / "pg-restore.log").read_text(encoding="utf-8")
    assert "restore-ok" in log
    assert "pg_restore -h 127.0.0.1 -p 55572 -d mdorm_swap_" in log
    assert SENTINEL not in log
    assert SENTINEL not in fake
    assert (runtime / "backup" / "yerinde-geri.sql").is_file()


def _bos_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _psql(psql: str, port: int, user: str, database: str, sql: str) -> str:
    env = os.environ.copy()
    env["PGPASSWORD"] = SENTINEL
    done = subprocess.run(
        [psql, "-h", "127.0.0.1", "-p", str(port), "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-At", "-c", sql],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout or "psql")[:400])
    return done.stdout.strip()


def test_enjekte_geri_alma_esit_ve_kayit_durur(tmp_path: Path):
    """Kaplama düşünce geri alma ESIT basar ve kaplama-kok.txt silinmez."""
    initdb = initdb_path()
    pwsh = _pwsh()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _bos_port()
    data = tmp_path / "pgdata"
    dump = tmp_path / "runtime" / "backup" / "db.dump"
    sock_clause, sock_dir = unix_socket_clause()
    pw = tmp_path / "pw"
    pw.write_text(SENTINEL, encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, init.stderr[-400:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    pg_restore = str(lab_tool(initdb, "pg_restore"))
    pg_dump = str(lab_tool(initdb, "pg_dump"))
    log = tmp_path / "pg.log"
    runtime = tmp_path / "runtime"
    snap = runtime / "backup" / "0.1.77.dev0-ornek"
    snap.mkdir(parents=True)
    (runtime / "backup" / "kaplama-kok.txt").write_text(str(snap) + "\n", encoding="utf-8")
    py = runtime / ".venv" / "Scripts" / "python.exe"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\nexec " + sys.executable + " \"$@\"\n", encoding="utf-8")
    py.chmod(0o755)
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_owner LOGIN PASSWORD 'sentetik-parola-degil' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_app LOGIN PASSWORD 'sentetik-parola-degil' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for extension in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", f"CREATE EXTENSION IF NOT EXISTS {extension}")
        migrate_env = os.environ.copy()
        migrate_env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{SENTINEL}@127.0.0.1:{port}/mdorm_dev"
        migrate_env["PGPASSWORD"] = SENTINEL
        migrate_env.pop("MDORM_MIGRATION_MODE", None)
        migrate_env.pop("MDORM_MIGRATION_DATABASE", None)
        migrated = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
            cwd=str(ROOT),
            env=migrate_env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert migrated.returncode == 0, (migrated.stderr or migrated.stdout)[-400:]
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "CREATE TABLE public.ornek (id int); INSERT INTO public.ornek VALUES (1)")
        dump.parent.mkdir(parents=True, exist_ok=True)
        dumped = subprocess.run(
            [pg_dump, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-Fc", "--no-comments", "-f", str(dump)],
            env={**os.environ, "PGPASSWORD": SENTINEL},
            capture_output=True,
            text=True,
            check=False,
        )
        assert dumped.returncode == 0, dumped.stderr[-400:]
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "INSERT INTO public.ornek VALUES (2)")
        assert _psql(psql, port, "mdorm_owner", "mdorm_dev", "SELECT count(*) FROM public.ornek") == "2"
        driver = tmp_path / "driver.ps1"
        write_ps1(
            driver,
            r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_TEST_RUNTIME
$ilk = Resolve-MdrmKaplamaKok -RuntimeRoot $env:MDORM_TEST_RUNTIME
$backup = Join-Path $env:MDORM_TEST_RUNTIME "backup"
$sonuc = Invoke-MdrmYerindeRestore -Psql $env:MDORM_FAKE_PSQL -PgRestore $env:MDORM_FAKE_RESTORE -PlainDump $env:MDORM_DUMP -Port ([int]$env:MDORM_PORT) -SuperPassword $env:MDORM_PG_SUPER_PASSWORD -OwnerPassword $env:MDORM_DB_OWNER_PASSWORD -LogPath (Join-Path $backup "pg-restore.log") -SqlPath (Join-Path $backup "yerinde-geri.sql") -GrantSql $env:MDORM_GRANT -AppUrl $env:MDORM_APP_URL -OwnerUrl $env:MDORM_OWNER_URL -TimeoutSec 120
$facts = @{ database = "mdorm_dev"; side = [string]$sonuc.Side; host = "127.0.0.1"; port = [int]$env:MDORM_PORT; psql = $env:MDORM_FAKE_PSQL; sql_path = (Join-Path $backup "yerinde-geri.sql"); super_user = "mdorm_bootstrap"; owner_user = "mdorm_owner" } | ConvertTo-Json -Compress
$raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.gerial","esitle") -StdinText $facts -TimeoutSec 120 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if (-not $raw.Text) { throw "ozet yok" }
$iki = Resolve-MdrmKaplamaKok -RuntimeRoot $env:MDORM_TEST_RUNTIME
if ($ilk -ne $iki) { throw "kayit yolu degisti" }
if (-not (Test-Path -LiteralPath (Join-Path $backup "kaplama-kok.txt"))) { throw "kayit silindi" }
Write-Output $raw.Text
""",
        )
        env = os.environ.copy()
        env.update(
            {
                "MDORM_TEST_ROOT": str(ROOT),
                "MDORM_TEST_RUNTIME": str(runtime),
                "MDORM_FAKE_PSQL": psql,
                "MDORM_FAKE_RESTORE": pg_restore,
                "MDORM_DUMP": str(dump),
                "MDORM_PORT": str(port),
                "MDORM_PG_SUPER_PASSWORD": SENTINEL,
                "MDORM_DB_OWNER_PASSWORD": SENTINEL,
                "MDORM_GRANT": str(ROOT / "deploy" / "sql" / "02_grant_app.sql"),
                "MDORM_APP_URL": f"postgresql+psycopg://mdorm_app:{SENTINEL}@127.0.0.1:{port}/mdorm_dev",
                "MDORM_OWNER_URL": f"postgresql+psycopg://mdorm_owner:{SENTINEL}@127.0.0.1:{port}/mdorm_dev",
                "PYTHONPATH": str(ROOT),
            }
        )
        proc = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
        assert proc.returncode == 0, proc.stderr[-800:]
        body = json.loads(proc.stdout.strip().splitlines()[-1])
        assert body["sonuc"] == "ESIT"
        assert body["tablo_sayisi"] >= 1
        assert body["satir_sayisi"] >= 1
        assert _psql(psql, port, "mdorm_owner", "mdorm_dev", "SELECT count(*) FROM public.ornek") == "1"
        assert (runtime / "backup" / "kaplama-kok.txt").is_file()
        assert "pg_restore -h 127.0.0.1 -p " + str(port) in (runtime / "backup" / "pg-restore.log").read_text(encoding="utf-8")
        assert SENTINEL not in (runtime / "backup" / "pg-restore.log").read_text(encoding="utf-8")
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
