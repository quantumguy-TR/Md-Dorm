"""İzole PostgreSQL laboratuvarının initdb yolu. Atlama geçti sayılmaz."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def initdb_candidates(environ: dict[str, str] | None = None, roots: list[Path] | None = None) -> list[Path]:
    """Windows taşınabilir düzen: PGBIN, MDORM_PG_ROOT\\pgsql\\bin, paket kökü\\pgsql\\bin."""
    env = environ if environ is not None else os.environ
    found: list[Path] = []
    pgbin = env.get("PGBIN")
    if pgbin:
        found.append(Path(pgbin) / "initdb.exe")
    root = env.get("MDORM_PG_ROOT")
    if root:
        found.append(Path(root) / "pgsql" / "bin" / "initdb.exe")
        found.append(Path(root) / "bin" / "initdb.exe")
    for base in roots or []:
        found.append(Path(base) / "pgsql" / "bin" / "initdb.exe")
    return found


def initdb_path() -> Path | None:
    if os.name == "nt":
        package = Path(__file__).resolve().parents[1]
        for candidate in initdb_candidates(roots=[package, Path.cwd()]):
            if candidate.is_file():
                return candidate
        return None
    candidate = Path("/usr/lib/postgresql/16/bin/initdb")
    return candidate if candidate.is_file() else None


def lab_tool(initdb: Path, name: str) -> Path:
    """PGBIN içindeki yardımcı. Windows'ta ad .exe ile biter; yoksa shutil.which."""
    base = name[:-4] if name.lower().endswith(".exe") else name
    suffix = ".exe" if os.name == "nt" else ""
    direct = initdb.parent / f"{base}{suffix}"
    if direct.is_file():
        return direct
    found = shutil.which(f"{base}{suffix}") or shutil.which(base)
    if found:
        return Path(found)
    return direct


def psql_path(initdb: Path | None = None) -> str:
    source = initdb if initdb is not None else initdb_path()
    if source is None:
        found = shutil.which("psql.exe" if os.name == "nt" else "psql")
        return found or ("psql.exe" if os.name == "nt" else "psql")
    return str(lab_tool(source, "psql"))


def unix_socket_clause() -> tuple[str, Path | None]:
    """Windows'ta Unix soketi kapalıdır. POSIX yolu soket adıyla birlikte 107 baytın altında kalır."""
    if os.name == "nt":
        return "unix_socket_directories = ''", None
    short = Path(tempfile.mkdtemp(prefix="mdorms"))
    try:
        if len(os.fsencode(short)) > 80:
            raise RuntimeError("unix soket yolu 107 baytı aşıyor")
    except Exception:
        shutil.rmtree(short, ignore_errors=True)
        raise
    return f"unix_socket_directories = '{short.as_posix()}'", short


def start_postgres(pg_ctl: Path, data: Path, log: Path, timeout: float = 90):
    """pg_ctl start boruyu devralmasın. Windows postmaster aksi halde dönmez."""
    kwargs = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
        "check": False,
        "timeout": timeout,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    return subprocess.run([str(pg_ctl), "-D", str(data), "-l", str(log), "start"], **kwargs)


def stop_postgres(pg_ctl: Path, data: Path) -> None:
    """Kurulum düşse de kümeyi kapat. Çalışmayan kümeye stop zarar vermez."""
    if not data.exists():
        return
    kwargs = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
        "check": False,
        "timeout": 30,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    try:
        subprocess.run([str(pg_ctl), "-D", str(data), "stop", "-m", "immediate"], **kwargs)
    except (OSError, subprocess.TimeoutExpired):
        return


def remove_socket_dir(path: Path | None) -> None:
    if path is not None:
        shutil.rmtree(path, ignore_errors=True)


def apply_extensions(port: int, database: str, psql: str, password: str) -> None:
    """Tek kullanımlık veritabanına 01_extensions.sql uygular. pg_trgm dahil."""
    sql = Path(__file__).resolve().parents[1] / "deploy" / "sql" / "01_extensions.sql"
    done = subprocess.run(
        [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", database, "-v", "ON_ERROR_STOP=1", "-f", str(sql)],
        env={**os.environ, "PGPASSWORD": password},
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout or "01_extensions.sql")[-400:])


def lab_skip_message() -> str:
    if os.name == "nt":
        return (
            "İzole PostgreSQL laboratuvarı yok. PGBIN\\initdb.exe, "
            "MDORM_PG_ROOT\\pgsql\\bin\\initdb.exe veya paket kökü\\pgsql\\bin\\initdb.exe bulunamadı. "
            "Atlama geçti sayılmaz."
        )
    return "İzole PostgreSQL laboratuvarı yok: /usr/lib/postgresql/16/bin/initdb bulunamadı. Atlama geçti sayılmaz."
