"""Komut satırı yalnız kanıtlanan runtime PID'lerinde okunur."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from mdorm.process_tree import command_process_query, global_process_query, plan_command_scope

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = r"C:\Operator\MDORM-STAGE\MDORM-DEV"
PG = r"C:\Operator\MDORM-DEV"


def _row(pid: int, ppid: int, exe: str, filetime: str) -> dict:
    return {"pid": pid, "ppid": ppid, "exe": exe, "name": "python.exe", "command": "", "started": "", "filetime": filetime, "reparse": False}


def test_yanlis_kok_ve_port_komut_okumaz():
    launcher = _row(51001, 4, RUNTIME + r"\.venv\Scripts\python.exe", "100")
    child = _row(51002, 51001, r"C:\Program Files\Python312\python.exe", "200")
    foreign = _row(3884, 4, r"C:\other\app.exe", "50")
    live = _row(2672, 4, PG + r"\.venv\Scripts\python.exe", "80")
    processes = [launcher, child, foreign, live]
    scope = plan_command_scope(
        launcher_pid=51001,
        processes=processes,
        install_root=RUNTIME,
        metadata_root=RUNTIME,
        expected_port=18717,
    )
    assert scope["oku"] is True
    assert scope["pids"] == [51001, 51002]
    assert 3884 not in scope["pids"]
    assert 2672 not in scope["pids"]
    assert plan_command_scope(launcher_pid=51001, processes=processes, install_root=RUNTIME, metadata_root=PG, expected_port=18717)["pids"] == []
    assert plan_command_scope(launcher_pid=2672, processes=processes, install_root=RUNTIME, metadata_root=RUNTIME, expected_port=18717)["pids"] == []
    assert plan_command_scope(launcher_pid=51001, processes=processes, install_root=RUNTIME, metadata_root=RUNTIME, expected_port=8000)["pids"] == []
    assert plan_command_scope(launcher_pid=51001, processes=processes, install_root=RUNTIME, metadata_root=RUNTIME, expected_port=8741, reparse=True)["pids"] == []
    query = global_process_query()
    assert "CommandLine" not in query and "Environment" not in query
    assert query.startswith("SELECT ProcessId, ParentProcessId, Name, ExecutablePath, CreationDate FROM Win32_Process")
    created = "20261108154600.123456+000"
    path = RUNTIME + r"\.venv\Scripts\python.exe"
    scoped = command_process_query(51002, 51001, path, created)
    assert scoped is not None
    assert scoped.startswith("SELECT ProcessId, CommandLine FROM Win32_Process WHERE ")
    assert "ProcessId = 51002" in scoped
    assert "ParentProcessId = 51001" in scoped
    assert "ExecutablePath = " in scoped
    assert "CreationDate = '20261108154600.123456+000'" in scoped
    assert "SELECT *" not in scoped
    assert command_process_query(51002, 51001, path, "") is None
    assert command_process_query(51002, 51001, path, "2026-11-08T15:46:00") is None
    assert command_process_query("051002", 51001, path, created) is None
    assert command_process_query(51002, None, path, created) is None
    assert command_process_query(51002, 51001, r"C:\Operator\MDORM~1\python.exe", created) is None
    assert command_process_query(51002, 51001, r"C:\rt\..\python.exe", created) is None
    assert "ProcessId = 51002 AND ParentProcessId = " in scoped
    reused = {"ppid": 4, "exe": r"C:\other\secret.exe", "created": "20261108160000.000000+000"}
    assert f"ParentProcessId = {reused['ppid']}" not in scoped
    assert reused["created"] not in scoped
    assert "secret.exe" not in scoped
    script = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert query in script
    assert "command_process_query" in script
    assert "SELECT ProcessId, CommandLine FROM Win32_Process WHERE ProcessId = $" not in script
    assert "Get-CimInstance Win32_Process |" not in script
    assert "$_.CommandLine" not in script
    start = (ROOT / "deploy" / "windows" / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    ortak = (ROOT / "deploy" / "windows" / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "SELECT ProcessId, CreationDate FROM Win32_Process WHERE ProcessId" in start
    assert "SELECT ProcessId, ExecutablePath FROM Win32_Process WHERE ProcessId" in ortak
    assert "Environment" not in script


def test_pid_yeniden_kullanimi_eski_kimlik_sorgusuna_uymaz():
    created = "20261108154600.123456+000"
    path = r"C:\Operator\MDORM-STAGE\MDORM-DEV\.venv\Scripts\python.exe"
    query = command_process_query(51002, 51001, path, created)
    assert query is not None
    escaped = path.replace("\\", "\\\\")
    assert f"ExecutablePath = '{escaped}'" in query
    assert f"CreationDate = '{created}'" in query
    assert f"ParentProcessId = 51001" in query
    reused_creation = "20261108160000.000000+000"
    reused_path = r"C:\other\secret.exe"
    assert reused_creation not in query
    assert "secret.exe" not in query
    assert command_process_query(51002, 80, path, reused_creation) != query
    assert command_process_query(51002, 51001, path, "20261108154600.123456+060") != query
    assert command_process_query(51002, 51001, path, "not-a-dmtf") is None


def test_betik_alanlariyla_taban_cocuk_durdurma_kumesine_girer():
    from mdorm.process_tree import plan_process_stop

    launcher_exe = RUNTIME + r"\.venv\Scripts\python.exe"
    child_exe = r"C:\Program Files\Python312\python.exe"
    processes = [
        {"pid": 51001, "ppid": 4, "name": "python.exe", "exe": launcher_exe, "created": "20261108154600.123456+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 51002, "ppid": 51001, "name": "python.exe", "exe": child_exe, "created": "20261108154601.000000+000", "command": "", "started": "", "filetime": "", "reparse": False},
        {"pid": 3884, "ppid": 4, "name": "python.exe", "exe": r"C:\other\python.exe", "created": "20261108150000.000000+000", "command": "SECRET", "started": "", "filetime": "", "reparse": False},
        {"pid": 2672, "ppid": 4, "name": "python.exe", "exe": PG + r"\.venv\Scripts\python.exe", "created": "20261108154000.000000+000", "command": "SECRET", "started": "", "filetime": "", "reparse": False},
    ]
    scope = plan_command_scope(launcher_pid=51001, processes=processes, install_root=RUNTIME, metadata_root=RUNTIME, expected_port=18717)
    assert scope["pids"] == [51001, 51002]
    for row in processes:
        if row["pid"] in scope["pids"]:
            row["command"] = f'"{row["exe"]}" -m mdorm.cli serve'
    plan = plan_process_stop(
        launcher_pid=51001,
        recorded_start="2026-11-08T15:46:00.123456+00:00",
        processes=processes,
        install_root=RUNTIME,
        listeners=[{"pid": 51002, "port": 18717, "address": "127.0.0.1"}],
        expected_port=18717,
        metadata_root=RUNTIME,
        metadata_port=18717,
    )
    assert plan["uygun"] is True
    assert 51002 in plan["durdurulacak"]
    assert 3884 not in plan["durdurulacak"]
    assert 2672 not in plan["durdurulacak"]
    shifted = [dict(row) for row in processes]
    shifted[1]["created"] = "20261108154601.000000+060"
    shifted[1]["command"] = ""
    assert 51002 not in plan_command_scope(launcher_pid=51001, processes=shifted, install_root=RUNTIME, metadata_root=RUNTIME, expected_port=18717)["pids"]
    culture = [dict(row) for row in processes]
    culture[0]["created"] = "11/8/2026 3:46:00 PM"
    culture[1]["created"] = "11/8/2026 3:46:01 PM"
    culture[1]["command"] = ""
    assert 51002 not in plan_command_scope(launcher_pid=51001, processes=culture, install_root=RUNTIME, metadata_root=RUNTIME, expected_port=18717)["pids"]
    assert command_process_query(51002, 51001, child_exe, "11/8/2026 3:46:01 PM") is None
    script = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert script.index("Get-Process") < script.index('asama = "kapsam"')
    assert "-is [string]" in script
    assert "ToDmtfDateTime" not in script


def _spawn(root: Path, marker: str) -> subprocess.Popen:
    """Yürütülebilir yol .venv altında kalır. Ölü kopya sahte geçiş değildir.

    Linux kopyası PYTHONHOME ile kurulum önekini kullanır. Windows venv
    python.exe pyvenv.cfg olmadan 106 ile çıkar; orada gerçek venv kurulur.
    """
    env = os.environ.copy()
    if os.name == "nt":
        created = subprocess.run(
            [sys.executable, "-m", "venv", "--without-pip", str(root)],
            capture_output=True,
            text=True,
            check=False,
        )
        exe = root / "Scripts" / "python.exe"
        if created.returncode != 0 or not exe.is_file() or not (root / "pyvenv.cfg").is_file():
            detail = (created.stderr or created.stdout or "pyvenv.cfg yok")[-500:]
            raise AssertionError(f"Windows venv kurulamadı: {detail}")
        env.pop("PYTHONHOME", None)
    else:
        exe = root / "bin" / "python.exe"
        exe.parent.mkdir(parents=True, exist_ok=True)
        if exe.exists():
            exe.unlink()
        shutil.copy(os.path.realpath(sys.executable), exe)
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        env["PYTHONHOME"] = sys.base_prefix
    proc = subprocess.Popen(
        [str(exe), "-c", "import time; time.sleep(30)", marker],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=env,
    )
    try:
        code = proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        return proc
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    raise AssertionError(f"aday süreç hemen çıktı ({code}): {err[:500]}")


def _image(pid: int) -> str:
    if os.name != "nt":
        return os.readlink(f"/proc/{pid}/exe")
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise OSError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            raise OSError(ctypes.get_last_error())
        return buf.value
    finally:
        kernel.CloseHandle(handle)


def test_bayat_pid_baska_sureci_secmez():
    from mdorm.process_tree import plan_stale_record

    dead = plan_stale_record(pid_alive=False, recorded_start="2026-11-12T08:19:07.578654+03:00", live_start="")
    assert dead["bayat"] is True
    assert dead["durdurulacak"] == []
    assert dead["app_started_yaz"] is False
    assert dead["arsivle"] is True
    reused = plan_stale_record(
        pid_alive=True,
        recorded_start="2026-11-12T08:19:07.578654+00:00",
        live_start="2026-11-12T09:19:07.578654+00:00",
    )
    assert reused["bayat"] is True and reused["neden"] == "FILETIME"
    assert reused["durdurulacak"] == []
    same = plan_stale_record(
        pid_alive=True,
        recorded_start="2026-11-12T08:19:07.578654+00:00",
        live_start="2026-11-12T08:19:07.900000+00:00",
    )
    assert same["bayat"] is False and same["app_started_yaz"] is False
    script = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert script.index("plan_stale_record") < script.index("Stop-Process")
    assert script.index("plan_stale_record") < script.index("if ($IncludePostgres -and")
    assert "app.started sahte yazılmaz." in script
    assert "Set-Content -LiteralPath $startedFile" not in script


def test_gercek_proc_komut_satiri_yalniz_adayda(tmp_path: Path):
    runtime = tmp_path / "runtime"
    launcher = _spawn(runtime / ".venv", "mdorm-aday-runtime")
    foreign_env = os.environ.copy()
    foreign_env["PYTHONHOME"] = sys.base_prefix
    foreign = subprocess.Popen(
        [os.path.realpath(sys.executable), "-c", "import time; time.sleep(30)", "mdorm-yabanci"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=foreign_env,
    )
    pg_proc = _spawn(tmp_path / "pg" / ".venv", "mdorm-aday-pg")
    opened: list[int] = []

    def read_command(pid: int) -> str:
        opened.append(pid)
        if os.name == "nt":
            return _image(pid)
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode()

    try:
        processes = [_proc(pid) for pid in (launcher.pid, foreign.pid, pg_proc.pid)]
        scope = plan_command_scope(
            launcher_pid=launcher.pid,
            processes=processes,
            install_root=str(runtime),
            metadata_root=str(runtime),
            expected_port=18717,
        )
        assert scope["pids"] == [launcher.pid]
        seen = [read_command(pid) for pid in scope["pids"]]
        assert opened == [launcher.pid]
        if os.name != "nt":
            assert "mdorm-aday-runtime" in seen[0]
            assert "mdorm-aday-pg" not in seen[0]
            assert "mdorm-yabanci" not in seen[0]
        assert foreign.pid not in opened
        assert pg_proc.pid not in opened
        wrong = plan_command_scope(
            launcher_pid=launcher.pid,
            processes=processes,
            install_root=str(runtime),
            metadata_root=str(tmp_path / "pg"),
            expected_port=18717,
        )
        assert wrong["pids"] == []
    finally:
        for proc in (launcher, foreign, pg_proc):
            proc.kill()
            proc.wait(timeout=5)


def _parent(pid: int) -> int:
    if os.name != "nt":
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rest = stat[stat.rfind(")") + 2 :].split()
        return int(rest[1])
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    snap = kernel.CreateToolhelp32Snapshot(0x00000002, 0)
    if snap == wintypes.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error())
    entry = Entry()
    entry.dwSize = ctypes.sizeof(entry)
    try:
        found = kernel.Process32FirstW(snap, ctypes.byref(entry))
        while found:
            if int(entry.th32ProcessID) == pid:
                return int(entry.th32ParentProcessID)
            found = kernel.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snap)
    raise OSError(pid)


def _proc(pid: int) -> dict:
    exe = _image(pid) if os.name == "nt" else os.readlink(f"/proc/{pid}/exe")
    filetime = "1"
    if os.name != "nt":
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        filetime = stat[stat.rfind(")") + 2 :].split()[19]
    return {
        "pid": pid,
        "ppid": _parent(pid),
        "exe": exe,
        "name": Path(exe).name,
        "command": "",
        "started": "",
        "filetime": filetime,
        "reparse": Path(exe).is_symlink(),
    }
