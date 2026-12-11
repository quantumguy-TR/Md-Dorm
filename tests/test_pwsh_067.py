"""Gerçek pwsh 7 ile bayt dönüşü ve yedek sarmalayıcısı.

PowerShell 5.1 ile 7 aynı boru kuralını kullanır: değeri kullanılan bir .NET
çağrısı, `return` ile birlikte ikinci nesne olarak da çıkar. 5.1'de
`Process.Kill()` alt süreçleri kesmez; 7'de `Kill($true)` ağacı keser.
Windows 5.1 iş nesnesi (Job Object) yalnız bizim PID'i ve onun çocuklarını
kapatır. `Get-Acl` Windows'a özgüdür; bu konakta anahtar dosyası POSIX kipi
ile okunur. Windows ACL sınaması burada yok. Atlama geçti sayılmaz.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from mdorm.backupcrypto import encrypt_file
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
PWSH_PATHS = (
    "/home/ubuntu/.local/pwsh/pwsh",
    "/home/ubuntu/.local/bin/pwsh",
)


def _pwsh() -> str:
    found = shutil.which("pwsh")
    if found:
        return found
    for path in PWSH_PATHS:
        if os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Betik çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _runtime(tmp: Path) -> Path:
    runtime = tmp / "runtime"
    scripts = runtime / ".venv" / "Scripts"
    scripts.mkdir(parents=True)
    shim = scripts / "python.exe"
    shim.write_text("#!/bin/sh\nexec " + sys.executable + ' "$@"\n', encoding="utf-8")
    shim.chmod(0o755)
    return runtime


def _run(pwsh: str, script: str, env: dict, cwd: Path) -> subprocess.CompletedProcess[str]:
    path = cwd / "surucu.ps1"
    path.write_text(script, encoding="utf-8")
    merged = os.environ.copy()
    merged.update(env)
    return subprocess.run(
        [pwsh, "-NoProfile", "-File", str(path)],
        text=True,
        capture_output=True,
        cwd=cwd,
        env=merged,
        check=False,
    )


def test_pwsh_byte_process_tek_bayt_dizisi(tmp_path: Path):
    pwsh = _pwsh()
    runtime = _runtime(tmp_path)
    key = os.urandom(32)
    key_path = tmp_path / "backup.key"
    key_path.write_bytes(key)
    key_path.chmod(0o600)
    done = _run(
        pwsh,
        textwrap.dedent(
            f"""
            $ErrorActionPreference = "Stop"
            . "{WIN / "Mdrm-Ortak.ps1"}"
            Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RT
            $bytes = [IO.File]::ReadAllBytes($env:MDORM_KEY)
            $sonuc = @(Invoke-MdrmByteProcess -Arguments "-m mdorm.backupcrypto coz" -Stdin $bytes -TimeoutSec 20)
            if ($sonuc.Count -ne 1) {{ throw "nesne $($sonuc.Count)" }}
            if ($sonuc[0] -isnot [byte[]]) {{ throw $sonuc[0].GetType().FullName }}
            if ($sonuc[0].Length -ne 32) {{ throw "uzunluk $($sonuc[0].Length)" }}
            Write-Output "BAYT32"
            """
        ),
        {"MDORM_RT": str(runtime), "MDORM_KEY": str(key_path)},
        tmp_path,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "BAYT32"


def test_pwsh_dogrula_ve_anahtar_okuma(tmp_path: Path):
    pwsh = _pwsh()
    runtime = _runtime(tmp_path)
    key = os.urandom(32)
    key_path = tmp_path / "backup.key"
    key_path.write_bytes(key)
    key_path.chmod(0o600)
    source = tmp_path / "a.dump"
    secret = tmp_path / "a.dump.aes"
    source.write_bytes(b"sarmalayici")
    encrypt_file(source, secret, key)
    oku = _run(
        pwsh,
        textwrap.dedent(
            f"""
            $ErrorActionPreference = "Stop"
            . "{WIN / "Mdrm-Ortak.ps1"}"
            Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RT
            $ham = @(Read-MdrmKeyBytes -Path $env:MDORM_KEY -Ham)
            if ($ham.Count -ne 1 -or $ham[0].Length -ne 32) {{ throw "ham $($ham.Count)" }}
            $coz = @(Read-MdrmKeyBytes -Path $env:MDORM_KEY)
            if ($coz.Count -ne 1 -or $coz[0].Length -ne 32) {{ throw "coz $($coz.Count) $($coz[0].Length)" }}
            Write-Output "ANAHTAR32"
            """
        ),
        {"MDORM_RT": str(runtime), "MDORM_KEY": str(key_path)},
        tmp_path,
    )
    assert oku.returncode == 0, oku.stdout + oku.stderr
    assert oku.stdout.strip() == "ANAHTAR32"
    dogrula = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Yedek-Veritabani.ps1"),
            "-Dogrula",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(runtime),
            "-Database",
            "mdorm_dev",
            "-YedekDosyasi",
            str(secret),
            "-AnahtarDosyasi",
            str(key_path),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert dogrula.returncode == 0, dogrula.stdout + dogrula.stderr
    assert dogrula.stdout.strip() == "ACILDI"
    bos = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Yedek-Veritabani.ps1"),
            "-Dogrula",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(runtime),
            "-Database",
            "mdorm_dev",
            "-YedekDosyasi",
            str(secret),
            "-AnahtarDosyasi",
            " ",
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert bos.returncode != 0
    assert "Örtük yol seçilmedi" in (bos.stderr + bos.stdout)


def test_pwsh_pg_sarmalayici_sifreler_ve_acar(tmp_path: Path):
    pwsh = _pwsh()
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    runtime = _runtime(tmp_path)
    port_sock = __import__("socket").socket()
    port_sock.bind(("127.0.0.1", 0))
    port = port_sock.getsockname()[1]
    port_sock.close()
    data = tmp_path / "pgdata"
    dump = tmp_path / "db.dump"
    secret = tmp_path / "db.dump.aes"
    plain = tmp_path / "geri.dump"
    key_path = tmp_path / "backup.key"
    key = os.urandom(32)
    key_path.write_bytes(key)
    key_path.chmod(0o600)
    pw = tmp_path / "pw"
    pw.write_text("lab-not-a-production-secret", encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=trust", "--encoding=UTF8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, init.stderr[-300:]
    sock_clause, sock_dir = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 trust\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    pg_dump = str(lab_tool(initdb, "pg_dump"))
    log = tmp_path / "pg.log"
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-300:]
        made = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", "CREATE TABLE public.ornek (id int); INSERT INTO public.ornek VALUES (7);"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert made.returncode == 0, made.stderr[-240:]
        dumped = subprocess.run(
            [pg_dump, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "postgres", "-Fc", "-f", str(dump)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert dumped.returncode == 0, dumped.stderr[-240:]
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
    done = _run(
        pwsh,
        textwrap.dedent(
            f"""
            $ErrorActionPreference = "Stop"
            . "{WIN / "Mdrm-Ortak.ps1"}"
            Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RT
            $key = Read-MdrmKeyBytes -Path $env:MDORM_KEY
            if ($key.Length -ne 32) {{ throw "anahtar $($key.Length)" }}
            $env:MDORM_BACKUP_IN = $env:MDORM_DUMP
            $env:MDORM_BACKUP_OUT = $env:MDORM_AES
            $sifre = Invoke-MdrmKeyProcess -Executable (Get-MdrmChosenPython) -Arguments "-m mdorm.backupcrypto encrypt" -Key $key -TimeoutSec 60
            if ($sifre.ExitCode -ne 0) {{ throw "sifre $($sifre.ExitCode)" }}
            Remove-Item Env:MDORM_BACKUP_IN
            Remove-Item Env:MDORM_BACKUP_OUT
            $env:MDORM_BACKUP_IN = $env:MDORM_AES
            $env:MDORM_BACKUP_OUT = $env:MDORM_PLAIN
            $coz = Invoke-MdrmKeyProcess -Executable (Get-MdrmChosenPython) -Arguments "-m mdorm.backupcrypto decrypt" -Key $key -TimeoutSec 60
            if ($coz.ExitCode -ne 0) {{ throw "coz $($coz.ExitCode)" }}
            Write-Output "SARMA"
            """
        ),
        {
            "MDORM_RT": str(runtime),
            "MDORM_KEY": str(key_path),
            "MDORM_DUMP": str(dump),
            "MDORM_AES": str(secret),
            "MDORM_PLAIN": str(plain),
        },
        tmp_path,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "SARMA"
    assert plain.read_bytes() == dump.read_bytes()
    assert key.hex().encode() not in (done.stdout + done.stderr).encode()


def test_pwsh_zaman_asimi_alt_sureci_keser(tmp_path: Path):
    pwsh = _pwsh()
    runtime = _runtime(tmp_path)
    sleeper = tmp_path / "uyu.py"
    marker = tmp_path / "started"
    # Koşuya özgü uyku süresi: paralel koşan başka bir tur aynı süreci aramaz, yanlış kırmızı vermez.
    uyku = f"47.{os.getpid()}"
    sleeper.write_text(
        "import subprocess, time, pathlib\n"
        f"pathlib.Path({str(marker)!r}).write_text('1')\n"
        f"subprocess.Popen(['sleep', '{uyku}'])\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            "Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RT",
            "$bos = [byte[]]::new(1)",
            "$arg = \"-c \"\"import runpy; runpy.run_path('\" + $env:MDORM_SLEEP + \"')\"\"\"",
            "try {",
            "    Invoke-MdrmByteProcess -Arguments $arg -Stdin $bos -TimeoutSec 5 | Out-Null",
            '    throw "beklemedi"',
            "} catch {",
            '    if ($_.Exception.Message -notlike "KALDI*") { throw }',
            "}",
            'Write-Output "ZAMAN"',
            "",
        ]
    )
    done = _run(
        pwsh,
        script,
        {"MDORM_RT": str(runtime), "MDORM_SLEEP": str(sleeper)},
        tmp_path,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "ZAMAN"
    assert marker.is_file()
    left = subprocess.run(["pgrep", "-f", f"sleep {uyku}"], capture_output=True, text=True, check=False)
    assert left.returncode != 0


def test_pwsh_atomik_yazi_kilit_ve_eksik(tmp_path: Path):
    pwsh = _pwsh()
    hedef = tmp_path / "hedef"
    hedef.mkdir()
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            '$kok = $env:MDORM_HEDEF',
            '$yok = Join-Path $kok "yok.json"',
            'Write-MdrmAtomicText -Path $yok -Text "bir`n" -TimeoutSec 4',
            'if ([IO.File]::ReadAllText($yok) -ne "bir`n") { throw "eksik icerik" }',
            'Write-MdrmAtomicText -Path $yok -Text "iki`n" -TimeoutSec 4',
            'if ([IO.File]::ReadAllText($yok) -ne "iki`n") { throw "var olan icerik" }',
            '$ro = Join-Path $kok "ro.json"',
            '[void][IO.File]::WriteAllText($ro, "eski")',
            '(Get-Item -LiteralPath $ro).IsReadOnly = $true',
            'Write-MdrmAtomicText -Path $ro -Text "yeni`n" -TimeoutSec 4',
            'if (-not ([IO.File]::ReadAllText($ro).StartsWith("yeni"))) { throw "salt okunur" }',
            '$kilit = Join-Path $kok "kilit.json"',
            '[void][IO.File]::WriteAllText($kilit, "eski")',
            '$fs = [IO.File]::Open($kilit, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)',
            '$sw = [Diagnostics.Stopwatch]::StartNew()',
            '$hata = ""',
            "try { Write-MdrmAtomicText -Path $kilit -Text \"kilit`n\" -TimeoutSec 2 } catch { $hata = [string]$_.Exception.Message }",
            "$sw.Stop()",
            "$fs.Dispose()",
            'if ($sw.Elapsed.TotalSeconds -gt 20) { throw "kilit asildi" }',
            'if ($hata -and $hata -notmatch "YAZMA_") { throw "kod yok $hata" }',
            'if (-not $hata -and -not ([IO.File]::ReadAllText($kilit).StartsWith("kilit"))) { throw "kilit sessiz" }',
            'Write-Output "ATOMIK"',
        ]
    )
    done = _run(pwsh, script, {"MDORM_HEDEF": str(hedef)}, tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "ATOMIK"
    joined = "\n".join(path.read_text(encoding="utf-8-sig") for path in WIN.glob("*.ps1"))
    assert "Replace($tmp, $full, $null)" not in joined
    assert "File.Replace" not in joined or "$null" not in (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig").split("function Write-MdrmAtomicText", 1)[1].split("function ", 1)[0]


def test_kurulu_kokte_arac_ozeti_kopyalanir(tmp_path: Path):
    from mdorm.overlay import kopyala_arac_ozeti
    from mdorm.tool_pin import REQUIRED, verify_tool_package
    from tests.env_gate import require_tool_pin

    require_tool_pin()

    install = tmp_path / "kur"
    for rel in REQUIRED:
        dst = install / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((ROOT / rel).read_bytes())
    assert verify_tool_package(install).startswith("Araç özeti yok")
    assert kopyala_arac_ozeti(ROOT, install).endswith(".sha256")
    assert verify_tool_package(install) == ""
    script = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    assert 'overlay-" + $stagingVersion + ".sha256"' in script
    assert "Write-MdrmAtomicText -Path $overlayDst" in script
