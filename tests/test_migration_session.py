"""Gerçek sürücü ve aynı Alembic oturumu. Hedef kümeye bağlanmaz."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from mdorm.cutover import (
    ATTEST_BODY,
    ATTEST_SQL,
    assert_migration_session,
    plan_clone_app_connect,
    plan_migration_connection,
    retarget_owner_url,
)

from tests.pg_lab import apply_extensions, initdb_path, lab_skip_message, lab_tool, psql_path, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
PASSWORD = "lab-not-a-production-secret"
ROOT = Path(__file__).resolve().parents[1]


def _port() -> int:
    for port in range(55451, 55471):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("İzole göç laboratuvarı için boş port yok.")


def _engine(port: int, url: str):
    return create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1), pool_pre_ping=True)


@pytest.fixture
def cluster(tmp_path: Path):
    for name in ("MDORM_MIGRATION_MODE", "MDORM_MIGRATION_DATABASE", "MDORM_MIGRATION_PORT", "MDORM_MIGRATION_DATA_DIRECTORY"):
        os.environ.pop(name, None)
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
    assert init.returncode == 0, init.stderr[-400:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    log = tmp_path / "pg.log"
    pg_ctl = lab_tool(initdb, "pg_ctl")
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        admin = f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/postgres"
        engine = _engine(port, admin)
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("CREATE ROLE mdorm_app LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("GRANT mdorm_app TO mdorm_loader"))
            conn.execute(text("GRANT mdorm_loader TO mdorm_owner"))
            conn.execute(text("CREATE DATABASE mdorm_restore_u14 OWNER mdorm_owner"))
            conn.execute(text("CREATE DATABASE mdorm_keep_u14 OWNER mdorm_owner"))
        for name in ("mdorm_restore_u14", "mdorm_keep_u14"):
            apply_extensions(port, name, psql_path(initdb), PASSWORD)
        subprocess.run(
            [psql_path(initdb), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_restore_u14", "-v", "ON_ERROR_STOP=1"],
            input=ATTEST_SQL,
            text=True,
            env={**os.environ, "PGPASSWORD": PASSWORD},
            check=True,
            capture_output=True,
        )
        yield port, data
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def _owner(port: int, database: str):
    return _engine(port, f"postgresql://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/{database}")


def _exists(port: int, database: str, table: str) -> bool:
    engine = _owner(port, database)
    with engine.connect() as conn:
        found = conn.execute(text("SELECT to_regclass(:name)"), {"name": table}).scalar()
    return found is not None


def test_sorgu_dbname_yanlis_kume_yazmaz(cluster):
    port, data = cluster
    bad = f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14?dbname=mdorm_keep_u14&port={port}"
    plan = plan_migration_connection(
        {
            "mode": "klon",
            "database": "mdorm_restore_u14",
            "onay_ilk": False,
            "owner_url": bad,
            "live_database": "mdorm_restore_u14",
            "live_host": "127.0.0.1/32",
            "live_port": port,
            "live_data_directory": str(data),
            "project_port": port,
            "expected_data_directory": str(data),
        }
    )
    assert plan["uygun"] is False
    assert plan.get("alembic") is not True
    driver = _engine(port, bad)
    with driver.connect() as conn:
        opened = conn.execute(text("SELECT current_database()")).scalar()
        assert opened == "mdorm_keep_u14"
        with pytest.raises(RuntimeError):
            assert_migration_session(conn, "mdorm_restore_u14", port, str(data))
        conn.rollback()
    assert _exists(port, "mdorm_keep_u14", "yazildi") is False
    assert _exists(port, "mdorm_restore_u14", "yazildi") is False
    owner = _owner(port, "mdorm_restore_u14")
    with owner.connect() as conn:
        with pytest.raises(Exception):
            conn.execute(text("SELECT current_setting('data_directory')"))
        conn.rollback()
        flags = conn.execute(
            text(
                """
                SELECT rolsuper::text, rolcreatedb::text, rolcreaterole::text,
                       pg_has_role(rolname, 'pg_read_all_settings', 'member')::text
                FROM pg_roles WHERE rolname = current_user
                """
            )
        ).one()
        assert flags[0] in {"f", "false"}
        assert flags[1] in {"f", "false"}
        assert flags[2] in {"f", "false"}
        assert flags[3] in {"f", "false"}
        with pytest.raises(RuntimeError):
            assert_migration_session(conn, "mdorm_restore_u14", port, str(data) + "-yanlis")
        conn.rollback()
    keep = _owner(port, "mdorm_keep_u14")
    with keep.connect() as conn:
        with pytest.raises(RuntimeError):
            assert_migration_session(conn, "mdorm_restore_u14", port, str(data))
        conn.rollback()
    with owner.connect() as conn:
        assert_migration_session(conn, "mdorm_restore_u14", port, str(data))
        conn.execute(text("CREATE TABLE yazildi (id integer)"))
        conn.commit()
    assert _exists(port, "mdorm_restore_u14", "yazildi") is True
    assert _exists(port, "mdorm_keep_u14", "yazildi") is False


def _alembic(port: int, database: str, directory: str, migration_database: str, migration_port: int):
    ini = ROOT / "alembic.ini"
    attest = ROOT / "deploy" / "sql" / "03_cluster_attest.sql"
    if not ini.is_file() or not attest.is_file():
        pytest.fail("Göç dosyası yok. Test atlanarak geçmedi.")
    env = os.environ.copy()
    env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/{database}"
    env["MDORM_MIGRATION_MODE"] = "klon"
    env["MDORM_MIGRATION_DATABASE"] = migration_database
    env["MDORM_MIGRATION_PORT"] = str(migration_port)
    env["MDORM_MIGRATION_DATA_DIRECTORY"] = directory
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env.pop("PGPASSWORD", None)
    env.pop("MDORM_PG_SUPER_PASSWORD", None)
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ini), "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )


def _reinstall(port: int) -> None:
    subprocess.run(
        [psql_path(), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_restore_u14", "-v", "ON_ERROR_STOP=1"],
        input=ATTEST_SQL,
        text=True,
        env={**os.environ, "PGPASSWORD": PASSWORD},
        check=True,
        capture_output=True,
    )


def _body(port: int) -> str:
    with _owner(port, "mdorm_restore_u14").connect() as conn:
        found = conn.execute(
            text(
                """
                SELECT p.prosrc
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'mdorm_guard' AND p.proname = 'mdorm_attest_cluster'
                """
            )
        ).scalar()
    return str(found)


def test_dar_sahip_alembic_dogru_yazar_yanlis_hedef_yazmaz(cluster):
    port, data = cluster
    admin = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14")
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        conn.execute(text("GRANT CONNECT ON DATABASE mdorm_restore_u14 TO mdorm_app"))
    owner = _owner(port, "mdorm_restore_u14")
    denied = [
        "DROP FUNCTION mdorm_guard.mdorm_attest_cluster(text)",
        "CREATE OR REPLACE FUNCTION mdorm_guard.mdorm_attest_cluster(expected_dir text) RETURNS boolean LANGUAGE sql AS $$ SELECT true $$",
        "ALTER SCHEMA mdorm_guard RENAME TO mdorm_stolen",
        "DROP SCHEMA mdorm_guard CASCADE",
        "ALTER FUNCTION mdorm_guard.mdorm_attest_cluster(text) OWNER TO mdorm_owner",
    ]
    with owner.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for statement in denied:
            with pytest.raises(Exception):
                conn.execute(text(statement))
        conn.execute(text("CREATE FUNCTION public.mdorm_attest_cluster(expected_dir text) RETURNS boolean LANGUAGE sql AS $$ SELECT true $$"))
    with owner.connect() as conn:
        with conn.begin():
            conn.execute(text("SET LOCAL search_path TO public, pg_catalog"))
            shadowed = conn.execute(text("SELECT mdorm_attest_cluster(CAST(:dir AS text))"), {"dir": "yanlis"}).scalar()
            assert shadowed is True
            with pytest.raises(RuntimeError):
                assert_migration_session(conn, "mdorm_restore_u14", port, str(data) + "-yanlis")
    assert _body(port) == ATTEST_BODY
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("DROP SCHEMA mdorm_guard CASCADE"))
    with owner.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE SCHEMA mdorm_guard"))
        conn.execute(text("CREATE FUNCTION mdorm_guard.mdorm_attest_cluster(expected_dir text) RETURNS boolean LANGUAGE sql AS $$ SELECT true $$"))
    _reinstall(port)
    with owner.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        with pytest.raises(Exception):
            conn.execute(text("DROP FUNCTION mdorm_guard.mdorm_attest_cluster(text)"))
    assert _body(port) == ATTEST_BODY
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE OR REPLACE FUNCTION mdorm_guard.mdorm_attest_cluster(expected_dir text) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$ SELECT true $$"))
    with owner.connect() as conn:
        with pytest.raises(RuntimeError):
            assert_migration_session(conn, "mdorm_restore_u14", port, str(data) + "-yanlis")
        conn.rollback()
    assert _exists(port, "mdorm_restore_u14", "alembic_version") is False
    _reinstall(port)
    assert _body(port) == ATTEST_BODY
    accepted: list[str] = []
    stop = threading.Event()

    def _attack() -> None:
        engine = _owner(port, "mdorm_restore_u14")
        while not stop.is_set():
            for statement in denied:
                try:
                    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                        conn.execute(text(statement))
                    accepted.append(statement)
                except Exception:
                    continue
        engine.dispose()

    racer = threading.Thread(target=_attack, daemon=True)
    racer.start()
    try:
        with owner.connect() as conn:
            with pytest.raises(RuntimeError):
                assert_migration_session(conn, "mdorm_restore_u14", port, str(data) + "-yanlis")
            conn.rollback()
            assert_migration_session(conn, "mdorm_restore_u14", port, str(data))
            conn.rollback()
    finally:
        stop.set()
        racer.join(timeout=3)
    assert accepted == []
    assert _body(port) == ATTEST_BODY
    assert _exists(port, "mdorm_restore_u14", "alembic_version") is False
    toctou = plan_migration_connection(
        {
            "mode": "klon",
            "database": "mdorm_restore_u14",
            "onay_ilk": False,
            "owner_url": f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14",
            "live_database": "mdorm_keep_u14",
            "live_host": "127.0.0.1/32",
            "live_port": port,
            "project_port": port,
            "expected_data_directory": str(data),
        }
    )
    assert toctou["uygun"] is False
    assert toctou["kod"] == "TOCTOU"
    wrong_dir = _alembic(port, "mdorm_restore_u14", str(data) + "-yanlis", "mdorm_restore_u14", port)
    assert wrong_dir.returncode != 0
    assert _exists(port, "mdorm_restore_u14", "alembic_version") is False
    wrong_port = _alembic(port, "mdorm_restore_u14", str(data), "mdorm_restore_u14", port + 1)
    assert wrong_port.returncode != 0
    assert _exists(port, "mdorm_restore_u14", "alembic_version") is False
    wrong_db = _alembic(port, "mdorm_keep_u14", str(data), "mdorm_restore_u14", port)
    assert wrong_db.returncode != 0
    assert _exists(port, "mdorm_keep_u14", "alembic_version") is False
    good = _alembic(port, "mdorm_restore_u14", str(data), "mdorm_restore_u14", port)
    detail = ((good.stderr or "") + (good.stdout or "")).replace(PASSWORD, "***")[-900:]
    assert good.returncode == 0, detail
    assert _exists(port, "mdorm_restore_u14", "alembic_version") is True
    assert _exists(port, "mdorm_keep_u14", "alembic_version") is False
    with _owner(port, "mdorm_restore_u14").connect() as conn:
        with pytest.raises(Exception):
            conn.execute(text("SELECT current_setting('data_directory')"))
        conn.rollback()
        flags = conn.execute(
            text(
                """
                SELECT rolsuper::text, rolcreatedb::text, rolcreaterole::text,
                       pg_has_role(current_user, 'pg_read_all_settings', 'MEMBER')::text,
                       pg_has_role(current_user, 'pg_read_all_data', 'MEMBER')::text
                FROM pg_roles WHERE rolname = 'mdorm_owner'
                   OR rolname = 'mdorm_app'
                ORDER BY rolname
                """
            )
        ).all()
        assert len(flags) == 2
        for row in flags:
            assert all(value in {"f", "false"} for value in row)
        witness = conn.execute(
            text(
                """
                SELECT r.rolname, p.prosecdef, p.prosrc
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                WHERE n.nspname = 'mdorm_guard' AND p.proname = 'mdorm_attest_cluster'
                """
            )
        ).one()
        assert witness[0] == "mdorm_bootstrap"
        assert witness[1] is True
        assert witness[2] == ATTEST_BODY
        assert conn.execute(text("SELECT pg_catalog.pg_has_role(current_user, 'pg_database_owner', 'member')")).scalar() is True
        attested = conn.execute(text("SELECT mdorm_guard.mdorm_attest_cluster(CAST(:dir AS text))"), {"dir": str(data)}).scalar()
        assert attested is True
        schema_owner = conn.execute(text("SELECT pg_catalog.pg_get_userbyid(nspowner) FROM pg_catalog.pg_namespace WHERE nspname = 'mdorm_guard'")).scalar()
        assert schema_owner == "mdorm_bootstrap"
    app = _engine(port, f"postgresql://mdorm_app:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14")
    with app.connect() as conn:
        with pytest.raises(Exception):
            conn.execute(text("SELECT mdorm_guard.mdorm_attest_cluster(CAST(:dir AS text))"), {"dir": str(data)})
        conn.rollback()
        app_flags = conn.execute(
            text(
                """
                SELECT rolsuper::text, rolcreatedb::text, rolcreaterole::text,
                       pg_has_role(current_user, 'pg_read_all_settings', 'MEMBER')::text,
                       pg_has_role(current_user, 'pg_read_all_data', 'MEMBER')::text
                FROM pg_roles WHERE rolname = current_user
                """
            )
        ).one()
        assert all(value in {"f", "false"} for value in app_flags)


def test_kaynak_mdorm_dev_yalniz_kopyayi_head_yapar(cluster, tmp_path: Path):
    port, data = cluster
    admin = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/postgres")
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE DATABASE mdorm_dev OWNER mdorm_owner"))
    restore_admin = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14")
    with restore_admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    with _owner(port, "mdorm_dev").connect() as conn:
        conn.execute(text("CREATE TABLE kaynak_korundu (id integer)"))
        conn.commit()
    source = f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/mdorm_dev"
    secret = tmp_path / "mdorm-dev.env"
    secret.write_text(f"MDORM_DATABASE_URL_OWNER={source}\nPGPORT={port}\n", encoding="ascii")
    secret.chmod(0o600)
    before = secret.read_bytes()
    with _owner(port, "mdorm_restore_u14").connect() as conn:
        live_db = conn.execute(text("SELECT current_database()")).scalar()
        live_port = conn.execute(text("SELECT inet_server_port()")).scalar()
        live_host = conn.execute(text("SELECT coalesce(inet_server_addr()::text, '')")).scalar()
    facts = {
        "mode": "klon",
        "database": "mdorm_restore_u14",
        "onay_ilk": False,
        "source_url": source,
        "live_database": live_db,
        "live_host": live_host,
        "live_port": live_port,
        "project_port": port,
        "expected_data_directory": str(data),
    }
    plan = plan_migration_connection(facts)
    assert plan["uygun"] is True, plan
    assert plan["kaynak_veritabani"] == "mdorm_dev"
    assert plan["veritabani"] == "mdorm_restore_u14"
    assert plan["canli_yazilir"] is False
    assert PASSWORD not in json.dumps(plan)
    confused = dict(facts)
    confused["live_database"] = "mdorm_dev"
    assert plan_migration_connection(confused)["kod"] == "TOCTOU"
    assert plan_migration_connection({**facts, "source_url": source + "?dbname=mdorm_keep_u14"})["kod"] == "OVERRIDE"
    remote = source.replace("@127.0.0.1:", "@192.0.2.1:")
    assert plan_migration_connection({**facts, "source_url": remote, "live_host": "192.0.2.1"})["kod"] == "KUME"
    effective = retarget_owner_url(source, plan["veritabani"])
    parsed = __import__("mdorm.cutover", fromlist=["parse_owner_url"]).parse_owner_url
    assert parsed(effective)["database"] == "mdorm_restore_u14"
    assert parsed(effective)["host"] == "127.0.0.1"
    assert parsed(effective)["port"] == port
    assert secret.read_bytes() == before
    ini = ROOT / "alembic.ini"
    if not ini.is_file():
        pytest.fail("Göç dosyası yok. Test atlanarak geçmedi.")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["MDORM_DATABASE_URL_OWNER"] = effective
    env["MDORM_MIGRATION_MODE"] = "klon"
    env["MDORM_MIGRATION_DATABASE"] = "mdorm_restore_u14"
    env["MDORM_MIGRATION_PORT"] = str(port)
    env["MDORM_MIGRATION_DATA_DIRECTORY"] = str(data)
    env.pop("PGPASSWORD", None)
    env.pop("MDORM_PG_SUPER_PASSWORD", None)
    good = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ini), "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    detail = ((good.stderr or "") + (good.stdout or "")).replace(PASSWORD, "***")[-900:]
    assert good.returncode == 0, detail
    assert secret.read_bytes() == before
    assert _exists(port, "mdorm_restore_u14", "alembic_version") is True
    assert _exists(port, "mdorm_dev", "alembic_version") is False
    assert _exists(port, "mdorm_dev", "kaynak_korundu") is True
    assert _exists(port, "mdorm_keep_u14", "alembic_version") is False
    with _owner(port, "mdorm_dev").connect() as conn:
        with pytest.raises(Exception):
            conn.execute(text("SELECT current_setting('data_directory')"))
        conn.rollback()


def _datacl(port: int) -> dict[str, str]:
    engine = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/postgres")
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT datname, coalesce(datacl::text, '')
                FROM pg_database
                WHERE datname IN ('mdorm_dev','mdorm_restore_u14','mdorm_restore_other','mdorm_keep_u14')
                ORDER BY datname
                """
            )
        ).all()
    return {row[0]: row[1] for row in rows}


def _object_acl(port: int, database: str) -> tuple:
    engine = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/{database}")
    with engine.connect() as conn:
        schema = conn.execute(text("SELECT coalesce(nspacl::text, '') FROM pg_namespace WHERE nspname = 'public'")).scalar()
        tables = tuple(
            conn.execute(
                text(
                    """
                    SELECT c.relname, coalesce(c.relacl::text, '')
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
                    ORDER BY 1
                    """
                )
            ).all()
        )
        defaults = conn.execute(text("SELECT coalesce(string_agg(defaclacl::text, '|' ORDER BY oid::text), '') FROM pg_default_acl")).scalar()
    return (schema, tables, defaults)


def _schema(port: int, database: str):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/{database}"
    for name in ("MDORM_MIGRATION_MODE", "MDORM_MIGRATION_DATABASE", "MDORM_MIGRATION_PORT", "MDORM_MIGRATION_DATA_DIRECTORY", "PGPASSWORD", "MDORM_PG_SUPER_PASSWORD"):
        env.pop(name, None)
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )


def _grant_file(port: int, database: str, variable: str | None, on_error_stop: bool, single_transaction: bool, mode: str | None = None):
    command = [psql_path(), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", database, "-v", f"ON_ERROR_STOP={1 if on_error_stop else 0}"]
    if single_transaction:
        command.append("--single-transaction")
    if variable is not None:
        command.extend(["-v", f"mdorm_grant_database={variable}"])
    if mode is not None:
        command.extend(["-v", f"mdorm_grant_mode={mode}"])
    command.extend(["-f", str(ROOT / "deploy" / "sql" / "02_grant_app.sql")])
    return subprocess.run(command, env={**os.environ, "PGPASSWORD": PASSWORD}, capture_output=True, text=True)


def test_secilen_kopyada_app_connect_kaynak_acl_ayni(cluster):
    port, data = cluster
    admin = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/postgres")
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE DATABASE mdorm_dev OWNER mdorm_owner"))
        conn.execute(text("CREATE DATABASE mdorm_restore_other OWNER mdorm_owner"))
        for name in ("mdorm_dev", "mdorm_restore_u14", "mdorm_restore_other", "mdorm_keep_u14"):
            conn.execute(text(f"REVOKE ALL ON DATABASE {name} FROM PUBLIC"))
            conn.execute(text(f"GRANT CONNECT, TEMP ON DATABASE {name} TO mdorm_owner"))
        conn.execute(text("GRANT CONNECT ON DATABASE mdorm_dev TO mdorm_app"))
    for database in ("mdorm_dev", "mdorm_restore_other", "mdorm_restore_u14"):
        with _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/{database}").connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    for database in ("mdorm_dev", "mdorm_restore_other"):
        loaded = _schema(port, database)
        assert loaded.returncode == 0, (loaded.stderr or "").replace(PASSWORD, "***")[-500:]
    before = _datacl(port)
    app_url = f"postgresql://mdorm_app:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14"
    with pytest.raises(Exception):
        with _engine(port, app_url).connect() as conn:
            conn.execute(text("SELECT 1"))
    with _owner(port, "mdorm_restore_u14").connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar() == 1
    restore_admin = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_u14")
    with restore_admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    good = _alembic(port, "mdorm_restore_u14", str(data), "mdorm_restore_u14", port)
    assert good.returncode == 0, ((good.stderr or "") + (good.stdout or "")).replace(PASSWORD, "***")[-700:]
    with pytest.raises(Exception):
        with _engine(port, app_url).connect() as conn:
            conn.execute(text("SELECT 1"))
    rejected = plan_clone_app_connect({"database": "mdorm_dev", "live_database": "mdorm_dev"})
    assert rejected["sql"] is None
    databases = _datacl(port)
    objects = {name: _object_acl(port, name) for name in ("mdorm_dev", "mdorm_restore_u14", "mdorm_restore_other")}
    negatives = (
        ("mdorm_dev", None, False, False),
        ("mdorm_dev", "mdorm_dev", False, True),
        ("mdorm_dev", "mdorm_restore_u14", True, False),
        ("mdorm_restore_other", "mdorm_restore_u14", False, False),
        ("mdorm_restore_u14", None, False, True),
        ("mdorm_restore_u14", "mdorm_restore_u14?dbname=mdorm_dev", False, False),
        ("mdorm_restore_u14", "mdorm_restore_u14extra", True, False),
        ("mdorm_restore_u14", "mdorm_restore_mdorm_dev", False, True),
    )
    for database, variable, stop, single in negatives:
        result = _grant_file(port, database, variable, stop, single)
        assert result.returncode != 0, (database, variable, stop, single, result.stderr[-200:])
        assert _datacl(port) == databases
        assert _object_acl(port, "mdorm_dev") == objects["mdorm_dev"]
        assert _object_acl(port, "mdorm_restore_other") == objects["mdorm_restore_other"]
        assert _object_acl(port, "mdorm_restore_u14") == objects["mdorm_restore_u14"]
    grant = plan_clone_app_connect({"database": "mdorm_restore_u14", "live_database": "mdorm_restore_u14"})
    assert grant["sql"] == "GRANT CONNECT ON DATABASE mdorm_restore_u14 TO mdorm_app"
    applied = _grant_file(port, "mdorm_restore_u14", "mdorm_restore_u14", True, True)
    assert applied.returncode == 0, (applied.stderr or "").replace(PASSWORD, "***")[-700:]
    with _engine(port, app_url).connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM party")).scalar() == 0
        assert conn.execute(text("SELECT has_database_privilege(current_user, current_database(), 'CONNECT')")).scalar() is True
        assert conn.execute(text("SELECT has_database_privilege(current_user, current_database(), 'TEMP')")).scalar() is False
        with pytest.raises(Exception):
            conn.execute(text("CREATE TABLE app_yazdi (id integer)"))
        conn.rollback()
        with pytest.raises(Exception):
            conn.execute(text("SELECT mdorm_guard.mdorm_attest_cluster(CAST(:d AS text))"), {"d": str(data)})
        conn.rollback()
    after = _datacl(port)
    assert after["mdorm_dev"] == before["mdorm_dev"]
    assert after["mdorm_keep_u14"] == before["mdorm_keep_u14"]
    assert after["mdorm_restore_other"] == databases["mdorm_restore_other"]
    assert _object_acl(port, "mdorm_dev") == objects["mdorm_dev"]
    assert _object_acl(port, "mdorm_restore_other") == objects["mdorm_restore_other"]
    clone_acl = after["mdorm_restore_u14"].strip("{}").split(",")
    assert any(item.startswith("mdorm_app=c/") for item in clone_acl)
    assert not any(item.startswith("=") for item in clone_acl)
    ilk_on_copy = _grant_file(port, "mdorm_restore_u14", "mdorm_restore_u14", True, True, mode="ilk")
    assert ilk_on_copy.returncode != 0
    assert _datacl(port)["mdorm_restore_u14"] == after["mdorm_restore_u14"]
    ilk_dev = _grant_file(port, "mdorm_dev", "mdorm_dev", True, True, mode="ilk")
    assert ilk_dev.returncode == 0, (ilk_dev.stderr or "").replace(PASSWORD, "***")[-700:]
    dev_acl = _datacl(port)["mdorm_dev"].strip("{}").split(",")
    assert any(item.startswith("mdorm_app=c/") for item in dev_acl)
    assert _datacl(port)["mdorm_restore_u14"] == after["mdorm_restore_u14"]
    assert _datacl(port)["mdorm_restore_other"] == after["mdorm_restore_other"]
    with admin.connect() as conn:
        flags = conn.execute(
            text(
                """
                SELECT rolname, rolsuper::text, rolcreatedb::text, rolcreaterole::text
                FROM pg_roles WHERE rolname IN ('mdorm_owner','mdorm_app')
                ORDER BY rolname
                """
            )
        ).all()
        members = conn.execute(
            text(
                """
                SELECT u.rolname
                FROM pg_auth_members m
                JOIN pg_roles u ON u.oid = m.member
                JOIN pg_roles r ON r.oid = m.roleid
                WHERE u.rolname IN ('mdorm_owner','mdorm_app')
                  AND r.rolname IN ('pg_read_all_settings','pg_read_all_data')
                """
            )
        ).all()
    assert [row[0] for row in flags] == ["mdorm_app", "mdorm_owner"]
    for row in flags:
        assert all(value in {"f", "false"} for value in row[1:])
    assert members == []


def test_goc_koku_arsiv_yolundan_bagimsiz():
    source = Path(__file__).read_text(encoding="utf-8")
    if not (ROOT / "alembic.ini").is_file() or not (ROOT / "deploy" / "sql" / "03_cluster_attest.sql").is_file():
        pytest.fail("Göç dosyası yok. Test atlanarak geçmedi.")
    assert "cwd=str(ROOT)" in source
    assert ('cwd=' + '"/workspace"') not in source
    needle = "pytest" + ".skip("
    assert source.count(needle) == 1
    message = lab_skip_message()
    assert "Atlama geçti sayılmaz." in message
    if os.name == "nt":
        assert "initdb.exe bulunamadı." in message
    else:
        assert "initdb bulunamadı." in message
