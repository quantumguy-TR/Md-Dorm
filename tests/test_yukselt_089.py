"""0.1.89 yerinde yükseltme: sanal ortam, göç sırası, kaplama dizini, çalışan küme."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from mdorm.yerinde import plan_bolunme
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def _pwsh() -> str:
    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Yerinde 0.1.89 çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _run(pwsh: str, script: Path, env: dict) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    merged.update(env)
    return subprocess.run([pwsh, "-NoProfile", "-File", str(script)], text=True, capture_output=True, env=merged, check=False)


def test_betikler_goc_oncesi_ve_kume():
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    onkontrol = (WIN / "Onkontrol-Venv.ps1").read_text(encoding="utf-8-sig")
    baslat = (WIN / "Baslat-MDORM.ps1").read_text(encoding="utf-8-sig")
    kaplama = (WIN / "GeriAl-Kaplama.ps1").read_text(encoding="utf-8-sig")
    kurtar = (WIN / "Kurtar-Bolunme.ps1").read_text(encoding="utf-8-sig")
    assert yukselt.index('$faz = "onkontrol"') < yukselt.index('$faz = "kaplama"')
    assert yukselt.index('$faz = "kaplama"') < yukselt.index("Goc-MDORM.ps1")
    assert "Onkontrol-Venv.ps1" in yukselt
    assert "--no-index" in onkontrol and "--find-links" in onkontrol
    assert "mdorm.runtime_check" in onkontrol
    assert "Göç başlamadı" in onkontrol
    assert "Veritabanı değişmedi" not in kaplama
    assert baslat.index("Test-MdrmInstalledClusterRunning") < baslat.index('"-l",$log,"start"')
    assert 'app-env") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }' in baslat
    assert 'Push-MdrmCallerEnv -Name "PYTHONPATH" -Value ([string]$split.runtime_root)' in baslat
    assert 'ValidateSet("Geri", "Tamamla")' in kurtar and "[string]$Mod" in kurtar
    note = (ROOT / "docs" / "YUKSELTME-0.1.91.md").read_text(encoding="utf-8")
    assert "db-20261117040042.dump.aes" in note
    assert "Kurtar-Bolunme.ps1" in note
    assert "C:\\Operator\\MDORM-DEV" in note


def test_bolunme_plani_geri_veya_tamamla():
    manifest = {
        "urun": "mdorm",
        "surum": "0.1.1.dev0",
        "yerinde_yukseltme": True,
        "yerinde_onay": "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741",
        "kok": r"C:\Operator\MDORM-DEV",
        "port": 8741,
        "veritabani": "mdorm_dev",
    }
    geri = plan_bolunme({"mod": "geri", "manifest": manifest, "paket_surum": "0.1.89.dev0"})
    assert geri["uygun"] is True and geri["baslat"] == "onceki"
    assert geri["manifest"]["surum"] == "0.1.3.dev0"
    assert geri["manifest"]["yerinde_yukseltme"] is False
    tamam = plan_bolunme({"mod": "tamamla", "manifest": manifest, "paket_surum": "0.1.89.dev0"})
    assert tamam["uygun"] is True and tamam["baslat"] == "yeni"
    assert tamam["manifest"]["surum"] == "0.1.89.dev0"
    assert tamam["manifest"]["yerinde_yukseltme"] is True
    assert plan_bolunme({"mod": "geri", "manifest": {"urun": "mdorm"}, "paket_surum": "0.1.89.dev0"})["uygun"] is False


def test_eklenen_dizin_ikinci_geri_alma_tamamlanir(tmp_path: Path):
    pwsh = _pwsh()
    install = tmp_path / "install"
    backup = install / "backup" / "0.1.3.dev0-20261117040052"
    for rel in ("tests/fixtures/eski/a.txt", "tests/fixtures/eski/b.txt", "mdorm/data/c.txt"):
        target = install / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("yeni", encoding="utf-8")
    (backup / "mdorm").mkdir(parents=True)
    (backup / "degisen.txt").write_text("", encoding="utf-8")
    (backup / "eklenen.txt").write_text("tests/fixtures/eski/a.txt\ntests/fixtures/eski/b.txt\nmdorm/data/c.txt\n", encoding="utf-8")
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$install = $env:MDORM_INSTALL
$backup = Join-Path $install "backup\0.1.3.dev0-20261117040052"
$ilk = Restore-MdrmKaplamaDosyalari -InstallRoot $install -BackupRoot $backup
if ($ilk -notmatch "Kaplama dosyalari ESIT") { throw "ilk esit yok" }
if (Test-Path (Join-Path $install "tests\fixtures\eski")) { throw "eski dizin duruyor" }
if (Test-Path (Join-Path $install "mdorm\data")) { throw "data dizin duruyor" }
$ikinci = Restore-MdrmKaplamaDosyalari -InstallRoot $install -BackupRoot $backup
if ($ikinci -notmatch "Kaplama dosyalari ESIT") { throw "ikinci esit yok" }
Write-Output "DEVAM_VERITABANI"
""",
    )
    proc = _run(pwsh, driver, {"MDORM_TEST_ROOT": str(ROOT), "MDORM_INSTALL": str(install)})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "DEVAM_VERITABANI" in proc.stdout


def test_calisan_kume_pg_ctl_start_yok(tmp_path: Path):
    pwsh = _pwsh()
    data = tmp_path / "pgdata"
    data.mkdir()
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$data = $env:MDORM_PGDATA
Set-Content -LiteralPath (Join-Path $data "postmaster.pid") -Value ($PID.ToString() + "`n" + $data + "`n") -Encoding ascii
if (-not (Test-MdrmInstalledClusterRunning -DataDirectory $data)) { throw "kume gorulmedi" }
$pgStatus = 3
$basladi = $false
if ($pgStatus -eq 0 -or (Test-MdrmInstalledClusterRunning -DataDirectory $data)) {
    Write-Output "Proje PostgreSQL bu pgdata üzerinde çalışıyor. Yeniden başlatılmadı."
} elseif ($pgStatus -eq 3) {
    $basladi = $true
}
if ($basladi) { throw "pg_ctl start cagrildi" }
Write-Output "PG_DOKUNULMADI"
""",
    )
    proc = _run(pwsh, driver, {"MDORM_TEST_ROOT": str(ROOT), "MDORM_PGDATA": str(data)})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PG_DOKUNULMADI" in proc.stdout
    assert "pg_ctl start cagrildi" not in (proc.stdout + proc.stderr)


def test_kurtar_yedeksiz_yazmaz(tmp_path: Path):
    pwsh = _pwsh()
    missing = tmp_path / "yok.dump.aes"
    proc = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Kurtar-Bolunme.ps1"),
            "-Mod",
            "Geri",
            "-RuntimeRoot",
            str(tmp_path / "kok"),
            "-PgRoot",
            str(tmp_path / "kok"),
            "-WorkspaceRoot",
            str(tmp_path),
            "-StagingRoot",
            str(ROOT),
            "-AnahtarDosyasi",
            str(tmp_path / "yok.key"),
            "-OnayMetni",
            "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741",
            "-BackupFile",
            str(missing),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "KALDI" in (proc.stdout + proc.stderr)
    assert "Veritabani yazilmadi" in (proc.stdout + proc.stderr)


def _shim(runtime: Path, python: Path) -> None:
    exe = runtime / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text("#!/bin/sh\nexec " + __import__("shlex").quote(str(python)) + ' "$@"\n', encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)


def test_venv_bcrypt_yokken_goc_baslamaz_sonra_kurulur(tmp_path: Path):
    pwsh = _pwsh()
    if not (Path(sys.prefix) / "pyvenv.cfg").is_file():
        pytest.skip("Kaynak sanal ortam yok. Çevrimdışı kurulum çalıştırılmadı. Atlama geçti sayılmaz.")
    if not any((ROOT / "deploy" / "wheelhouse").glob("bcrypt-*.whl")):
        pytest.skip("bcrypt tekerleği yok. Çevrimdışı kurulum çalıştırılmadı. Atlama geçti sayılmaz.")
    kopya = tmp_path / "venv"
    shutil.copytree(sys.prefix, kopya, symlinks=True)
    kaldir = subprocess.run([str(kopya / "bin" / "python"), "-m", "pip", "uninstall", "-y", "bcrypt"], text=True, capture_output=True, check=False)
    assert kaldir.returncode == 0, kaldir.stderr
    eksik = subprocess.run([str(kopya / "bin" / "python"), "-c", "import bcrypt"], text=True, capture_output=True, check=False)
    assert eksik.returncode != 0
    runtime = tmp_path / "kurulum"
    _shim(runtime, kopya / "bin" / "python")
    bos = tmp_path / "bos-paket"
    (bos / "deploy" / "wheelhouse").mkdir(parents=True)
    shutil.copyfile(ROOT / "requirements.lock", bos / "requirements.lock")
    red = subprocess.run(
        [pwsh, "-NoProfile", "-File", str(WIN / "Onkontrol-Venv.ps1"), "-RuntimeRoot", str(runtime), "-StagingRoot", str(bos)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert red.returncode != 0, red.stdout + red.stderr
    assert "Göç başlamadı" in (red.stdout + red.stderr)
    assert "Göç henüz yok" not in (red.stdout + red.stderr)
    tamam = subprocess.run(
        [pwsh, "-NoProfile", "-File", str(WIN / "Onkontrol-Venv.ps1"), "-RuntimeRoot", str(runtime), "-StagingRoot", str(ROOT)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert tamam.returncode == 0, tamam.stdout + tamam.stderr
    assert "Göç henüz yok" in tamam.stdout
    kontrol = subprocess.run([str(kopya / "bin" / "python"), "-c", "import bcrypt; print(bcrypt.__version__)"], text=True, capture_output=True, check=False)
    assert kontrol.returncode == 0 and "5.0.0" in kontrol.stdout
