"""Laboratuvar soketi kısa kalır. Windows'ta Unix soketi kapalıdır."""

import os
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

from tests.pg_lab import (
    initdb_candidates,
    initdb_path,
    lab_skip_message,
    lab_tool,
    remove_socket_dir,
    start_postgres,
    stop_postgres,
    unix_socket_clause,
)


def test_pg_ctl_start_boru_devralmaz(monkeypatch, tmp_path: Path):
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs

        class Result:
            returncode = 0

        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    log = tmp_path / "pg.log"
    start_postgres(Path("pg_ctl"), tmp_path / "data", log, timeout=15)
    assert captured["args"][-1] == "start"
    assert "-l" in captured["args"] and str(log) in captured["args"]
    assert captured["kwargs"]["stdout"] is subprocess.DEVNULL
    assert captured["kwargs"]["stderr"] is subprocess.DEVNULL
    assert captured["kwargs"]["stdin"] is subprocess.DEVNULL
    assert captured["kwargs"]["timeout"] == 15
    assert "capture_output" not in captured["kwargs"]
    if os.name == "nt":
        assert captured["kwargs"]["creationflags"] & subprocess.CREATE_NO_WINDOW


def test_pg_ctl_start_gercek_ikili_pipesiz(tmp_path: Path):
    """Linux'ta gerçek pg_ctl. Boru yoksa betik döner ve pg_isready hazır der."""
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    pwsh = shutil.which("pwsh") or "/home/ubuntu/.local/pwsh/pwsh"
    if not os.access(pwsh, os.X_OK):
        pytest.skip("pwsh yok. Gerçek pg_ctl başlatıcısı çalıştırılmadı. Atlama geçti sayılmaz.")
    port = _bos_port()
    data = tmp_path / "pgdata"
    log = tmp_path / "postgres.log"
    made = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", "--auth=trust", "--encoding=UTF8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert made.returncode == 0, made.stderr[-400:]
    clause, sock = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    ready = lab_tool(initdb, "pg_isready")
    ortak = Path(__file__).resolve().parents[1] / "deploy" / "windows" / "Mdrm-Ortak.ps1"
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{ortak}"',
            f'$run = Invoke-MdrmServiceStart -FilePath "{pg_ctl}" -ArgumentList @("-D","{data}","-l","{log}","start") -TimeoutSec 30',
            'if ($run.ExitCode -ne 0) { throw "pg_ctl $($run.ExitCode)" }',
            f'Wait-MdrmPgReady -PgIsReady "{ready}" -Port {port} -TimeoutSec 20',
            f'Set-Content -LiteralPath "{tmp_path / "hazir.txt"}" -Value "HAZIR" -Encoding ascii',
        ]
    )
    path = tmp_path / "baslat.ps1"
    path.write_text(script, encoding="utf-8")
    err = tmp_path / "err.txt"
    try:
        with err.open("w", encoding="utf-8") as handle:
            done = subprocess.run(
                [pwsh, "-NoProfile", "-File", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=handle,
                check=False,
                timeout=40,
            )
        detail = err.read_text(encoding="utf-8")
        if log.is_file():
            detail += log.read_text(encoding="utf-8", errors="replace")[-400:]
        assert done.returncode == 0, detail
        assert (tmp_path / "hazir.txt").read_text(encoding="ascii").strip() == "HAZIR"
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock)


def _bos_port() -> int:
    with socket.socket() as bag:
        bag.bind(("127.0.0.1", 0))
        return int(bag.getsockname()[1])


def test_initdb_tasinabilir_duzeni_ve_ortam(tmp_path: Path):
    layout = tmp_path / "pgsql" / "bin" / "initdb.exe"
    layout.parent.mkdir(parents=True)
    layout.write_bytes(b"")
    found = initdb_candidates({}, [tmp_path])
    assert found[0] == layout
    via_env = initdb_candidates({"PGBIN": str(tmp_path / "pgsql" / "bin"), "MDORM_PG_ROOT": str(tmp_path)}, [])
    assert via_env[0] == layout
    assert via_env[1] == layout


def test_lab_araci_exe_ve_which(monkeypatch, tmp_path: Path):
    bindir = tmp_path / "pgsql" / "bin"
    bindir.mkdir(parents=True)
    initdb = bindir / ("initdb.exe" if os.name == "nt" else "initdb")
    psql = bindir / ("psql.exe" if os.name == "nt" else "psql")
    initdb.write_bytes(b"")
    psql.write_bytes(b"")
    assert lab_tool(initdb, "psql") == psql
    assert lab_tool(initdb, "psql").name.endswith(".exe" if os.name == "nt" else "psql")
    missing = tmp_path / "bos" / ("initdb.exe" if os.name == "nt" else "initdb")
    fallback = tmp_path / "elsewhere" / ("createdb.exe" if os.name == "nt" else "createdb")

    def which(name: str):
        return str(fallback) if "createdb" in name else None

    monkeypatch.setattr("tests.pg_lab.shutil.which", which)
    assert lab_tool(missing, "createdb") == fallback


def test_unix_socket_ayari_kisa():
    clause, path = unix_socket_clause()
    try:
        if os.name == "nt":
            assert clause == "unix_socket_directories = ''"
            assert path is None
        else:
            assert path is not None and path.is_dir()
            assert len(os.fsencode(path)) <= 80
            assert clause == f"unix_socket_directories = '{path.as_posix()}'"
    finally:
        remove_socket_dir(path)
