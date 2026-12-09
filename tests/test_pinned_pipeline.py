"""Durdurma borusu gerçek PowerShell üzerinden tool_pin'e gider.

Windows PowerShell 5.1 bu dosyada yoktur. Konaktaki PowerShell, authored
Invoke-MdrmPinned fonksiyonunu adlı parametre ve boru girdisiyle çalıştırır.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.powershell_host import install_py, write_ps1

ROOT = Path(__file__).resolve().parents[1]
SHIM = r"""#!/usr/bin/env python3
import hashlib, json, os, subprocess, sys
data = sys.stdin.buffer.read()
log = os.environ.get("MDORM_PY_SHIM_LOG")
argv = sys.argv[1:]
if argv and argv[0] == "-3.12":
    argv = argv[1:]
record = {
    "argv": sys.argv[1:],
    "sha256": hashlib.sha256(data).hexdigest(),
    "bytes": len(data),
    "module": os.environ.get("MDORM_PINNED_MODULE"),
    "arg": os.environ.get("MDORM_PINNED_ARGV"),
    "pythonpath": os.environ.get("PYTHONPATH"),
    "virtual_env": os.environ.get("VIRTUAL_ENV"),
}
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=True) + "\n")
proc = subprocess.run([sys.executable, *argv], input=data)
raise SystemExit(proc.returncode)
"""
DRIVER = r"""
$ErrorActionPreference = "Stop"
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $OutputEncoding
$runtime = $env:MDORM_TEST_RUNTIME
$pg = $env:MDORM_TEST_PG
$mode = $env:MDORM_TEST_MODE
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$command = Get-Command Invoke-MdrmPinned
function Test-Pipe([string]$Name) {
    foreach ($attr in $command.Parameters[$Name].Attributes) {
        if ($attr -is [System.Management.Automation.ParameterAttribute] -and $attr.ValueFromPipeline) { return $true }
    }
    return $false
}
if (-not (Test-Pipe "Payload")) { throw "Payload boru kabul etmiyor" }
foreach ($name in @("ToolRoot", "RuntimeRoot", "Module", "Argument")) {
    if (Test-Pipe $name) { throw "$name borudan bağlanıyor" }
}
if ($mode -eq "binding") {
    try {
        "{}" | Invoke-MdrmPinned -ToolRoot (Join-Path $env:MDORM_TEST_ROOT "yok-arac") -RuntimeRoot $runtime -Module "mdorm.roots" -Argument "durdur"
        throw "eksik arac basladi"
    } catch {
        if ($_.FullyQualifiedErrorId -like "InputObjectNotBound*") { throw $_ }
        if ($_.Exception.Message -notlike "Araç başlatıcısı yok*") { throw $_ }
    }
    try {
        "{}" | Invoke-MdrmPinned -ToolRoot $env:MDORM_TEST_ROOT -RuntimeRoot $runtime -Module "mdorm.cutover" -Argument "plan"
        throw "yabanci modul basladi"
    } catch {
        if ($_.FullyQualifiedErrorId -like "InputObjectNotBound*") { throw $_ }
        if ($_.Exception.Message -notlike "Dış araç yalnız durdurma*") { throw $_ }
    }
    Write-Output "BAGLAMA"
    exit 0
}
Set-Location $runtime
$env:PYTHONPATH = $runtime
& (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Durdur-MDORM.ps1") -RuntimeRoot $runtime -PgRoot $pg
"""


def _powershell() -> str:
    found = shutil.which("pwsh") or shutil.which("powershell")
    if not found:
        pytest.skip("PowerShell yok. Boru bağlama çalıştırılmadı. Bu atlama geçti sayılmaz. Windows PowerShell 5.1 kanıtı değildir.")
    return found


def _fixture(tmp: Path) -> tuple[Path, Path]:
    runtime = tmp / "runtime"
    pg = tmp / "pg"
    (runtime / ".venv" / "Scripts").mkdir(parents=True)
    (runtime / ".venv" / "Scripts" / "python.exe").write_text("", encoding="ascii")
    (pg / "pgdata").mkdir(parents=True)
    (pg / "pgsql").mkdir()
    (runtime / "install-manifest.json").write_text(
        json.dumps({"kok": str(runtime), "port": 18717}),
        encoding="utf-8",
    )
    return runtime, pg


def _run(tmp: Path, runtime: Path, pg: Path, mode: str, tool: Path) -> subprocess.CompletedProcess[str]:
    log = tmp / "shim.jsonl"
    env = os.environ.copy()
    env.update(install_py(tmp / "bin", SHIM))
    env["PATH"] = str(tmp / "bin") + os.pathsep + env.get("PATH", "")
    env["MDORM_PY_SHIM_LOG"] = str(log)
    env["MDORM_TEST_RUNTIME"] = str(runtime)
    env["MDORM_TEST_PG"] = str(pg)
    env["MDORM_TEST_ROOT"] = str(tool)
    env["MDORM_TEST_MODE"] = mode
    env.pop("MDORM_RUNTIME_ROOT", None)
    env.pop("MDORM_PG_ROOT", None)
    env["PYTHONPATH"] = str(runtime)
    driver = tmp / "driver.ps1"
    write_ps1(driver, DRIVER)
    return subprocess.run(
        [_powershell(), "-NoProfile", "-File", str(driver)],
        text=True,
        capture_output=True,
        cwd=runtime,
        env=env,
        check=False,
        encoding="utf-8",
        errors="replace",
    )


def _temiz_arac(tmp: Path) -> Path:
    tool = tmp / "tool"
    shutil.copytree(ROOT / "mdorm", tool / "mdorm", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "deploy" / "windows", tool / "deploy" / "windows", ignore=shutil.ignore_patterns("__pycache__"))
    return tool


def test_powershell_durdur_boru_tool_pin_zinciri(tmp_path: Path):
    from tests.env_gate import require_tool_pin

    require_tool_pin()
    version = subprocess.run([_powershell(), "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"], capture_output=True, text=True, check=True)
    assert version.stdout.strip()
    runtime, pg = _fixture(tmp_path)
    tool = _temiz_arac(tmp_path)
    bound = _run(tmp_path, runtime, pg, "binding", tool)
    assert bound.returncode == 0, bound.stderr
    assert bound.stdout.strip() == "BAGLAMA"
    assert not (tmp_path / "shim.jsonl").exists()
    ran = _run(tmp_path, runtime, pg, "durdur", tool)
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.strip() == "API planı bitti. PostgreSQL durdurulmadı."
    assert "ParameterBinding" not in ran.stderr
    assert "{" not in ran.stdout
    rows = [json.loads(line) for line in (tmp_path / "shim.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["module"] for row in rows] == ["mdorm.roots", "mdorm.roots"]
    assert [row["arg"] for row in rows] == ["durdur", "yol"]
    for row in rows:
        assert row["argv"][:2] == ["-3.12", "-P"]
        assert row["argv"][2].endswith("tool_pin.py")
        assert row["pythonpath"] is None
        assert row["virtual_env"] is None
        assert row["bytes"] > 20
    assert len({row["sha256"] for row in rows}) == 2
    stop = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    ortak = (ROOT / "deploy" / "windows" / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert stop.index("Resolve-MdrmStopRecovery") < stop.index("Invoke-MdrmPinned")
    assert "$payload | Invoke-MdrmPinned -ToolRoot $ToolRoot -RuntimeRoot $RuntimeRoot -Module \"mdorm.roots\" -Argument \"durdur\"" in ortak
    assert "ValueFromPipeline = $true" in ortak
    assert "$input" not in ortak.split("function Invoke-MdrmPinned", 1)[1].split("function Resolve-MdrmStopRecovery", 1)[0]
    bad_runtime, bad_pg = _fixture(tmp_path / "bad")
    (bad_runtime / "install-manifest.json").write_text(json.dumps({"kok": str(bad_runtime), "port": 8000}), encoding="utf-8")
    failed = _run(tmp_path / "bad", bad_runtime, bad_pg, "durdur", _temiz_arac(tmp_path / "bad"))
    assert failed.returncode != 0
    assert "PostgreSQL durdurulmadı." not in failed.stdout
    assert "InputObjectNotBound" not in failed.stderr
    failed_rows = [json.loads(line) for line in (tmp_path / "bad" / "shim.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(failed_rows) == 1
    assert failed_rows[0]["arg"] == "durdur"
    assert failed_rows[0]["pythonpath"] is None
