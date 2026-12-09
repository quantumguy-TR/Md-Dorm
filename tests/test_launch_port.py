"""Kurulum manifestindeki port ile bu açılışın portu aynı kayıtta buluşur.

18717 manifest ve 18726 dinleyici, başlangıç kaydı veya açık tanık olmadan
durmaz. 8000, 8741, PostgreSQL portu ve yabancı dinleyici kapalı kalır.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from mdorm.process_tree import plan_process_stop, plan_start_port
from tests.powershell_host import install_py, write_ps1

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = r"C:\Operator\MDORM-STAGE\MDORM-DEV"
STAMP = "2026-11-08T16:11:30.7956110Z"


def _processes(listener_port: int = 18726) -> tuple[list[dict], list[dict]]:
    launcher = RUNTIME + r"\.venv\Scripts\python.exe"
    child = r"C:\Program Files\Python312\python.exe"
    processes = [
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
    listeners = [
        {"pid": 51002, "port": listener_port, "address": "127.0.0.1"},
        {"pid": 1, "port": 1, "address": "127.0.0.1"},
    ]
    return processes, listeners


def _stop(**over) -> dict:
    processes, listeners = _processes(over.pop("listener_port", 18726))
    facts = {
        "launcher_pid": 51001,
        "recorded_start": STAMP,
        "processes": processes,
        "install_root": RUNTIME,
        "listeners": listeners,
        "expected_port": 18717,
        "metadata_root": RUNTIME,
        "metadata_port": 18717,
    }
    facts.update(over)
    return plan_process_stop(**facts)


def test_manifest_18717_kayit_veya_tanikla_18726_durur():
    start = plan_start_port(manifest_port=18717, requested_port=18726, manifest_root=RUNTIME, runtime_root=RUNTIME)
    assert start["uygun"] is True
    assert json.loads(start["metin"]) == {"kok": RUNTIME, "port": 18726}
    bare = _stop()
    assert bare["uygun"] is False
    assert bare["durdurulacak"] == []
    recorded = _stop(launch_text=start["metin"])
    assert recorded["uygun"] is True
    assert recorded["durdurulacak"] == [51002, 51001]
    witnessed = _stop(port_witness=18726)
    assert witnessed["uygun"] is True
    assert witnessed["durdurulacak"] == [51002, 51001]
    assert _stop(launch_text=start["metin"], port_witness=18717)["uygun"] is False
    for port in (8000, 8741, 55432, 80, 443, 8800):
        assert plan_start_port(manifest_port=18717, requested_port=port, manifest_root=RUNTIME, runtime_root=RUNTIME)["uygun"] is False
        assert _stop(port_witness=port)["durdurulacak"] == []
    foreign = _stop(port_witness=18726, listeners=[{"pid": 3884, "port": 18726, "address": "127.0.0.1"}])
    assert foreign["uygun"] is False
    assert foreign["durdurulacak"] == []
    start_script = (ROOT / "deploy" / "windows" / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    stop_script = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert start_script.index("Save-MdrmLaunchPort") < start_script.index("Start-Process")
    assert "Set-Content -LiteralPath (Join-Path $InstallRoot \"install-manifest.json\")" not in start_script
    assert "PortTanigi" in stop_script
    assert "launch_metin" in stop_script


SHIM = r"""#!/usr/bin/env python3
import hashlib, json, os, subprocess, sys
data = sys.stdin.buffer.read()
argv = sys.argv[1:]
if argv and argv[0] == "-3.12":
    argv = argv[1:]
log = os.environ.get("MDORM_PY_SHIM_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"argv": sys.argv[1:], "pythonpath": os.environ.get("PYTHONPATH"), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}, ensure_ascii=True) + "\n")
raise SystemExit(subprocess.run([sys.executable, *argv], input=data).returncode)
"""
DRIVER = r"""
$ErrorActionPreference = "Stop"
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $OutputEncoding
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$runtime = $env:MDORM_TEST_RUNTIME
$manifest = Join-Path $runtime "install-manifest.json"
$before = [IO.File]::ReadAllText($manifest)
Save-MdrmLaunchPort -RuntimeRoot $runtime -Port 18726 -ManifestPort 18717 -ManifestRoot $runtime
if ([IO.File]::ReadAllText($manifest) -ne $before) { throw "manifest degisti" }
$launch = [IO.File]::ReadAllText((Join-Path $runtime "run\app.launch"))
$parsed = $launch | ConvertFrom-Json
if ([int]$parsed.port -ne 18726) { throw "kayit portu 18726 degil" }
if ([string]$parsed.kok -ne $runtime) { throw "kayit koku runtime degil" }
try {
    Save-MdrmLaunchPort -RuntimeRoot $runtime -Port 8000 -ManifestPort 18717 -ManifestRoot $runtime
    throw "8000 kayda yazildi"
} catch {
    if ($_.Exception.Message -like "*8000 kayda*") { throw $_ }
}
$afterBad = [IO.File]::ReadAllText((Join-Path $runtime "run\app.launch"))
if ($afterBad -ne $launch) { throw "reddedilen port kaydi degistirdi" }
$launcher = Join-Path $runtime ".venv\Scripts\python.exe"
$child = "C:\Program Files\Python312\python.exe"
$processes = @(
    @{ pid = 51001; ppid = 4; name = "python.exe"; exe = $launcher; created = "20261108161130.795611+000"; command = ('"' + $launcher + '" -m mdorm.cli serve'); started = ""; filetime = "100"; reparse = $false },
    @{ pid = 51002; ppid = 51001; name = "python.exe"; exe = $child; created = "20261108161130.953349+000"; command = ('"' + $child + '" -m mdorm.cli serve'); started = ""; filetime = "200"; reparse = $false }
)
$listeners = @(@{ pid = 51002; port = 18726; address = "127.0.0.1" }, @{ pid = 1; port = 1; address = "127.0.0.1" })
function Invoke-Plan($Extra) {
    $payload = @{ launcher_pid = 51001; recorded_start = "2026-11-08T16:11:30.7956110Z"; install_root = $runtime; metadata_root = $runtime; expected_port = 18717; metadata_port = 18717; reparse = $false; legacy_transition = $false; processes = $processes; listeners = $listeners }
    foreach ($key in $Extra.Keys) { $payload[$key] = $Extra[$key] }
    $json = $payload | ConvertTo-Json -Compress -Depth 6
    $raw = $json | Invoke-MdrmPinned -ToolRoot $env:MDORM_TEST_ROOT -RuntimeRoot $runtime -Module "mdorm.process_tree"
    if (-not $raw.Text) { throw "plan bos" }
    return $raw.Text | ConvertFrom-Json
}
$saved = Invoke-Plan @{ launch_metin = $launch }
if (-not $saved.uygun -or @($saved.durdurulacak) -notcontains 51002) { throw "kayitli 18726 durmadi" }
Remove-Item -LiteralPath (Join-Path $runtime "run\app.launch") -Force
$witness = Invoke-Plan @{ port_tanigi = 18726 }
if (-not $witness.uygun -or @($witness.durdurulacak) -notcontains 51002) { throw "tanik 18726 durmadi" }
foreach ($bad in @(8000, 8741, 55432)) {
    $refused = Invoke-Plan @{ port_tanigi = $bad }
    if ($refused.uygun -or @($refused.durdurulacak).Count -ne 0) { throw "yasak port durdu" }
}
$foreignListeners = @(@{ pid = 3884; port = 18726; address = "127.0.0.1" })
$payload = @{ launcher_pid = 51001; recorded_start = "2026-11-08T16:11:30.7956110Z"; install_root = $runtime; metadata_root = $runtime; expected_port = 18717; metadata_port = 18717; port_tanigi = 18726; reparse = $false; legacy_transition = $false; processes = $processes; listeners = $foreignListeners } | ConvertTo-Json -Compress -Depth 6
$foreignRun = $payload | Invoke-MdrmPinned -ToolRoot $env:MDORM_TEST_ROOT -RuntimeRoot $runtime -Module "mdorm.process_tree"
$foreign = $foreignRun.Text | ConvertFrom-Json
if ($foreign.uygun -or @($foreign.durdurulacak).Count -ne 0) { throw "yabanci dinleyici durdu" }
Write-Output "PORT"
"""


def test_powershell_baslat_kaydi_ve_durdur_tanigi(tmp_path: Path):
    from tests.env_gate import require_tool_pin

    require_tool_pin()
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        pytest.skip("PowerShell yok. Port zinciri çalıştırılmadı. Bu atlama geçti sayılmaz. Windows PowerShell 5.1 kanıtı değildir.")
    runtime = tmp_path / "runtime"
    (runtime / ".venv" / "Scripts").mkdir(parents=True)
    (runtime / "run").mkdir()
    manifest = runtime / "install-manifest.json"
    manifest.write_text(json.dumps({"kok": str(runtime), "port": 18717}), encoding="utf-8")
    shim_dir = tmp_path / "bin"
    env = os.environ.copy()
    env.update(install_py(shim_dir, SHIM))
    driver = tmp_path / "driver.ps1"
    write_ps1(driver, DRIVER)
    env["PATH"] = str(shim_dir) + os.pathsep + env.get("PATH", "")
    env["MDORM_TEST_ROOT"] = str(ROOT)
    env["MDORM_TEST_RUNTIME"] = str(runtime)
    env["MDORM_PY_SHIM_LOG"] = str(tmp_path / "shim.jsonl")
    env["PYTHONPATH"] = str(runtime)
    env.pop("MDORM_RUNTIME_ROOT", None)
    env.pop("MDORM_PG_ROOT", None)
    proc = subprocess.run(
        [shell, "-NoProfile", "-File", str(driver)],
        text=True,
        capture_output=True,
        cwd=runtime,
        env=env,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "PORT"
    rows = [json.loads(line) for line in (tmp_path / "shim.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[0]["argv"][:4] == ["-3.12", "-P", "-m", "mdorm.process_tree"]
    assert rows[0]["pythonpath"] == str(ROOT)
    assert any(row["argv"][2:] == ["-P", str(ROOT / "mdorm" / "tool_pin.py")] or str(ROOT / "mdorm" / "tool_pin.py") in row["argv"] for row in rows[1:])
    assert manifest.read_text(encoding="utf-8").endswith('18717}') or '"port": 18717' in manifest.read_text(encoding="utf-8")
