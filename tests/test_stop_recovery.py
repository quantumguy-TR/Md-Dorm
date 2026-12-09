"""Dış stage durdurması runtime Python'una düşmez.

0.1.23 kök planı script_root ayrımında KOD döner. Yeni yükleyici araç
paketini sys.path başına alır. Çalışma dizini ve PYTHONPATH runtime'da kalsa da
eski modül seçilmez.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from mdorm.roots import plan_split_roots, plan_stop_recovery
from mdorm.tool_pin import REQUIRED, verify_tool_package

ROOT = Path(__file__).resolve().parents[1]
STAMP = "2026-11-08T16:11:30.7956110Z"


def _chain(path: str, reparse: bool = False) -> list[dict]:
    return [{"path": path, "exists": True, "reparse": reparse}]


def _runtime_tree(tmp: Path) -> tuple[Path, Path]:
    runtime = tmp / "runtime"
    pg = tmp / "pg"
    (runtime / "mdorm").mkdir(parents=True)
    (runtime / ".venv" / "Scripts").mkdir(parents=True)
    (runtime / ".venv" / "Scripts" / "python.exe").write_text("", encoding="ascii")
    (pg / "pgdata").mkdir(parents=True)
    (pg / "pgsql").mkdir()
    (runtime / "mdorm" / "__init__.py").write_text('__version__ = "0.1.23.dev0"\n', encoding="utf-8")
    (runtime / "mdorm" / "roots.py").write_text(
        "import json,sys\n"
        "def main():\n"
        "    raw=json.loads(sys.stdin.read() or '{}')\n"
        "    if raw.get('script_root') and raw.get('script_root')!=raw.get('runtime_root'):\n"
        "        sys.stdout.write('{\"uygun\":false,\"kod\":\"KOD\",\"mesaj\":\"eski\"}')\n"
        "        raise SystemExit(2)\n"
        "    sys.stdout.write('{\"uygun\":true,\"kod\":\"AYRIK\"}')\n"
        "if __name__=='__main__':\n"
        "    main()\n",
        encoding="utf-8",
    )
    (runtime / "mdorm" / "process_tree.py").write_text(
        "import json,sys\n"
        "def main():\n"
        "    raw=json.loads(sys.stdin.read() or '{}')\n"
        "    if isinstance(raw.get('recorded_start'), dict):\n"
        "        sys.stdout.write('{\"uygun\":false,\"kod\":\"PID_YENIDEN\",\"durdurulacak\":[]}')\n"
        "        raise SystemExit(2)\n"
        "    sys.stdout.write('{\"uygun\":true,\"kod\":\"ESKI\",\"durdurulacak\":[],\"pids\":[]}')\n"
        "if __name__=='__main__':\n"
        "    main()\n",
        encoding="utf-8",
    )
    (runtime / "install-manifest.json").write_text(
        json.dumps({"kok": str(runtime), "port": 18717}),
        encoding="utf-8",
    )
    return runtime, pg


def _facts(runtime: Path, pg: Path, tool: Path, **over) -> dict:
    facts = {
        "amac": "durdur",
        "runtime_root": str(runtime),
        "pg_root": str(pg),
        "script_root": str(tool),
        "runtime_chain": _chain(str(runtime)),
        "pg_chain": _chain(str(pg)),
        "tool_chain": _chain(str(tool)),
        "runtime_has_pgdata": False,
        "runtime_has_pgsql": False,
        "pg_has_pgdata": True,
        "pg_has_pgsql": True,
        "tool_has_pgdata": False,
        "tool_has_pgsql": False,
        "manifest_root": str(runtime),
        "manifest_port": 18717,
        "runtime_python": str(runtime / ".venv" / "Scripts" / "python.exe"),
    }
    facts.update(over)
    return facts


def _pin(runtime: Path, module: str, argument: str, payload: dict, hostile: bool) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["MDORM_TOOL_ROOT"] = str(payload.get("script_root") or ROOT)
    env["MDORM_RUNTIME_ROOT"] = str(runtime)
    env["MDORM_PINNED_MODULE"] = module
    if argument:
        env["MDORM_PINNED_ARGV"] = argument
    else:
        env.pop("MDORM_PINNED_ARGV", None)
    env.pop("VIRTUAL_ENV", None)
    env["PYTHONSAFEPATH"] = "1"
    if hostile:
        env["PYTHONPATH"] = str(runtime)
    else:
        env.pop("PYTHONPATH", None)
    tool_root = Path(str(payload.get("script_root") or ROOT))
    return subprocess.run(
        [sys.executable, "-P", str(tool_root / "mdorm" / "tool_pin.py")],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=runtime,
        env=env,
        check=False,
    )


def _processes(runtime: Path) -> list[dict]:
    launcher = str(runtime / ".venv" / "Scripts" / "python.exe")
    child = str(runtime.parent / "base" / "python.exe")
    return [
        {
            "pid": 51001,
            "ppid": 4,
            "name": "python.exe",
            "exe": launcher,
            "created": "20261108161130.795611+000",
            "command": f'"{launcher}" -m mdorm.cli serve',
            "started": "",
            "filetime": "100",
            "reparse": False,
        },
        {
            "pid": 51002,
            "ppid": 51001,
            "name": "python.exe",
            "exe": child,
            "created": "20261108161130.953349+000",
            "command": f'"{child}" -m mdorm.cli serve',
            "started": "",
            "filetime": "200",
            "reparse": False,
        },
    ]


def _temiz_arac(tmp: Path) -> Path:
    """Canlı birleşik kökteki pgdata araç paketinin içine sayılmaz."""
    tool = tmp / "tool"
    shutil.copytree(ROOT / "mdorm", tool / "mdorm", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "deploy" / "windows", tool / "deploy" / "windows", ignore=shutil.ignore_patterns("__pycache__"))
    return tool


def test_dis_stage_eski_runtime_yerine_arac_paketini_yukler(tmp_path: Path):
    from tests.env_gate import require_tool_pin

    require_tool_pin()
    runtime, pg = _runtime_tree(tmp_path)
    tool = _temiz_arac(tmp_path)
    facts = _facts(runtime, pg, tool)
    assert plan_split_roots({**facts, "script_root": str(ROOT), "amac": "durdur"})["kod"] == "KOD"
    old = subprocess.run(
        [sys.executable, "-c", "import mdorm.roots,sys; sys.stdout.write(mdorm.roots.__file__)"],
        cwd=runtime,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        text=True,
        capture_output=True,
        check=False,
    )
    assert old.returncode == 0
    assert Path(old.stdout.strip()).resolve().is_relative_to(runtime.resolve())
    pinned = _pin(runtime, "mdorm.roots", "durdur", facts, hostile=True)
    assert pinned.returncode == 0, pinned.stderr
    plan = json.loads(pinned.stdout)
    assert plan["kod"] == "DURDURMA"
    assert plan["pg_yazilir"] is False
    assert Path(plan["modul"]).resolve().is_relative_to(tool.resolve())
    assert verify_tool_package(tool) == ""
    body = {
        "launcher_pid": 51001,
        "recorded_start": STAMP,
        "install_root": str(runtime),
        "metadata_root": str(runtime),
        "expected_port": 18717,
        "metadata_port": 18717,
        "reparse": False,
        "legacy_transition": False,
        "processes": _processes(runtime),
        "listeners": [
            {"pid": 51002, "port": 18717, "address": "127.0.0.1"},
            {"pid": 1, "port": 1, "address": "127.0.0.1"},
        ],
    }
    stopped = _pin(runtime, "mdorm.process_tree", "", body, hostile=True)
    assert stopped.returncode == 0, stopped.stderr
    decision = json.loads(stopped.stdout)
    assert decision["kod"] == "TAMAM"
    assert decision["durdurulacak"] == [51002, 51001]
    assert Path(decision["modul"]).resolve().is_relative_to(ROOT.resolve())
    rejected = _pin(
        runtime,
        "mdorm.process_tree",
        "",
        {**body, "recorded_start": {"value": STAMP, "PSPath": "p", "PSParentPath": "parent", "PSChildName": "app.started", "PSDrive": "d", "PSProvider": "provider", "ReadCount": 1}},
        hostile=True,
    )
    assert rejected.returncode == 2
    denied = json.loads(rejected.stdout)
    assert denied["kod"] == "DAMGA_TURU"
    assert denied["durdurulacak"] == []
    assert Path(denied["modul"]).resolve().is_relative_to(ROOT.resolve())
    stale = subprocess.run(
        [sys.executable, "-m", "mdorm.process_tree"],
        cwd=runtime,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        input=json.dumps({**body, "recorded_start": {"value": STAMP}}),
        text=True,
        capture_output=True,
        check=False,
    )
    assert "PID_YENIDEN" in stale.stdout
    older = _processes(runtime)
    older[1]["filetime"] = "50"
    scope = _pin(
        runtime,
        "mdorm.process_tree",
        "",
        {"asama": "kapsam", "launcher_pid": 51001, "processes": older, "install_root": str(runtime), "metadata_root": str(runtime), "expected_port": 18717},
        hostile=False,
    )
    assert scope.returncode == 0, scope.stderr
    assert 51002 not in json.loads(scope.stdout)["pids"]
    foreign = _processes(runtime)
    foreign[0]["exe"] = str(tmp_path / "other" / "python.exe")
    foreign[0]["command"] = f'"{foreign[0]["exe"]}" -m mdorm.cli serve'
    missed = _pin(runtime, "mdorm.process_tree", "", {**body, "processes": foreign}, hostile=False)
    assert json.loads(missed.stdout)["uygun"] is False
    assert plan_stop_recovery({**facts, "manifest_root": str(pg)})["kod"] == "MANIFEST"
    assert plan_stop_recovery({**facts, "manifest_port": 8000})["kod"] == "PORT"
    assert plan_stop_recovery({**facts, "runtime_python": str(tmp_path / "other" / "python.exe")})["kod"] == "VENV"
    assert plan_stop_recovery({**facts, "script_root": str(runtime / "stage")})["kod"] == "KOD"
    assert plan_stop_recovery({**facts, "tool_chain": _chain(str(ROOT), True)})["kod"] == "REPARSE"
    assert plan_stop_recovery({**facts, "tool_has_pgdata": True})["kod"] == "KOK"
    query = _pin(
        runtime,
        "mdorm.process_tree",
        "",
        {"asama": "sorgu", "pid": 51002, "ppid": 51001, "exe": r"C:\Program Files\Python312\python.exe", "created": "20261108161130.953349+000"},
        hostile=True,
    )
    assert query.returncode == 0
    assert "ParentProcessId = 51001" in query.stdout
    assert "CreationDate = '20261108161130.953349+000'" in query.stdout
    script = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    ortak = (ROOT / "deploy" / "windows" / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "Resolve-MdrmStopRecovery" in script
    assert "$ayniKok" in script
    assert script.index("Resolve-MdrmUpgradeSplit") < script.index("Resolve-MdrmStopRecovery")
    assert 'Resolve-MdrmNativePath -FilePath "py"' in ortak
    assert "-3.12 -P" in ortak
    assert 'EnvironmentVariables.Remove("PYTHONPATH")' in ortak
    pinned_body = ortak.split("function Invoke-MdrmPinned", 1)[1].split("function Resolve-MdrmStopRecovery", 1)[0]
    assert "$input" not in pinned_body
    assert "$args" not in pinned_body
    assert "$env:PYTHONPATH = $RuntimeRoot" not in ortak.split("function Resolve-MdrmStopRecovery", 1)[1]
    assert REQUIRED == (
        "mdorm/__init__.py",
        "mdorm/tool_pin.py",
        "mdorm/roots.py",
        "mdorm/process_tree.py",
        "mdorm/install_policy.py",
        "mdorm/machine_io.py",
        "deploy/windows/Durdur-MDORM.ps1",
        "deploy/windows/Mdrm-Ortak.ps1",
    )
    for name in ("Baslat-MDORM.ps1", "Goc-MDORM.ps1", "Guncelle-Betik.ps1", "GeriYukle-Kopya.ps1"):
        text = (ROOT / "deploy" / "windows" / name).read_text(encoding="utf-8-sig")
        assert "Invoke-MdrmPinned" not in text
        assert "Resolve-MdrmStopRecovery" not in text
    assert "if ($IncludePostgres -and" in script
    assert "[switch]$LegacyTransition" in script
