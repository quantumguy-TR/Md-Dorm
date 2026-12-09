"""Çapraz sürüm geri yükleme. Eski şema, eski grant dosyası ve eski sunucu."""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import pytest

from mdorm.grants import apply_grant_file, expected_privileges, grant_report_database, grant_url_for_database, narrow_grant_file, narrow_grant_sql
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "eski"
LAB_PASSWORD = "lab-not-a-production-secret"
CASES = (
    ("0.1.84", "0026_butce_satir", "0.1.84.dev0"),
    ("0.1.83", "0025_butce_ayirma", "0.1.83.dev0"),
    ("0.1.82", "0024_apivom_yetki", "0.1.82.dev0"),
    ("0.1.82", "0021_lokasyon", "0.1.82.dev0"),
)
TRACE_TABLES = (
    "audit_log",
    "decision_trace",
    "entity_version",
    "rule_version",
    "rule_simulation",
    "ruleset_release",
    "rule_effect",
    "idempotency_record",
)


def _pwsh() -> str:
    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Çapraz geri alma çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _port() -> int:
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
        raise RuntimeError((done.stderr or done.stdout or "psql")[-500:])


def _fixtures() -> None:
    missing = [name for name in ("0.1.84", "0.1.83", "0.1.82", "0.1.75") if not (FIXTURES / f"{name}.tar.gz").is_file()]
    if missing:
        pytest.skip("Eski paket fikstürü yok: " + ", ".join(missing) + ". Çapraz geri alma çalıştırılmadı. Atlama geçti sayılmaz.")


def _extract(version: str, dest: Path) -> None:
    if dest.exists():
        return
    archive = FIXTURES / f"{version}.tar.gz"
    if not archive.is_file():
        pytest.skip(f"Eski paket fikstürü yok: {version}. Çapraz geri alma çalıştırılmadı. Atlama geçti sayılmaz.")
    dest.mkdir(parents=True)
    with tarfile.open(archive, "r:gz") as packed:
        packed.extractall(dest, filter="data")


def _shim(runtime: Path) -> None:
    exe = runtime / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        src = Path(sys.executable)
        shutil.copy2(src, exe)
        cfg = src.parent / "pyvenv.cfg"
        if cfg.is_file():
            shutil.copy2(cfg, exe.parent / "pyvenv.cfg")
        return
    import shlex

    exe.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n', encoding="utf-8")
    exe.chmod(0o755)


def _restore(pwsh: str, tmp: Path, runtime: Path, psql: str, pg_restore: str, dump: Path, port: int, grant: Path, owner_url: str, app_url: str) -> str:
    _shim(runtime)
    driver = tmp / "geri.ps1"
    driver.parent.mkdir(parents=True, exist_ok=True)
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RUNTIME
$sonuc = Invoke-MdrmYerindeRestore -Psql $env:MDORM_PSQL -PgRestore $env:MDORM_PG_RESTORE -PlainDump $env:MDORM_DUMP -Port ([int]$env:MDORM_PG_PORT) -SuperPassword $env:MDORM_PG_SUPER_PASSWORD -OwnerPassword $env:MDORM_DB_OWNER_PASSWORD -LogPath $env:MDORM_LOG -SqlPath $env:MDORM_SQL -GrantSql $env:MDORM_GRANT -AppUrl $env:MDORM_APP_URL -OwnerUrl $env:MDORM_OWNER_URL -TimeoutSec 180
if ($sonuc.Side -notmatch '^mdorm_swap_[0-9a-f]{6}$') { throw "takas yok" }
Write-Output ("SIDE=" + [string]$sonuc.Side)
""",
    )
    env = os.environ.copy()
    env.update(
        {
            "MDORM_TEST_ROOT": str(ROOT),
            "MDORM_RUNTIME": str(runtime),
            "MDORM_PSQL": psql,
            "MDORM_PG_RESTORE": pg_restore,
            "MDORM_DUMP": str(dump),
            "MDORM_PG_PORT": str(port),
            "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD,
            "MDORM_DB_OWNER_PASSWORD": LAB_PASSWORD,
            "MDORM_LOG": str(tmp / "pg-restore.log"),
            "MDORM_SQL": str(tmp / "yerinde-geri.sql"),
            "MDORM_GRANT": str(grant),
            "MDORM_APP_URL": app_url,
            "MDORM_OWNER_URL": owner_url,
            "PYTHONPATH": str(ROOT),
        }
    )
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
    assert done.returncode == 0, (done.stdout + done.stderr)[-900:]
    assert "KALDI" not in (done.stdout + done.stderr)
    for line in done.stdout.splitlines():
        if line.startswith("SIDE="):
            return line.split("=", 1)[1].strip()
    raise AssertionError(done.stdout[-400:])


def _health(tree: Path, url: str, expect: str) -> None:
    port = _port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tree)
    env["MDORM_DATABASE_URL"] = url
    env["MDORM_PORT"] = str(port)
    env["MDORM_HOST"] = "127.0.0.1"
    env["MDORM_ENV"] = "DEV"
    env["MDORM_EXTERNAL_LIVE_CALLS"] = "0"
    env["MDORM_ALLOW_SYNTHETIC_OIDC"] = "1"
    env.pop("MDORM_PROVA_SAGLIK_HATASI", None)
    env.pop("MDORM_PROVA_KAPLAMADA_KIR", None)
    err = tree / "app.err"
    proc = subprocess.Popen(
        [sys.executable, "-m", "mdorm.cli", "serve"],
        cwd=str(tree),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=err.open("w", encoding="utf-8"),
    )
    body = ""
    try:
        deadline = time.time() + 25
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=2) as response:
                    body = response.read().decode("utf-8")
                    if response.status == 200 and expect in body:
                        return
            except Exception:
                time.sleep(0.3)
        detail = err.read_text(encoding="utf-8", errors="replace")[:700] if err.is_file() else ""
        raise AssertionError(detail or body)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def _expect_eksik(tree: Path, url: str, table: str) -> None:
    port = _port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tree)
    env["MDORM_DATABASE_URL"] = url
    env["MDORM_PORT"] = str(port)
    env["MDORM_HOST"] = "127.0.0.1"
    env["MDORM_ENV"] = "DEV"
    env["MDORM_EXTERNAL_LIVE_CALLS"] = "0"
    env["MDORM_ALLOW_SYNTHETIC_OIDC"] = "1"
    env.pop("MDORM_PROVA_SAGLIK_HATASI", None)
    env.pop("MDORM_PROVA_KAPLAMADA_KIR", None)
    done = subprocess.run(
        [sys.executable, "-m", "mdorm.cli", "serve"],
        cwd=str(tree),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    detail = (done.stderr or "") + (done.stdout or "")
    assert done.returncode != 0 and "GRANT_EKSIK" in detail and f"{table}:INSERT" in detail, detail[:800]


def _assert_partitions(psql: str, port: int, database: str) -> None:
    env = os.environ.copy()
    env["PGPASSWORD"] = LAB_PASSWORD
    sql = (
        "SELECT c.relname, has_table_privilege('mdorm_app', c.oid, 'SELECT'), "
        "has_table_privilege('mdorm_app', c.oid, 'INSERT') "
        "FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid "
        "JOIN pg_class p ON p.oid = i.inhparent WHERE p.relname = 'decision_trace'"
    )
    done = subprocess.run(
        [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", database, "-At", "-F", "|", "-c", sql],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, (done.stderr or "")[-300:]
    rows = [line.split("|") for line in done.stdout.splitlines() if line.strip()]
    assert len(rows) >= 6, done.stdout
    assert all(len(row) == 3 and row[1] == "t" and row[2] == "t" for row in rows), rows


def test_capraz_surum_geri_yukleme_eski_saglik(tmp_path: Path):
    _fixtures()
    pwsh = _pwsh()
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _port()
    data = tmp_path / "pgdata"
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
    pg_dump = str(lab_tool(initdb, "pg_dump"))
    pg_restore = str(lab_tool(initdb, "pg_restore"))
    log = tmp_path / "pg.log"
    trees = tmp_path / "paket"
    owner_url = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/mdorm_dev"
    app_url = f"postgresql+psycopg://mdorm_app:{LAB_PASSWORD}@127.0.0.1:{port}/mdorm_dev"
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        baseline = None
        for index, (package, revision, version) in enumerate(CASES):
            name = f"mdorm_restore_c{index}"
            _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE DATABASE {name} OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
            for ext in ("pg_trgm", "unaccent", "btree_gist"):
                _psql(psql, port, "mdorm_bootstrap", name, f"CREATE EXTENSION IF NOT EXISTS {ext}")
            env = os.environ.copy()
            env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/{name}"
            env["PGPASSWORD"] = LAB_PASSWORD
            env.pop("MDORM_MIGRATION_MODE", None)
            env.pop("MDORM_MIGRATION_DATABASE", None)
            upgraded = subprocess.run(
                [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", revision],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            assert upgraded.returncode == 0, (upgraded.stderr or upgraded.stdout)[-400:]
            dump = tmp_path / f"{name}.dump"
            dumped = subprocess.run(
                [pg_dump, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", name, "-Fc", "--no-comments", "-f", str(dump)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            assert dumped.returncode == 0, (dumped.stderr or "")[-300:]
            if revision == "0021_lokasyon" and baseline is None:
                baseline = dump
            tree = trees / package
            _extract(package, tree)
            grant = tmp_path / f"grant-{package}-{index}.sql"
            shutil.copyfile(tree / "deploy" / "sql" / "02_grant_app.sql", grant)
            side = _restore(pwsh, tmp_path / f"run{index}", tmp_path / f"rt{index}", psql, pg_restore, dump, port, grant, owner_url, app_url)
            rapor = grant_report_database(app_url, side, grant.read_text(encoding="utf-8"))
            assert rapor["uygun"] is True, rapor
            _assert_partitions(psql, port, side)
            installed = tree / "deploy" / "sql" / "02_grant_app.sql"
            before = installed.read_bytes()
            changed = narrow_grant_file(installed, owner_url, side)
            if revision != "0021_lokasyon":
                assert changed == 0
                assert installed.read_bytes() == before
            if package == "0.1.84":
                hedef = grant_url_for_database(app_url, side)
                for table in TRACE_TABLES:
                    _psql(psql, port, "mdorm_owner", side, f"REVOKE INSERT ON TABLE {table} FROM mdorm_app")
                    try:
                        _expect_eksik(tree, hedef, table)
                    finally:
                        _psql(psql, port, "mdorm_owner", side, f"GRANT INSERT ON TABLE {table} TO mdorm_app")
            try:
                _health(tree, grant_url_for_database(app_url, side), version)
            except AssertionError as exc:
                raise AssertionError(f"{version}@{revision} {exc}") from None
        assert baseline is not None
        live = "mdorm_restore_canli"
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE DATABASE {live} OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", live, f"CREATE EXTENSION IF NOT EXISTS {ext}")
        env = os.environ.copy()
        env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/{live}"
        env["PGPASSWORD"] = LAB_PASSWORD
        env.pop("MDORM_MIGRATION_MODE", None)
        env.pop("MDORM_MIGRATION_DATABASE", None)
        to_head = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert to_head.returncode == 0, (to_head.stderr or "")[-300:]
        tree = trees / "0.1.75"
        _extract("0.1.75", tree)
        grant = tmp_path / "grant-0.1.75.sql"
        shutil.copyfile(tree / "deploy" / "sql" / "02_grant_app.sql", grant)
        side = _restore(pwsh, tmp_path / "runbase", tmp_path / "rtbase", psql, pg_restore, baseline, port, grant, owner_url, app_url)
        installed = tree / "deploy" / "sql" / "02_grant_app.sql"
        before = installed.read_bytes()
        assert narrow_grant_file(installed, owner_url, side) == 0
        assert installed.read_bytes() == before
        _assert_partitions(psql, port, side)
        _psql(psql, port, "mdorm_owner", side, "REVOKE SELECT ON TABLE party FROM mdorm_app")
        eksik = grant_report_database(app_url, side, grant.read_text(encoding="utf-8"))
        assert eksik["uygun"] is False and eksik["kod"] == "GRANT_EKSIK"
        apply_grant_file(owner_url, side, str(grant))
        assert grant_report_database(app_url, side, grant.read_text(encoding="utf-8"))["uygun"] is True
        _health(tree, grant_url_for_database(app_url, side), "0.1.75.dev0")
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def test_olmayan_tablo_yetki_satiri_yorum_olur():
    raw = "\n".join(
        [
            "-- MDORM_GRANT_BODY_BEGIN",
            "GRANT SELECT ON party TO mdorm_app;",
            "GRANT SELECT, INSERT ON",
            "  apivom_evidence, apivom_gazette",
            "TO mdorm_app;",
            "REVOKE DELETE ON apivom_evidence FROM mdorm_app;",
            "GRANT USAGE ON SCHEMA public TO mdorm_app;",
            "-- MDORM_GRANT_BODY_END",
        ]
    )
    updated, count = narrow_grant_sql(raw + "\n", {"party"})
    assert count == 2
    tables = {item[1] for item in expected_privileges(updated) if item[0] == "table"}
    assert tables == {"party"}
    assert "GRANT USAGE ON SCHEMA public" in updated
    assert "-- MDORM_YOK" in updated


def test_ayni_liste_satir_degistirmez():
    raw = (ROOT / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    present = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw))
    updated, count = narrow_grant_sql(raw, present)
    assert count == 0
    assert updated == raw


def test_eksik_tablo_listeden_cikar_kalan_denetim_durur():
    raw = (ROOT / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    present = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", raw)) - {"decision_trace"}
    updated, count = narrow_grant_sql(raw, present)
    assert count >= 1
    tables = {item[1] for item in expected_privileges(updated) if item[0] == "table"}
    assert "decision_trace" not in tables
    for name in TRACE_TABLES:
        if name != "decision_trace":
            assert name in tables
    assert re.search(r"GRANT SELECT, INSERT ON[^;]*\bdecision_trace\b", updated) is None
    assert re.search(r"REVOKE UPDATE ON[^;]*\bdecision_trace\b", updated) is None
    assert "idempotency_record" in updated
    assert "inhparent = 'decision_trace'::regclass" in updated
