"""app.started köprüsü: PowerShell Get-Content, ConvertTo-Json, Python planı.

Windows PowerShell 5.1 bu dosyayı çalıştırmaz. Konakta bulunan PowerShell,
Get-Content satırını ve authored skaler yardımcıyı JSON'a çevirir.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STAMP = "2026-11-08T16:11:30.7956110Z"
RUNTIME = r"C:\Operator\MDORM-STAGE\MDORM-DEV"
EMITTER = r"""
$ErrorActionPreference = "Stop"
. $args[0]
$path = $args[1]
$raw = Get-Content -LiteralPath $path | Select-Object -First 1
$scalar = Get-MdrmScalarText $raw
if ($scalar -ne $args[2]) { throw "skaler metin dosya ile ayni degil" }
$dto = [datetime]::ParseExact($args[2], "o", [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
if (Get-MdrmScalarText $dto) { throw "DateTime skaler metin yapildi" }
$culture = [Globalization.CultureInfo]::GetCultureInfo("tr-TR")
[Threading.Thread]::CurrentThread.CurrentCulture = $culture
$cultureText = $dto.ToString("G")
$runtime = $args[3]
$launcher = $runtime + "\.venv\Scripts\python.exe"
$child = "C:\Program Files\Python312\python.exe"
$processes = @(
    @{ pid = 51001; ppid = 4; name = "python.exe"; exe = $launcher; created = "20261108161130.795611+000"; command = ('"' + $launcher + '" -m mdorm.cli serve'); started = ""; filetime = "100"; reparse = $false },
    @{ pid = 51002; ppid = 51001; name = "python.exe"; exe = $child; created = "20261108161130.953349+000"; command = ('"' + $child + '" -m mdorm.cli serve'); started = ""; filetime = "200"; reparse = $false }
)
$listeners = @(
    @{ pid = 51002; port = 18717; address = "127.0.0.1" },
    @{ pid = 1; port = 1; address = "127.0.0.1" }
)
function New-Plan([object]$Recorded) {
    return @{ launcher_pid = 51001; recorded_start = $Recorded; install_root = $runtime; metadata_root = $runtime; expected_port = 18717; metadata_port = 18717; reparse = $false; legacy_transition = $false; processes = $processes; listeners = $listeners } | ConvertTo-Json -Compress -Depth 6
}
$base = $raw.PSObject.BaseObject
$ets = [pscustomobject]@{ value = [string]::Copy($base); PSPath = "p"; PSParentPath = "parent"; PSChildName = "app.started"; PSDrive = "d"; PSProvider = "provider"; ReadCount = 1 }
$rawPlan = New-Plan $raw
$rawType = (ConvertFrom-Json $rawPlan).recorded_start.GetType().FullName
Write-Output ("MDORM_RAWTYPE " + $rawType)
Write-Output ("MDORM_GOOD " + (New-Plan $scalar))
Write-Output ("MDORM_ETS " + (New-Plan $ets))
Write-Output ("MDORM_OTHER " + (New-Plan "2026-11-08T16:11:30.0000000Z"))
Write-Output ("MDORM_CULTURE " + (New-Plan $cultureText))
Write-Output ("MDORM_DATE " + (New-Plan $dto))
"""


def _run_plan(payload: str) -> tuple[dict, int]:
    import sys

    proc = subprocess.run(
        [sys.executable, "-m", "mdorm.process_tree"],
        input=payload.encode("utf-8"),
        capture_output=True,
        cwd=ROOT,
        check=False,
    )
    return json.loads(proc.stdout.decode("utf-8")), proc.returncode


def test_powershell_json_app_started_koprusu(tmp_path: Path):
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        pytest.skip("PowerShell yok. ETS serileştirmesi çalıştırılmadı. Bu atlama geçti sayılmaz. Windows PowerShell 5.1 kanıtı değildir.")
    stamp_file = tmp_path / "app.started"
    stamp_file.write_text(STAMP + "\n", encoding="ascii")
    emitter = tmp_path / "emit.ps1"
    emitter.write_text(EMITTER, encoding="utf-8")
    ortak = ROOT / "deploy" / "windows" / "Mdrm-Ortak.ps1"
    proc = subprocess.run(
        [shell, "-NoProfile", "-File", str(emitter), str(ortak), str(stamp_file), STAMP, RUNTIME],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    rows = {}
    for line in proc.stdout.splitlines():
        kind, _, payload = line.partition(" ")
        if kind.startswith("MDORM_"):
            rows[kind] = payload
    version = subprocess.run([shell, "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"], capture_output=True, text=True, check=True)
    assert version.stdout.strip()
    assert rows["MDORM_RAWTYPE"]
    good = json.loads(rows["MDORM_GOOD"])
    assert isinstance(good["recorded_start"], str)
    assert good["recorded_start"] == STAMP
    accepted, good_code = _run_plan(rows["MDORM_GOOD"])
    assert good_code == 0
    assert accepted["kod"] == "TAMAM"
    assert accepted["durdurulacak"] == [51002, 51001]
    ets = json.loads(rows["MDORM_ETS"])
    assert isinstance(ets["recorded_start"], dict)
    assert set(ets["recorded_start"]) == {"value", "PSPath", "PSParentPath", "PSChildName", "PSDrive", "PSProvider", "ReadCount"}
    rejected, ets_code = _run_plan(rows["MDORM_ETS"])
    assert ets_code == 2
    assert rejected["kod"] == "DAMGA_TURU"
    assert rejected["durdurulacak"] == []
    other, _other_code = _run_plan(rows["MDORM_OTHER"])
    assert other["kod"] == "PID_YENIDEN"
    assert other["durdurulacak"] == []
    culture, _culture_code = _run_plan(rows["MDORM_CULTURE"])
    assert culture["kod"] == "PID_YENIDEN"
    assert culture["durdurulacak"] == []
    date_payload = json.loads(rows["MDORM_DATE"])
    assert isinstance(date_payload["recorded_start"], str)
    assert date_payload["recorded_start"] != STAMP
    assert "7956110" not in date_payload["recorded_start"]
    script = (ROOT / "deploy" / "windows" / "Durdur-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert script.index("Get-MdrmScalarText $startedRaw") < script.index('asama = "kapsam"')
    assert "ToDmtfDateTime" not in script
    assert "ParentProcessId" in script and "CreationDate" in script
