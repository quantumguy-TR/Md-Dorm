"""Windows kimlik dalı taklit edilir. Linux dalı yüklenen paketi okur."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from mdorm.eski_kimlik import kanitla_linux
from tests.test_geri_085 import ROOT, WIN, _pwsh


def _agac(kok: Path, surum: str) -> None:
    (kok / "mdorm").mkdir(parents=True)
    (kok / ".venv" / "Scripts").mkdir(parents=True)
    (kok / "mdorm" / "__init__.py").write_text(f'__version__ = "{surum}"\n', encoding="utf-8")


def _pwsh_karar(govde: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [_pwsh(), "-NoProfile", "-c", govde],
        text=True,
        capture_output=True,
        check=False,
    )


def _nesne(pid: int, ebeveyn: int, exe: str, zaman: str) -> str:
    return (
        "@{ ProcessId = "
        + str(pid)
        + "; ParentProcessId = "
        + str(ebeveyn)
        + "; Name = 'python.exe'; ExecutablePath = '"
        + exe
        + "'; CommandLine = '"
        + exe
        + " -m mdorm.cli serve'; CreationDate = [datetime]::Parse('"
        + zaman
        + "') }"
    )


def test_windows_dal_saglikli_eski_surum(tmp_path: Path):
    eski = tmp_path / "MDORM-0.1.100"
    _agac(eski, "0.0.0-disk")
    (eski / ".venv" / "pyvenv.cfg").write_text("home = C:\\Program Files\\Python312\n", encoding="utf-8")
    kok = str(eski)
    ebeveyn = kok.replace("/", "\\") + "\\.venv\\Scripts\\python.exe"
    govde = textwrap.dedent(
        f"""
        . '{WIN / "Mdrm-Ortak.ps1"}'
        $script:adres = '0.0.0.0'
        function Get-NetTCPConnection {{
            [CmdletBinding()]
            param($LocalPort, $State)
            return @([pscustomobject]@{{ LocalAddress = $script:adres; LocalPort = 8741; RemoteAddress = '0.0.0.0'; RemotePort = 0; State = 'Listen'; OwningProcess = 50 }})
        }}
        function Get-CimInstance {{
            [CmdletBinding()]
            param($ClassName, $Filter)
            $id = [int]($Filter -replace 'ProcessId=', '')
            if ($id -eq 50) {{ return [pscustomobject]{_nesne(50, 10, "C:\\Program Files\\Python312\\python.exe", "2026-11-25T08:37:08Z")} }}
            if ($id -eq 10) {{ return [pscustomobject]{_nesne(10, 4, ebeveyn, "2026-11-25T08:37:07Z")} }}
            return $null
        }}
        $karar = Test-MdrmWindowsKimlik -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir'
        if (-not $karar.uygun) {{ throw ('yanlis negatif: ' + ($karar.neden -join ',')) }}
        $script:adres = '[::]'
        $alt = Test-MdrmWindowsKimlik -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '' -SaglikDurum 'hazir'
        if (-not $alt.uygun) {{ throw ('kimliksiz 0.1.100: ' + ($alt.neden -join ',')) }}
        $ayni = Test-MdrmAyniYol 'C:\\Operator\\MDORM-0.1.100\\.venv\\Scripts\\python.exe' 'C:\\Operator\\MDORM-0.1.1000\\.venv\\Scripts\\python.exe'
        if ($ayni) {{ throw 'onek cakismasi ayni yol sayildi' }}
        Write-Output 'SAGLIKLI'
        """
    )
    sonuc = _pwsh_karar(govde)
    assert sonuc.returncode == 0, (sonuc.stdout + sonuc.stderr)[-800:]
    assert "SAGLIKLI" in sonuc.stdout


def test_windows_dal_baska_surec_ve_yeni_surum(tmp_path: Path):
    kok = "C:\\Operator\\MDORM-0.1.100"
    govde = textwrap.dedent(
        f"""
        . '{WIN / "Mdrm-Ortak.ps1"}'
        $script:senaryo = 'baska'
        function Get-NetTCPConnection {{
            [CmdletBinding()]
            param($LocalPort, $State)
            return @([pscustomobject]@{{ LocalAddress = '0.0.0.0'; LocalPort = 8741; RemoteAddress = '0.0.0.0'; RemotePort = 0; State = 'Listen'; OwningProcess = 50 }})
        }}
        function Get-CimInstance {{
            [CmdletBinding()]
            param($ClassName, $Filter)
            $id = [int]($Filter -replace 'ProcessId=', '')
            if ($script:senaryo -eq 'olu' -and $id -eq 10) {{ return $null }}
            if ($id -eq 50) {{
                $ebeveyn = 10
                if ($script:senaryo -eq 'baska') {{ $ebeveyn = 77 }}
                if ($script:senaryo -eq 'onek') {{ $ebeveyn = 11 }}
                return [pscustomobject]@{{ ProcessId = 50; ParentProcessId = $ebeveyn; Name = 'python.exe'; ExecutablePath = 'C:\\Program Files\\Python312\\python.exe'; CommandLine = 'C:\\Program Files\\Python312\\python.exe' }}
            }}
            if ($id -eq 10) {{ return [pscustomobject]@{{ ProcessId = 10; ParentProcessId = 4; Name = 'python.exe'; ExecutablePath = '{kok}\\.venv\\Scripts\\python.exe'; CommandLine = '{kok}\\.venv\\Scripts\\python.exe' }} }}
            if ($id -eq 77) {{ return [pscustomobject]@{{ ProcessId = 77; ParentProcessId = 4; Name = 'python.exe'; ExecutablePath = 'C:\\Baska\\.venv\\Scripts\\python.exe'; CommandLine = 'C:\\Baska\\.venv\\Scripts\\python.exe' }} }}
            if ($id -eq 11) {{ return [pscustomobject]@{{ ProcessId = 11; ParentProcessId = 4; Name = 'python.exe'; ExecutablePath = 'C:\\Operator\\MDORM-0.1.1000\\.venv\\Scripts\\python.exe'; CommandLine = 'C:\\Operator\\MDORM-0.1.1000\\.venv\\Scripts\\python.exe' }} }}
            return $null
        }}
        function Assert-Red {{
            param($Ad, $Karar, $Beklenen)
            if ($Karar.uygun) {{ throw ('yanlis pozitif: ' + $Ad) }}
            if (($Karar.neden -join ',') -notmatch $Beklenen) {{ throw ($Ad + ' neden=' + ($Karar.neden -join ',')) }}
        }}
        $baska = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=50'),
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=77')
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312'
        Assert-Red 'baska ebeveyn' $baska 'YOL|PID'
        $script:senaryo = 'onek'
        $onek = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=50'),
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=11')
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 11 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312'
        Assert-Red 'onek' $onek 'YOL'
        $script:senaryo = 'yeni'
        $yeni = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=50'),
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=10')
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.112.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312'
        Assert-Red 'yeni surum' $yeni 'SURUM'
        $script:senaryo = 'olu'
        $olu = Test-MdrmWindowsKimlik -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir'
        Assert-Red 'olu pid' $olu 'PID'
        $script:adresJ = '127.0.0.1'
        $joker = Test-MdrmWindowsKimlikKarar -Baglantilar @([pscustomobject]@{{ LocalAddress = '127.0.0.1'; LocalPort = 8741; RemoteAddress = '0.0.0.0'; RemotePort = 0; State = 'Listen'; OwningProcess = 50 }}) -Surecler @(
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=50'),
            (Get-CimInstance -ClassName Win32_Process -Filter 'ProcessId=10')
        ) -Kok '{kok}' -Port 8741 -Dinleme ('0.0.' + '0.0') -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312'
        Assert-Red 'manifest joker' $joker 'YOL'
        Write-Output 'AYRIK'
        """
    )
    sonuc = _pwsh_karar(govde)
    assert sonuc.returncode == 0, (sonuc.stdout + sonuc.stderr)[-1200:]
    assert "AYRIK" in sonuc.stdout


def test_windows_yol_limited_ve_zaman(tmp_path: Path):
    eski = tmp_path / "MDORM-0.1.100"
    _agac(eski, "0.0.0-disk")
    (eski / ".venv" / "pyvenv.cfg").write_text("home = C:\\Program Files\\Python312\n", encoding="utf-8")
    kok = str(eski)
    govde = textwrap.dedent(
        f"""
        . '{WIN / "Mdrm-Ortak.ps1"}'
        $script:sinirli = $true
        function Get-NetTCPConnection {{
            [CmdletBinding()]
            param($LocalPort, $State)
            return @([pscustomobject]@{{ LocalAddress = '0.0.0.0'; LocalPort = 8741; RemoteAddress = '0.0.0.0'; RemotePort = 0; State = 'Listen'; OwningProcess = 50 }})
        }}
        function Get-CimInstance {{
            [CmdletBinding()]
            param($ClassName, $Filter)
            $id = [int]($Filter -replace 'ProcessId=', '')
            $zaman = '2026-11-25T08:37:07Z'
            if ($id -eq 50) {{ $zaman = '2026-11-25T08:37:08Z' }}
            return [pscustomobject]@{{ ProcessId = $id; ParentProcessId = $(if ($id -eq 50) {{ 10 }} else {{ 4 }}); Name = 'python.exe'; ExecutablePath = $null; CommandLine = ''; CreationDate = [datetime]::Parse($zaman) }}
        }}
        function Get-MdrmSinirliGoruntu {{
            param([int]$ProcessId)
            if (-not $script:sinirli) {{ return '' }}
            if ($ProcessId -eq 50) {{ return 'C:\\Program Files\\Python312\\python.exe' }}
            if ($ProcessId -eq 10) {{ return (Get-MdrmVenvPython -Kok '{kok}') }}
            return ''
        }}
        $iyi = Test-MdrmWindowsKimlik -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir'
        if (-not $iyi.uygun) {{ throw ('limited yol: ' + ($iyi.neden -join ',')) }}
        $script:sinirli = $false
        $bos = Test-MdrmWindowsKimlik -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir'
        if ($bos.uygun -or (($bos.neden -join ',') -notmatch 'YOL_OKUNAMADI')) {{ throw ('bos yol: ' + ($bos.neden -join ',')) }}
        $erken = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            [pscustomobject]@{{ ProcessId = 50; ParentProcessId = 10; ExecutablePath = 'C:\\Program Files\\Python312\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:06Z') }},
            [pscustomobject]@{{ ProcessId = 10; ParentProcessId = 4; ExecutablePath = '{kok}\\.venv\\Scripts\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:07Z') }}
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312'
        if ($erken.uygun -or (($erken.neden -join ',') -notmatch 'ZAMAN')) {{ throw ('erken dinleyen: ' + ($erken.neden -join ',')) }}
        $dosya = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            [pscustomobject]@{{ ProcessId = 50; ParentProcessId = 10; ExecutablePath = 'C:\\Program Files\\Python312\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:08Z') }},
            [pscustomobject]@{{ ProcessId = 10; ParentProcessId = 4; ExecutablePath = '{kok}\\.venv\\Scripts\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:07Z') }}
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312' -PidDosyaZamani ([datetime]::Parse('2026-11-25T08:37:04Z'))
        if ($dosya.uygun -or (($dosya.neden -join ',') -notmatch 'ZAMAN')) {{ throw ('eski pid dosyasi: ' + ($dosya.neden -join ',')) }}
        $tolerans = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            [pscustomobject]@{{ ProcessId = 50; ParentProcessId = 10; ExecutablePath = 'C:\\Program Files\\Python312\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:08Z') }},
            [pscustomobject]@{{ ProcessId = 10; ParentProcessId = 4; ExecutablePath = '{kok}\\.venv\\Scripts\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:07Z') }}
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312' -PidDosyaZamani ([datetime]::Parse('2026-11-25T08:37:06Z'))
        if (-not $tolerans.uygun) {{ throw ('iki saniye: ' + ($tolerans.neden -join ',')) }}
        $sonra = Test-MdrmWindowsKimlikKarar -Baglantilar @(Get-NetTCPConnection -LocalPort 8741 -State Listen) -Surecler @(
            [pscustomobject]@{{ ProcessId = 50; ParentProcessId = 10; ExecutablePath = 'C:\\Program Files\\Python312\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:08Z') }},
            [pscustomobject]@{{ ProcessId = 10; ParentProcessId = 4; ExecutablePath = '{kok}\\.venv\\Scripts\\python.exe'; CreationDate = [datetime]::Parse('2026-11-25T08:37:07Z') }}
        ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312' -PidDosyaZamani ([datetime]::Parse('2026-11-25T08:37:09Z'))
        if (-not $sonra.uygun) {{ throw ('canli zaman: ' + ($sonra.neden -join ',')) }}
        Write-Output 'YOL'
        """
    )
    sonuc = _pwsh_karar(govde)
    assert sonuc.returncode == 0, (sonuc.stdout + sonuc.stderr)[-1500:]
    assert "YOL" in sonuc.stdout


def test_creationdate_yerel_sapma_ve_tolerans(tmp_path: Path):
    eski = tmp_path / "MDORM-0.1.100"
    _agac(eski, "0.0.0-disk")
    (eski / ".venv" / "pyvenv.cfg").write_text("home = C:\\Program Files\\Python312\n", encoding="utf-8")
    kok = str(eski)
    govde = textwrap.dedent(
        f"""
        . '{WIN / "Mdrm-Ortak.ps1"}'
        $utcBes = ConvertTo-MdrmUtc -Deger '20261125083707.000000+180'
        if ($utcBes.ToUniversalTime().ToString('HH:mm:ss') -ne '05:37:07') {{ throw $utcBes }}
        $utcOnAlti = ConvertTo-MdrmUtc -Deger '20261125083707.000000-480'
        if ($utcOnAlti.ToUniversalTime().ToString('HH:mm:ss') -ne '16:37:07') {{ throw $utcOnAlti }}
        function Karar {{
            param($Sapma, $Dosya)
            $bas = [datetime]::Parse('2026-11-25T08:37:07')
            $din = [datetime]::Parse('2026-11-25T08:37:08')
            return Test-MdrmWindowsKimlikKarar -Baglantilar @([pscustomobject]@{{ LocalAddress = '0.0.0.0'; LocalPort = 8741; State = 'Listen'; OwningProcess = 50 }}) -Surecler @(
                [pscustomobject]@{{ ProcessId = 50; ParentProcessId = 10; ExecutablePath = 'C:\\Program Files\\Python312\\python.exe'; CreationDate = $din }},
                [pscustomobject]@{{ ProcessId = 10; ParentProcessId = 4; ExecutablePath = (Get-MdrmVenvPython -Kok '{kok}'); CreationDate = $bas }}
            ) -Kok '{kok}' -Port 8741 -Dinleme '192.0.2.1' -BaslaticiPid 10 -Surum '0.1.100.dev0' -SaglikSurum '0.1.100.dev0' -SaglikDurum 'hazir' -PyvenvHome 'C:\\Program Files\\Python312' -PidDosyaZamani ([datetime]::Parse($Dosya)) -YerelSapmaDakika $Sapma
        }}
        $dogu = Karar -Sapma 180 -Dosya '2026-11-25T05:37:06Z'
        if (-not $dogu.uygun) {{ throw ('+03: ' + ($dogu.neden -join ',')) }}
        $doguErken = Karar -Sapma 180 -Dosya '2026-11-25T05:37:04Z'
        if ($doguErken.uygun) {{ throw '+03 erken gecti' }}
        $bati = Karar -Sapma -480 -Dosya '2026-11-25T16:37:06Z'
        if (-not $bati.uygun) {{ throw ('-08: ' + ($bati.neden -join ',')) }}
        $batiErken = Karar -Sapma -480 -Dosya '2026-11-25T16:37:04Z'
        if ($batiErken.uygun) {{ throw '-08 erken gecti' }}
        Write-Output 'SAPMA'
        """
    )
    sonuc = _pwsh_karar(govde)
    assert sonuc.returncode == 0, (sonuc.stdout + sonuc.stderr)[-1200:]
    assert "SAPMA" in sonuc.stdout


def test_yayinlanmis_goc_bayt():
    import hashlib

    pin = (ROOT / "tests" / "fixtures" / "yayin-goc-0.1.108.sha256").read_text(encoding="ascii")
    for satir in pin.splitlines():
        if not satir.strip():
            continue
        ozet, rel = satir.split("  ", 1)
        govde = (ROOT / rel).read_bytes()
        assert hashlib.sha256(govde).hexdigest() == ozet, rel


def test_grant_dongusu_on_denetim():
    from mdorm.acl import dongu_metni

    dongu = {
        "yetki": [
            {"tur": "tablo", "sema": "public", "ad": "olcu", "args": "", "sutun": "", "rol": "a", "yetki": "SELECT", "devredilebilir": True, "veren": "b"},
            {"tur": "tablo", "sema": "public", "ad": "olcu", "args": "", "sutun": "", "rol": "b", "yetki": "SELECT", "devredilebilir": True, "veren": "a"},
        ]
    }
    metin = dongu_metni(dongu)
    assert "dongusel" in metin and "baslamadi" in metin
    assert dongu_metni({"yetki": []}) == ""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="W-145-2: /proc yalnız Linux'ta vardır. Bu atlama geçti sayılmaz.")
def test_linux_ebeveyn_ve_saglik_surumu(tmp_path: Path):
    kaynak = Path(kanitla_linux.__code__.co_filename).read_text(encoding="utf-8")
    assert "/maps" not in kaynak
    kok = tmp_path / "MDORM-0.1.100"
    onek = tmp_path / "MDORM-0.1.1000"
    for yol, surum in ((kok, "0.0.0-disk"), (onek, "0.0.0-disk")):
        (yol / "mdorm").mkdir(parents=True)
        (yol / "mdorm" / "__init__.py").write_text(f'__version__ = "{surum}"\n', encoding="utf-8")
    ortam = os.environ.copy()
    ortam["PYTHONPATH"] = str(kok)
    kod = "import socket,time; s=socket.socket(); s.bind(('127.0.0.1',0)); s.listen(1); print(s.getsockname()[1], flush=True); time.sleep(30)"
    surec = subprocess.Popen([sys.executable, "-c", kod], env=ortam, stdout=subprocess.PIPE, text=True)
    assert surec.stdout is not None
    port = int(surec.stdout.readline())
    try:
        iyi = kanitla_linux(surec.pid, str(kok), port, "0.1.100.dev0", "0.1.100.dev0", "hazir")
        assert iyi["uygun"], iyi
        kimliksiz = kanitla_linux(surec.pid, str(kok), port, "0.1.100.dev0", "", "hazir")
        assert kimliksiz["uygun"], kimliksiz
        yeni = kanitla_linux(surec.pid, str(kok), port, "0.1.100.dev0", "0.1.112.dev0", "hazir")
        assert "SURUM" in yeni["neden"], yeni
        cakisma = kanitla_linux(surec.pid, str(onek), port, "0.1.100.dev0", "0.1.100.dev0", "hazir")
        assert "YOL" in cakisma["neden"], cakisma
        baska = kanitla_linux(os.getppid(), str(kok), port, "0.1.100.dev0", "0.1.100.dev0", "hazir")
        assert "YOL" in baska["neden"] or "PID" in baska["neden"], baska
        olu = kanitla_linux(2_147_483_646, str(kok), port, "0.1.100.dev0", "0.1.100.dev0", "hazir")
        assert "PID" in olu["neden"], olu
        bos = kanitla_linux(surec.pid, str(kok), port, "0.1.112.dev0", "", "hazir")
        assert "SURUM" in bos["neden"], bos
    finally:
        surec.kill()
        surec.wait(timeout=5)


def test_ps51_sozdizimi_yok():
    import re

    yasak = re.compile(r"\?\.[A-Za-z_]|\?\?|\s-Parallel\b|\s-AsHashtable\b|(?<![\w?])\? [^:\n]+:")
    for yol in sorted(WIN.glob("*.ps1")):
        ham = yol.read_text(encoding="utf-8-sig")
        maskeli = []
        i = 0
        while i < len(ham):
            if ham[i] == "#":
                while i < len(ham) and ham[i] != "\n":
                    maskeli.append(" ")
                    i += 1
                continue
            if ham[i] in {"'", '"'}:
                quote = ham[i]
                maskeli.append(" ")
                i += 1
                while i < len(ham):
                    if ham[i] == quote:
                        maskeli.append(" ")
                        i += 1
                        break
                    maskeli.append("\n" if ham[i] == "\n" else " ")
                    i += 1
                continue
            maskeli.append(ham[i])
            i += 1
        assert not yasak.search("".join(maskeli)), yol.name
