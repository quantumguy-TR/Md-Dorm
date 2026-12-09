"""stdin BOM'suz yazılır. JSON girişleri read_json_stdin kullanır."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from tests.test_geri_085 import ROOT, WIN, _pwsh

KAPILAR = (
    "Yedek-Veritabani.ps1",
    "GeriYukle-Kopya.ps1",
    "Goc-MDORM.ps1",
    "Baslat-MDORM.ps1",
    "Yukselt-Canli.ps1",
    "Prova-Yerinde.ps1",
)


def test_betiklerde_json_load_stdin_yok():
    for yol in WIN.glob("*.ps1"):
        assert "json.load(sys.stdin)" not in yol.read_text(encoding="utf-8-sig"), yol.name
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "guard_transition_path(read_json_stdin())" in ortak
    for ad in KAPILAR:
        metin = (WIN / ad).read_text(encoding="utf-8-sig")
        if ad in {"Yukselt-Canli.ps1", "Prova-Yerinde.ps1"}:
            assert "Yedek-Veritabani.ps1" in metin or "Goc-MDORM.ps1" in metin or "GeriYukle-Kopya.ps1" in metin
        else:
            assert "Invoke-MdrmPathGuard" in metin


def test_read_json_stdin_bom_ve_bos():
    kod = (
        "from mdorm.machine_io import read_json_stdin, write_json\n"
        "try:\n"
        "    write_json(read_json_stdin())\n"
        "except ValueError as exc:\n"
        "    import sys\n"
        "    sys.stderr.write(str(exc))\n"
        "    raise SystemExit(2)\n"
    )
    govde = json.dumps({"a": 1}).encode("utf-8")
    for bom in (b"", b"\xef\xbb\xbf"):
        for kodlama in (None, "utf-8"):
            ortam = os.environ.copy()
            ortam["PYTHONPATH"] = str(ROOT)
            if kodlama:
                ortam["PYTHONIOENCODING"] = kodlama
            else:
                ortam.pop("PYTHONIOENCODING", None)
            done = subprocess.run([sys.executable, "-c", kod], input=bom + govde, capture_output=True, env=ortam, check=False)
            assert done.returncode == 0, (kodlama, bom, done.stderr)
            assert json.loads(done.stdout) == {"a": 1}
    for giris, parca in ((b"", "stdin bos"), (b"\xef\xbb\xbf", "yalniz BOM")):
        ortam = os.environ.copy()
        ortam["PYTHONPATH"] = str(ROOT)
        ortam.pop("PYTHONIOENCODING", None)
        done = subprocess.run([sys.executable, "-c", kod], input=giris, capture_output=True, env=ortam, check=False)
        assert done.returncode == 2
        assert parca.encode() in done.stderr


def test_native_stdin_bomsuz():
    py = sys.executable.replace("'", "")
    govde = f"""
    . '{WIN / "Mdrm-Ortak.ps1"}'
    foreach ($ad in @('utf-8', 'yok')) {{
        if ($ad -eq 'utf-8') {{ $env:PYTHONIOENCODING = 'utf-8' }} else {{ Remove-Item Env:PYTHONIOENCODING -ErrorAction SilentlyContinue }}
        $raw = Invoke-MdrmNative -FilePath '{py}' -ArgumentList @('-c','import sys; d=sys.stdin.buffer.read(); raise SystemExit(3 if d.startswith(bytes([239,187,191])) else (0 if d.startswith(b"{{") else 4))') -StdinText '{{"a":1}}'
        if ($raw.ExitCode -ne 0) {{ throw ('stdin ' + $ad + ' cikis=' + $raw.ExitCode + ' ' + $raw.Stderr) }}
    }}
    Write-Output 'TEMIZ'
    """
    done = subprocess.run([_pwsh(), "-NoProfile", "-c", govde], text=True, capture_output=True, check=False)
    assert done.returncode == 0, (done.stdout + done.stderr)[-800:]
    assert "TEMIZ" in done.stdout


def test_stdin_tek_yardimci():
    import re

    def govdeler(metin: str) -> list[tuple[str, str]]:
        bulunan = []
        for eslesen in re.finditer(r"(?m)^function\s+([A-Za-z][A-Za-z0-9-]*)", metin):
            bas = metin.find("{", eslesen.end())
            if bas < 0:
                continue
            derinlik = 0
            for i in range(bas, len(metin)):
                if metin[i] == "{":
                    derinlik += 1
                elif metin[i] == "}":
                    derinlik -= 1
                    if derinlik == 0:
                        bulunan.append((eslesen.group(1), metin[bas : i + 1]))
                        break
        return bulunan

    for yol in WIN.glob("*.ps1"):
        metin = yol.read_text(encoding="utf-8-sig")
        for ad, govde in govdeler(metin):
            if ad == "Start-MdrmStdinProcess":
                continue
            assert "RedirectStandardInput" not in govde, (yol.name, ad)
            assert ".StandardInput" not in govde, (yol.name, ad)
        if "Start-MdrmStdinProcess" not in metin and yol.name == "Mdrm-Ortak.ps1":
            raise AssertionError("yardimci yok")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert ortak.count("RedirectStandardInput") == 1
    assert ortak.count(".StandardInput") == 1


def test_bomlu_konsol_eski_kodu_kaldirir_yeniyi_gecirir(tmp_path: Path):
    kok = tmp_path / "kurulum"
    exe = kok / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\nexec " + json.dumps(sys.executable) + ' "$@"\n', encoding="utf-8")
    exe.chmod(0o755)
    yanki = tmp_path / "yanki.py"
    yanki.write_text("import sys\nsys.stdout.buffer.write(sys.stdin.buffer.read())\n", encoding="utf-8")
    olcu = tmp_path / "olcu.py"
    olcu.write_text(
        "import sys\nd=sys.stdin.buffer.read()\nprint(len(d))\nprint(1 if d.startswith(b'\\xef\\xbb\\xbf') else 0)\n",
        encoding="utf-8",
    )
    govde = f"""
    . '{WIN / "Mdrm-Ortak.ps1"}'
    Set-MdrmInstallPython -RuntimeRoot '{kok}'
    $onceki = [Console]::InputEncoding
    $bomlu = New-Object System.Text.UTF8Encoding $true
    [Console]::InputEncoding = $bomlu
    try {{
        function Invoke-EskiPs51 {{
            param([byte[]]$Bayt)
            $psi = New-Object System.Diagnostics.ProcessStartInfo
            $psi.FileName = '{exe}'
            $psi.Arguments = '-s {yanki}'
            $psi.UseShellExecute = $false
            $psi.CreateNoWindow = $true
            $psi.RedirectStandardOutput = $true
            $psi.RedirectStandardError = $true
            $psi.RedirectStandardInput = $true
            $proc = New-Object System.Diagnostics.Process
            $proc.StartInfo = $psi
            if (-not $proc.Start()) {{ throw 'eski acilmadi' }}
            $yazici = New-Object System.IO.StreamWriter($proc.StandardInput.BaseStream, [Console]::InputEncoding)
            $yazici.Flush()
            $proc.StandardInput.BaseStream.Write($Bayt, 0, $Bayt.Length)
            [void]$proc.StandardInput.BaseStream.Close()
            $bellek = New-Object System.IO.MemoryStream
            [void]$proc.StandardOutput.BaseStream.CopyTo($bellek)
            [void]$proc.WaitForExit()
            return ,$bellek.ToArray()
        }}
        $bayt = New-Object byte[] 32
        for ($i = 0; $i -lt 32; $i++) {{ $bayt[$i] = [byte]($i + 1) }}
        $eski = Invoke-EskiPs51 -Bayt $bayt
        if ($eski.Length -ne 35 -or $eski[0] -ne 239 -or $eski[1] -ne 187 -or $eski[2] -ne 191) {{ throw ('eski BOM uretmedi: ' + $eski.Length) }}
        $yeni = Invoke-MdrmByteProcess -Arguments '{yanki}' -Stdin $bayt
        if ($yeni.Length -ne 32 -or $yeni[0] -ne 1) {{ throw ('bayt sureci: ' + $yeni.Length) }}
        $anahtar = Invoke-MdrmKeyProcess -Executable (Get-MdrmChosenPython) -Arguments '{olcu}' -Key $bayt
        if ($anahtar.ExitCode -ne 0) {{ throw $anahtar.Text }}
        $satir = @($anahtar.Text -split "`n" | Where-Object {{ $_ }})
        if ($satir[0] -ne '32' -or $satir[1] -ne '0') {{ throw ('anahtar sureci: ' + ($satir -join ',')) }}
    }} finally {{
        [Console]::InputEncoding = $onceki
    }}
    Write-Output 'AYRIK'
    """
    done = subprocess.run([_pwsh(), "-NoProfile", "-c", govde], text=True, capture_output=True, check=False)
    assert done.returncode == 0, (done.stdout + done.stderr)[-1200:]
    assert "AYRIK" in done.stdout


def test_pathguard_bomlu_ve_bomsuz(tmp_path: Path):
    kok = tmp_path / "kurulum"
    kok.mkdir()
    payload = json.dumps(
        {"path": str(kok), "root": str(kok), "chain": [{"path": str(kok), "exists": True, "reparse": False}]}
    ).encode("utf-8")
    kod = "from mdorm.cutover import guard_transition_path; from mdorm.machine_io import read_json_stdin, write_json; write_json(guard_transition_path(read_json_stdin()))"
    for bom in (b"", b"\xef\xbb\xbf"):
        for kodlama in (None, "utf-8"):
            ortam = os.environ.copy()
            ortam["PYTHONPATH"] = str(ROOT)
            if kodlama:
                ortam["PYTHONIOENCODING"] = kodlama
            else:
                ortam.pop("PYTHONIOENCODING", None)
            done = subprocess.run([sys.executable, "-c", kod], input=bom + payload, capture_output=True, env=ortam, check=False)
            assert done.returncode == 0, (kodlama, bom, done.stderr[-300:])
            assert json.loads(done.stdout)["uygun"] is True
