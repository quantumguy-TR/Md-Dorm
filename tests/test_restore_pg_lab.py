"""İzole geri döngü kümesinde OWNER ve DROP kanıtı. Hedef kümeye bağlanmaz."""

from __future__ import annotations

import os
import socket
import subprocess
import time
from pathlib import Path

import pytest

from mdorm.restore_copy import plan_copy_create

from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, psql_path, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
PASSWORD = "lab-not-a-production-secret"


def _free_port() -> int:
    for port in range(55441, 55461):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("İzole PostgreSQL laboratuvarı için boş port yok. Test atlanarak geçmedi.")


def _psql(port: int, user: str, database: str, sql: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PGPASSWORD"] = PASSWORD
    return subprocess.run(
        [
            str(lab_tool(initdb_path(), "psql")),
            "-h",
            "127.0.0.1",
            "-p",
            str(port),
            "-U",
            user,
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


@pytest.fixture
def lab(tmp_path: Path):
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _free_port()
    data = tmp_path / "pgdata"
    pw = tmp_path / "pw"
    pw.write_text(PASSWORD, encoding="ascii")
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
    conf.write_text(
        conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n",
        encoding="utf-8",
    )
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    log = tmp_path / "pg.log"
    pg_ctl = lab_tool(initdb, "pg_ctl")
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        yield data, port
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def test_createdb_owner_42501_ve_oturumlu_drop_55006(lab):
    data, port = lab
    assert _psql(port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE").returncode == 0
    assert _psql(port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_limited LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER CREATEDB NOCREATEROLE").returncode == 0
    assert _psql(port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner").returncode == 0
    denied = _psql(port, "mdorm_limited", "postgres", "CREATE DATABASE mdorm_restore_lab OWNER mdorm_owner")
    assert denied.returncode != 0
    assert "SET ROLE" in denied.stderr
    roles = _psql(port, "mdorm_bootstrap", "postgres", "SELECT rolname || ':' || rolsuper || ':' || rolcreatedb FROM pg_roles WHERE rolname IN ('mdorm_owner','mdorm_limited') ORDER BY rolname").stdout
    compact = roles.replace(" ", "")
    assert "mdorm_owner:f:f" in compact or "mdorm_owner:false:false" in compact
    limited = plan_copy_create(
        {
            "copy_name": "mdorm_restore_lab",
            "host": "127.0.0.1",
            "server_addr": "127.0.0.1",
            "port": port,
            "project_port": port,
            "data_directory": str(data),
            "expected_data_directory": str(data),
            "pg_root": str(data.parent),
            "runtime_root": str(data.parent) + "-runtime",
            "bootstrap_password_present": True,
            "bootstrap_user": "mdorm_bootstrap",
            "bootstrap_super": False,
            "bootstrap_createdb": True,
            "bootstrap_member_of_owner": False,
            "owner_super": False,
            "owner_createdb": False,
            "owner_createrole": False,
            "app_super": False,
            "app_createdb": False,
            "app_createrole": False,
            "database_exists": False,
        }
    )
    assert limited["uygun"] is False
    opened = _psql(port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_restore_lab OWNER mdorm_owner")
    assert opened.returncode == 0, opened.stderr
    still = _psql(port, "mdorm_bootstrap", "postgres", "SELECT rolcreatedb::text FROM pg_roles WHERE rolname = 'mdorm_owner'").stdout.strip()
    assert still in {"f", "false"}
    held = subprocess.Popen(
        [psql_path(), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_restore_lab", "-c", "SELECT pg_sleep(30)"],
        env={**os.environ, "PGPASSWORD": PASSWORD},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    dev_held = subprocess.Popen(
        [psql_path(), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_dev", "-c", "SELECT pg_sleep(30)"],
        env={**os.environ, "PGPASSWORD": PASSWORD},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(0.4)
        blocked = _psql(port, "mdorm_bootstrap", "postgres", "DROP DATABASE mdorm_restore_lab")
        assert blocked.returncode != 0
        assert "being accessed" in blocked.stderr or "55006" in blocked.stderr
        assert _psql(port, "mdorm_bootstrap", "postgres", "SELECT 1 FROM pg_database WHERE datname = 'mdorm_restore_lab'").stdout.strip() == "1"
        assert dev_held.poll() is None
        terminated = _psql(
            port,
            "mdorm_bootstrap",
            "postgres",
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'mdorm_restore_lab' AND pid <> pg_backend_pid()",
        )
        assert terminated.returncode == 0
        assert dev_held.poll() is None
        dropped = _psql(port, "mdorm_bootstrap", "postgres", "DROP DATABASE mdorm_restore_lab")
        assert dropped.returncode == 0, dropped.stderr
        names = _psql(port, "mdorm_bootstrap", "postgres", "SELECT datname FROM pg_database WHERE datname IN ('mdorm_dev','mdorm_restore_lab') ORDER BY 1").stdout
        assert "mdorm_dev" in names
        assert "mdorm_restore_lab" not in names
    finally:
        held.kill()
        dev_held.kill()
        held.wait(timeout=5)
        dev_held.wait(timeout=5)
