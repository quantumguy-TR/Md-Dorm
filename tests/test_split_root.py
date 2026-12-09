"""Ayrı runtime ve mevcut PG kökü. Tek kök modeli yeterli sayılmaz."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from mdorm.cutover import ATTEST_SQL, plan_migration_connection
from mdorm.roots import app_runtime_env, plan_runtime_write, plan_split_roots

from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
PASSWORD = "lab-not-a-production-secret"
RUNTIME = r"C:\MDORM-YOK-0129\runtime"
PG = r"C:\MDORM-YOK-0129\pg"


def _chain(path: str, reparse: bool = False) -> list[dict]:
    return [{"path": path, "exists": True, "reparse": reparse}]


def _facts(**over):
    base = {
        "runtime_root": RUNTIME,
        "pg_root": PG,
        "script_root": RUNTIME,
        "runtime_chain": _chain(RUNTIME),
        "pg_chain": _chain(PG),
        "runtime_has_pgdata": False,
        "runtime_has_pgsql": False,
        "pg_has_pgdata": True,
        "pg_has_pgsql": True,
    }
    base.update(over)
    return base


def test_ayri_kok_kabul_ve_belirsizlik_reddi():
    plan = plan_split_roots(_facts())
    assert plan["uygun"] is True
    assert plan["pg_yazilir"] is False
    assert plan["pgdata"].casefold().endswith(r"\pgdata")
    assert plan["secret_file"].casefold().startswith(plan["pg_root"].casefold())
    assert plan["manifest"].casefold().startswith(plan["runtime_root"].casefold())
    assert plan_split_roots(_facts(runtime_root=PG, script_root=PG))["kod"] == "KOK"
    assert plan_split_roots(_facts(pg_root=RUNTIME + r"\pg"))["kod"] == "KOK"
    assert plan_split_roots(_facts(env_runtime_root=r"C:\Operator\BASKA"))["kod"] == "ORTAM"
    assert plan_split_roots(_facts(env_pg_root=PG))["uygun"] is True
    assert plan_split_roots(_facts(runtime_chain=_chain(RUNTIME, True)))["kod"] == "REPARSE"
    assert plan_split_roots(_facts(runtime_chain=[]))["kod"] == "YOL"
    assert plan_split_roots(_facts(runtime_has_pgdata=True))["kod"] == "KOK"
    assert plan_split_roots(_facts(pg_has_pgsql=False))["kod"] == "KUME"
    assert plan_split_roots(_facts(script_root=r"C:\Operator\MDORM-DEV"))["kod"] == "KOD"
    assert plan_split_roots(_facts(expected_data_directory=RUNTIME + r"\pgdata"))["kod"] == "KUME"
    assert plan_split_roots(_facts(runtime_root=r"C:\Operator\MDORM~1\MDORM-DEV"))["kod"] == "KISA_AD"
    write = plan_runtime_write(_facts(path=RUNTIME + r"\run\app.pid"))
    assert write["uygun"] is True
    assert plan_runtime_write(_facts(path=PG + r"\run\app.pid"))["kod"] == "YAZMA"
    assert plan_runtime_write(_facts(path=PG + r"\install-manifest.json"))["kod"] == "YAZMA"


def test_uygulama_ortami_admin_siri_almaz():
    source = {
        "MDORM_DATABASE_URL": f"postgresql+psycopg://mdorm_app:{PASSWORD}@127.0.0.1:55432/mdorm_dev",
        "MDORM_ENV": "DEV",
        "MDORM_PG_SUPER_PASSWORD": PASSWORD,
        "MDORM_DATABASE_URL_OWNER": f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:55432/mdorm_dev",
    }
    clean = app_runtime_env(source, "mdorm_restore_sandbox", 8757, 55432)
    assert clean["uygun"] is True
    assert set(clean["env"]) <= {
        "MDORM_DATABASE_URL",
        "MDORM_PORT",
        "MDORM_HOST",
        "MDORM_ENV",
        "MDORM_ALLOW_SYNTHETIC_OIDC",
        "MDORM_BIND_NON_LOOPBACK",
        "MDORM_LOGO_WRITE_ENABLED",
        "MDORM_EXTERNAL_LIVE_CALLS",
    }
    assert clean["env"]["MDORM_DATABASE_URL"].endswith("/mdorm_restore_sandbox")
    assert "mdorm_app" in clean["env"]["MDORM_DATABASE_URL"]
    assert "MDORM_PG_SUPER_PASSWORD" not in clean["env"]
    owner = dict(source)
    owner["MDORM_DATABASE_URL"] = source["MDORM_DATABASE_URL_OWNER"]
    assert app_runtime_env(owner, "mdorm_restore_sandbox", 8757, 55432)["kod"] == "YETKI"
    assert app_runtime_env(source, "mdorm_dev", 8757, 55432)["kod"] == "HEDEF"
    assert app_runtime_env(source, "mdorm_restore_sandbox", 55432, 55432)["kod"] == "PORT"
    bad = dict(source)
    bad["MDORM_DATABASE_URL"] = source["MDORM_DATABASE_URL"] + "?dbname=mdorm_dev"
    assert app_runtime_env(bad, "mdorm_restore_sandbox", 8757, 55432)["uygun"] is False


def _sandbox_ignore():
    return shutil.ignore_patterns(
        ".git",
        ".venv",
        "var",
        "secrets",
        "__pycache__",
        ".pytest_cache",
        "pgdata",
        "pgsql",
        "lab",
        "backup",
        "*.log",
    )


def _copy_unlocked(src, dst, *, follow_symlinks=True):
    try:
        shutil.copy2(src, dst, follow_symlinks=follow_symlinks)
    except OSError as exc:
        winerror = getattr(exc, "winerror", None)
        if isinstance(exc, PermissionError) or winerror in {32, 33}:
            return
        raise


def _port() -> int:
    for port in range(55472, 55490):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("İzole kök laboratuvarı için boş port yok.")


def _engine(port: int, url: str):
    return create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1), pool_pre_ping=True)


@pytest.fixture
def layout(tmp_path: Path):
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _port()
    pg = tmp_path / "pg-root"
    runtime_src = tmp_path / "runtime"
    pg.mkdir()
    data = pg / "pgdata"
    (pg / "pgsql" / "bin").mkdir(parents=True)
    (pg / "secrets").mkdir()
    marker = pg / "install-manifest.json"
    marker.write_text('{"urun":"mdorm","surum":"0.1.3.dev0","kok":"pg"}\n', encoding="utf-8")
    (pg / "secrets" / "mdorm-dev.env").write_text("PGPORT=0\n", encoding="ascii")
    shutil.copytree(
        Path(__file__).resolve().parents[1],
        runtime_src,
        ignore=_sandbox_ignore(),
        copy_function=_copy_unlocked,
        dirs_exist_ok=False,
    )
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
        admin = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/postgres")
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("CREATE ROLE mdorm_app LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            conn.execute(text("GRANT mdorm_app TO mdorm_loader"))
            conn.execute(text("GRANT mdorm_loader TO mdorm_owner"))
            conn.execute(text("CREATE DATABASE mdorm_restore_split OWNER mdorm_owner"))
            conn.execute(text("CREATE DATABASE mdorm_keep_split OWNER mdorm_owner"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        restore = _engine(port, f"postgresql://mdorm_bootstrap:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_split")
        with restore.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
            conn.execute(text("GRANT CONNECT ON DATABASE mdorm_restore_split TO mdorm_app"))
        subprocess.run(
            [str(lab_tool(initdb, "psql")), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_restore_split", "-v", "ON_ERROR_STOP=1"],
            input=(runtime_src / "deploy" / "sql" / "03_cluster_attest.sql").read_text(encoding="utf-8"),
            text=True,
            env={**os.environ, "PGPASSWORD": PASSWORD},
            check=True,
            capture_output=True,
        )
        before = {
            "manifest": marker.read_bytes(),
            "secret": (pg / "secrets" / "mdorm-dev.env").read_bytes(),
        }
        yield {"port": port, "pg": pg, "data": data, "runtime": runtime_src, "before": before}
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def _dir_symlink(link: Path, target: Path) -> bool:
    """Yönetici istenmez. Ayrıcalık yoksa (WinError 1314) bağ kurulmaz."""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            return False
        raise
    return True


def _posix_chain(path: Path) -> list[dict]:
    items = []
    current = path
    while True:
        items.append({"path": str(current), "exists": current.exists(), "reparse": current.is_symlink()})
        if current.parent == current:
            break
        current = current.parent
    return items


def test_sembolik_bag_ayricaligi_yoksa_devam(monkeypatch, tmp_path: Path):
    def denied(self, target, target_is_directory=False):
        error = OSError("privilege")
        error.winerror = 1314
        raise error

    monkeypatch.setattr(Path, "symlink_to", denied)
    assert _dir_symlink(tmp_path / "runtime-link", tmp_path) is False


def test_sandbox_mevcut_kume_yanlis_kok_yazmaz(layout):
    port = layout["port"]
    pg = layout["pg"]
    data = layout["data"]
    runtime = layout["runtime"]
    if not (runtime / "alembic.ini").is_file() or not (runtime / "deploy" / "sql" / "03_cluster_attest.sql").is_file():
        pytest.fail("Taşınan pakette göç dosyası yok. Test atlanarak geçmedi.")
    accepted = plan_split_roots(
        {
            "runtime_root": str(runtime),
            "pg_root": str(pg),
            "script_root": str(runtime),
            "runtime_chain": _posix_chain(runtime),
            "pg_chain": _posix_chain(pg),
            "expected_data_directory": str(data),
        }
    )
    assert accepted["uygun"] is True, accepted
    assert accepted["pg_yazilir"] is False
    link = layout["pg"].parent / "runtime-link"
    if _dir_symlink(link, runtime):
        assert plan_split_roots(
            {
                "runtime_root": str(link),
                "pg_root": str(pg),
                "script_root": str(link),
                "runtime_chain": _posix_chain(link),
                "pg_chain": _posix_chain(pg),
            }
        )["kod"] == "REPARSE"
    wrong = layout["pg"].parent / "wrong-pg"
    (wrong / "pgdata").mkdir(parents=True)
    (wrong / "pgsql").mkdir()
    wrong_plan = plan_split_roots(
        {
            "runtime_root": str(runtime),
            "pg_root": str(wrong),
            "script_root": str(runtime),
            "runtime_chain": _posix_chain(runtime),
            "pg_chain": _posix_chain(wrong),
            "expected_data_directory": str(wrong / "pgdata"),
        }
    )
    assert wrong_plan["uygun"] is True
    query = plan_migration_connection(
        {
            "mode": "klon",
            "database": "mdorm_restore_split",
            "onay_ilk": False,
            "owner_url": f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_split?dbname=mdorm_keep_split",
            "live_database": "mdorm_restore_split",
            "live_host": "127.0.0.1/32",
            "live_port": port,
            "project_port": port,
            "expected_data_directory": str(data),
        }
    )
    assert query["uygun"] is False

    def migrate(directory: str, database: str, migration_database: str, migration_port: int):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(runtime)
        env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/{database}"
        env["MDORM_MIGRATION_MODE"] = "klon"
        env["MDORM_MIGRATION_DATABASE"] = migration_database
        env["MDORM_MIGRATION_PORT"] = str(migration_port)
        env["MDORM_MIGRATION_DATA_DIRECTORY"] = directory
        env.pop("PGPASSWORD", None)
        env.pop("MDORM_PG_SUPER_PASSWORD", None)
        return subprocess.run(
            [sys.executable, "-m", "alembic", "-c", str(runtime / "alembic.ini"), "upgrade", "head"],
            cwd=str(runtime),
            env=env,
            capture_output=True,
            text=True,
        )

    wrong_dir = migrate(str(wrong / "pgdata"), "mdorm_restore_split", "mdorm_restore_split", port)
    assert wrong_dir.returncode != 0
    wrong_port = migrate(str(data), "mdorm_restore_split", "mdorm_restore_split", port + 1)
    assert wrong_port.returncode != 0
    wrong_db = migrate(str(data), "mdorm_keep_split", "mdorm_restore_split", port)
    assert wrong_db.returncode != 0
    good = migrate(str(data), "mdorm_restore_split", "mdorm_restore_split", port)
    detail = ((good.stderr or "") + (good.stdout or "")).replace(PASSWORD, "***")[-900:]
    assert good.returncode == 0, detail
    owner = _engine(port, f"postgresql://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/mdorm_restore_split")
    with owner.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('alembic_version')")).scalar() is not None
        with pytest.raises(Exception):
            conn.execute(text("SELECT current_setting('data_directory')"))
        conn.rollback()
        flags = conn.execute(
            text(
                """
                SELECT rolsuper::text, rolcreatedb::text, rolcreaterole::text,
                       pg_has_role(rolname, 'pg_read_all_settings', 'MEMBER')::text,
                       pg_has_role(rolname, 'pg_read_all_data', 'MEMBER')::text
                FROM pg_roles WHERE rolname IN ('mdorm_owner', 'mdorm_app')
                ORDER BY rolname
                """
            )
        ).all()
        assert len(flags) == 2
        for row in flags:
            assert all(value in {"f", "false"} for value in row)
    keep = _engine(port, f"postgresql://mdorm_owner:{PASSWORD}@127.0.0.1:{port}/mdorm_keep_split")
    with keep.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('alembic_version')")).scalar() is None
    assert (pg / "install-manifest.json").read_bytes() == layout["before"]["manifest"]
    assert (pg / "secrets" / "mdorm-dev.env").read_bytes() == layout["before"]["secret"]
    assert not (pg / "run" / "app.pid").exists()
    assert not (pg / "run" / "app.started").exists()
    assert ATTEST_SQL in (runtime / "deploy" / "sql" / "03_cluster_attest.sql").read_text(encoding="utf-8")
