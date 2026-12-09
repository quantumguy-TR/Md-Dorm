"""Yerel komut stderr'i PowerShell 5.1'de sonlandırıcı olmasın."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
_NATIVE = re.compile(
    r"(?<![\w.-])& +(?:\$psql|\$pgctl|\$dumpBin|\$restore|\$initdb|\$python\b|\$venvPython|\$venv\b|\$Program\b|py\b|icacls\.exe|netstat\.exe|\(Get-MdrmChosenPython\)|\(Join-Path[^\n]*pg_ctl\.exe\))"
)


def _mask(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "#":
            while i < len(text) and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            out.append(" ")
            i += 1
            while i < len(text) and text[i] != quote:
                out.append(" " if text[i] != "\n" else "\n")
                i += 1
            if i < len(text):
                out.append(" ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def native_bulgulari(root: Path) -> list[str]:
    found: list[str] = []
    for path in sorted(root.glob("*.ps1")):
        raw = path.read_text(encoding="utf-8-sig")
        masked = _mask(raw)
        for index, line in enumerate(masked.splitlines(), 1):
            if not _NATIVE.search(line):
                continue
            original = raw.splitlines()[index - 1]
            if "-m venv" in original or "2>$null" in original:
                continue
            found.append(f"{path.name}:{index}: {original.strip()}")
    return found


def test_yerel_komut_stderr_sarmalayicida():
    assert native_bulgulari(WIN) == []
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "function Invoke-MdrmNative" in ortak
    assert "PSNativeCommandUseErrorActionPreference" in ortak
    assert "CreateNoWindow = $true" in ortak
    assert "-NoNewWindow" not in ortak
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "Write-Output $geriMetin" not in yukselt
    assert '$_.Trim() -ne "Geri alma ESIT"' in yukselt
    assert "yerinde bayragi olmadan baslatilmadi" in yukselt
    assert "Write-MdrmAtomicText -Path $manifestPath" in yukselt
    ilk = (WIN / "Ilk-Yonetici.ps1").read_text(encoding="utf-8-sig")
    assert "ignore:authlib.jose module is deprecated:DeprecationWarning" in ilk
    assert "Parola basılmadı" in ilk
    assert "Write-Output $password" not in ilk
    geri = (WIN / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8-sig")
    assert "Resolve-MdrmKaplamaKok" in geri
    assert "kaplama-kok.txt duruyor." in geri
    assert "Remove-Item -LiteralPath $kayit" not in geri
    assert yukselt.index("kaplama-kok.txt silindi.") < yukselt.index("Yerinde yükseltme tamam. Sırlar yazdırılmadı.")
    assert yukselt.index("Write-Output $karar.mesaj\n    exit 1") < yukselt.index("kaplama-kok.txt silindi.")


def _pwsh() -> str:
    found = shutil.which("pwsh")
    for path in (found, "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Betik çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def test_pwsh_notice_stderr_cikis_kodunu_bozmaz(tmp_path: Path):
    """PS 5.1, Stop iken stderr'i NativeCommandError yapar. 7'de aynı kapı tercih ile açılır."""
    pwsh = _pwsh()
    note = tmp_path / "notice.py"
    note.write_text("import sys\nsys.stderr.write('NOTICE: mdorm_attest_cluster does not exist, skipping\\n')\nprint('tamam')\n", encoding="utf-8")
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            "if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {",
            "    $PSNativeCommandUseErrorActionPreference = $true",
            "}",
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            "$native = $false",
            "try {",
            "    # PS 5.1: 2>&1 stderr'i ErrorRecord yapar; Stop iken NativeCommandError sonlandirir.",
            f'    $merged = & "{sys.executable}" "{note}" 2>&1',
            "    foreach ($item in @($merged)) {",
            "        if ($item -is [System.Management.Automation.ErrorRecord]) { Write-Error -ErrorRecord $item }",
            "    }",
            "} catch {",
            '    if ($_.FullyQualifiedErrorId -like "NativeCommandError*") { $native = $true }',
            "}",
            "if (-not $native) { throw '2>&1 NativeCommandError olusmadi' }",
            f'$out = Invoke-MdrmNative -FilePath "{sys.executable}" -ArgumentList @("{note}")',
            'if ($out.ExitCode -ne 0) { throw "cikis $($out.ExitCode)" }',
            'if ($out.Text -ne "tamam") { throw "stdout $($out.Text)" }',
            f'$parca = Invoke-MdrmNative -FilePath "{sys.executable}" -ArgumentList @("-c","import sys; print(sys.argv[1])","CREATE DATABASE mdorm_dev")',
            'if ($parca.Text -ne "CREATE DATABASE mdorm_dev") { throw "arg $($parca.Text)" }',
            'Write-Output "NOTICE_OK"',
        ]
    )
    path = tmp_path / "surucu.ps1"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "NOTICE_OK" in done.stdout
    assert "NOTICE: mdorm_attest_cluster does not exist, skipping" in done.stderr
    # Windows PowerShell 5.1 bu kapıyı her zaman açar. pwsh 7 yalnız tercih açıksa.
    if "NATIVE=True" not in done.stdout and "NATIVE=False" in done.stdout:
        assert "NOTICE_OK" in done.stdout


def test_goc_basari_cumlesi_tek():
    text = (WIN / "Goc-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert 'Write-Output "Göç başarılı. Uygulama rolü kısıtlandı. Sırlar yazdırılmadı."' in text
    assert "Göç tamam" not in text
    kur = (WIN / "Kur-TasinabilirPostgreSQL.ps1").read_text(encoding="utf-8-sig")
    baslat = (WIN / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "Invoke-MdrmServiceStart" in kur and "pg_isready.exe" in kur
    assert 'Invoke-MdrmNative -FilePath (Join-Path $pgsql "bin\\pg_ctl.exe")' not in kur
    assert "Invoke-MdrmServiceStart" in baslat and "pg_isready.exe" in baslat


def test_ps1_lastexitcode_hic_okunmaz():
    """İzinli liste yok. Mdrm-Ortak dahil her betik eski çıkış kodunu okumaz."""
    bulgu: list[str] = []
    for path in sorted(WIN.glob("*.ps1")):
        for index, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if "$LASTEXITCODE" in line:
                bulgu.append(f"{path.name}:{index}: {line.strip()}")
    assert bulgu == []


def test_pwsh_eski_cikis_kodu_gocu_dusurmez(tmp_path: Path):
    """Önceki yerel komut 1 bırakır. Başarılı sarmalayıcı ExitCode 0 döner; başarısız alembic düşer."""
    pwsh = _pwsh()
    work = tmp_path / "kok"
    work.mkdir()
    (work / "burada").write_text("evet", encoding="utf-8")
    other = tmp_path / "baska"
    other.mkdir()
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            f'Set-Location -LiteralPath "{other}"',
            f'& "{sys.executable}" -c "import sys; sys.exit(1)"',
            'if ($LASTEXITCODE -ne 1) { throw "onkosul" }',
            f'$basarili = Invoke-MdrmNative -FilePath "{sys.executable}" -ArgumentList @("-c","import os,sys; print(\'EVET\' if os.path.isfile(\'burada\') else \'YANLIS\'); sys.exit(0)") -WorkingDirectory "{work}"',
            'if ($basarili.ExitCode -ne 0) { throw "Goc basarisiz." }',
            'if ($basarili.Text.Trim() -ne "EVET") { throw "calisma dizini yanlis" }',
            f'$varsayilan = Invoke-MdrmNative -FilePath "{sys.executable}" -ArgumentList @("-c","import os; print(\'EVET\' if os.path.isfile(\'burada\') else \'YANLIS\')")',
            'if ($varsayilan.Text.Trim() -eq "EVET") { throw "calisma dizini kuruluma varsayildi" }',
            f'$dusen = Invoke-MdrmNative -FilePath "{sys.executable}" -ArgumentList @("-c","import sys; sys.exit(3)")',
            'if ($dusen.ExitCode -eq 0) { throw "basarisiz alembic gecti" }',
            'if ($LASTEXITCODE -ne 1) { throw "oturum cikis kodu sarmalayicidan guncellendi" }',
            'Write-Output "CIKIS_OK"',
        ]
    )
    path = tmp_path / "cikis.ps1"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "CIKIS_OK" in done.stdout


def test_pwsh_sunucu_baslat_cocuk_borusunu_beklemez(tmp_path: Path):
    """Ara süreç çıkar, çocuk stdout'u tutar. Başlatıcı zaman aşımında değil hemen döner."""
    pwsh = _pwsh()
    pidfile = tmp_path / "cocuk.pid"
    marker = tmp_path / "bitti.txt"
    ebeveyn = tmp_path / "ebeveyn.py"
    ebeveyn.write_text(
        "import subprocess, sys\n"
        "proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'], stdout=sys.stdout, stderr=sys.stderr)\n"
        f"open({str(pidfile)!r}, 'w', encoding='ascii').write(str(proc.pid))\n"
        "raise SystemExit(0)\n",
        encoding="utf-8",
    )
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            "$sw = [Diagnostics.Stopwatch]::StartNew()",
            f'$run = Invoke-MdrmServiceStart -FilePath "{sys.executable}" -ArgumentList @("{ebeveyn}") -TimeoutSec 20',
            'if ($run.ExitCode -ne 0) { throw "baslatici $($run.ExitCode)" }',
            'if ($sw.Elapsed.TotalSeconds -gt 5) { throw "boru kapanmasi beklendi" }',
            f'Set-Content -LiteralPath "{marker}" -Value "BORU_OK" -Encoding ascii',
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
                timeout=12,
            )
    except subprocess.TimeoutExpired as exc:
        raise AssertionError("sunucu başlatıcısı çocuk borusunda kaldı") from exc
    finally:
        if pidfile.is_file():
            try:
                os.kill(int(pidfile.read_text(encoding="ascii").strip()), 9)
            except OSError:
                pass
    assert done.returncode == 0, err.read_text(encoding="utf-8")
    assert marker.read_text(encoding="ascii").strip() == "BORU_OK"
