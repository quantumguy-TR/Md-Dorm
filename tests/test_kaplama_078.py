"""Kaplama yedeği kopyadan önce yazılır. Yarım kopya ESIT döner."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mdorm.api import _prova_saglik_hatasi
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def _pwsh() -> str:
    import shutil

    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Kaplama geri alma çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_betik_ozeti_kopyadan_once_dogrular():
    text = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    assert text.index("Assert-MdrmOverlayKaynak") < text.index('backup\\kaplama-kok.txt')
    assert text.index('backup\\kaplama-kok.txt') < text.index("foreach ($item in $plan.ToArray())")
    assert "@($plan)" not in text
    assert "Restore-MdrmKaplamaDosyalari" in text
    prova = (WIN / "Prova-Pytest.ps1").read_text(encoding="utf-8-sig")
    assert "01_extensions.sql" in prova


def test_ozet_uyusmazligi_dosyayi_degistirmez(tmp_path: Path):
    pwsh = _pwsh()
    stage = tmp_path / "stage"
    install = tmp_path / "install"
    (stage / "mdorm").mkdir(parents=True)
    (install / "mdorm").mkdir(parents=True)
    (install / "backup").mkdir()
    good = stage / "mdorm" / "a.txt"
    bad = stage / "mdorm" / "b.txt"
    good.write_text("yeni-a", encoding="utf-8")
    bad.write_text("yeni-b", encoding="utf-8")
    (install / "mdorm" / "a.txt").write_text("eski-a", encoding="utf-8")
    (install / "mdorm" / "b.txt").write_text("eski-b", encoding="utf-8")
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$stage = $env:MDORM_STAGE
$beforeA = Get-FileHash (Join-Path $env:MDORM_INSTALL "mdorm\a.txt")
$beforeB = Get-FileHash (Join-Path $env:MDORM_INSTALL "mdorm\b.txt")
$ok = $false
try {
    Assert-MdrmOverlayKaynak -Source (Join-Path $stage "mdorm\a.txt") -ExpectedHash $env:MDORM_HASH_A -Relative "mdorm/a.txt"
    Assert-MdrmOverlayKaynak -Source (Join-Path $stage "mdorm\b.txt") -ExpectedHash "0000000000000000000000000000000000000000000000000000000000000000" -Relative "mdorm/b.txt"
    $ok = $true
} catch {
    if ([string]$_.Exception.Message -notlike "*Kaynak ozeti uyusmuyor*" -and [string]$_.Exception.Message -notlike "*Kaynak özeti uyuşmuyor*") { throw }
}
if ($ok) { throw "uyusmazlik yutuldu" }
$afterA = Get-FileHash (Join-Path $env:MDORM_INSTALL "mdorm\a.txt")
$afterB = Get-FileHash (Join-Path $env:MDORM_INSTALL "mdorm\b.txt")
if ($afterA.Hash -ne $beforeA.Hash -or $afterB.Hash -ne $beforeB.Hash) { throw "dosya degisti" }
if (Test-Path (Join-Path $env:MDORM_INSTALL "backup\kaplama-kok.txt")) { throw "kok yazildi" }
Write-Output "DOSYA_AYNI"
""",
    )
    env = os.environ.copy()
    env.update({"MDORM_TEST_ROOT": str(ROOT), "MDORM_STAGE": str(stage), "MDORM_INSTALL": str(install), "MDORM_HASH_A": _sha(good)})
    import subprocess

    proc = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "DOSYA_AYNI"
    assert (install / "mdorm" / "a.txt").read_text(encoding="utf-8") == "eski-a"
    assert (install / "mdorm" / "b.txt").read_text(encoding="utf-8") == "eski-b"


def test_yarim_kaplama_otomatik_ve_elle_esit(tmp_path: Path):
    pwsh = _pwsh()
    install = tmp_path / "install"
    backup = install / "backup" / "0.1.78.dev0-20261117000000"
    (install / "mdorm").mkdir(parents=True)
    (backup / "mdorm").mkdir(parents=True)
    (install / "mdorm" / "a.txt").write_text("yeni-a", encoding="utf-8")
    (backup / "mdorm" / "a.txt").write_text("eski-a", encoding="utf-8")
    (install / "mdorm" / "b.txt").write_text("yeni-b", encoding="utf-8")
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$install = $env:MDORM_INSTALL
$backup = Join-Path $install "backup\0.1.78.dev0-20261117000000"
Write-MdrmAtomicText -Path (Join-Path $backup "degisen.txt") -Text "mdorm/a.txt`n"
Write-MdrmAtomicText -Path (Join-Path $backup "eklenen.txt") -Text "mdorm/b.txt`n"
Write-MdrmAtomicText -Path (Join-Path $install "backup\kaplama-kok.txt") -Text ($backup + "`n")
$env:MDORM_ENV = "dev"
Remove-Item Env:MDORM_PORT -ErrorAction SilentlyContinue
$manifest = '{"urun":"mdorm","port":18872}'
Write-MdrmAtomicText -Path (Join-Path $install "install-manifest.json") -Text $manifest
if (-not (Test-MdrmProvaKaplamaKir -Relative "mdorm/b.txt" -InstallRoot $install)) { throw "prova kirilmedi" }
Write-MdrmAtomicText -Path (Join-Path $install "install-manifest.json") -Text '{"urun":"mdorm","port":8741}'
if (Test-MdrmProvaKaplamaKir -Relative "mdorm/b.txt" -InstallRoot $install) { throw "canli port kirildi" }
Remove-Item -LiteralPath (Join-Path $install "install-manifest.json") -Force
if (Test-MdrmProvaKaplamaKir -Relative "mdorm/b.txt" -InstallRoot $install) { throw "port bilinmiyor kirildi" }
$cikti = Restore-MdrmKaplamaDosyalari -InstallRoot $install -BackupRoot $backup
if ($cikti -notmatch "Kaplama dosyalari ESIT") { throw "kaplama esit yok" }
if ($cikti -match "Geri alma ESIT") { throw "dosya adimi geri alma esit dedi" }
$yol = Resolve-MdrmKaplamaKok -RuntimeRoot $install
$ikinci = Restore-MdrmKaplamaDosyalari -InstallRoot $install -BackupRoot $yol
if ($ikinci -notmatch "Kaplama dosyalari ESIT") { throw "elle kaplama esit yok" }
if (Test-Path (Join-Path $install "mdorm\b.txt")) { throw "eklenen duruyor" }
Write-Output "ESIT"
""",
    )
    env = os.environ.copy()
    env["MDORM_TEST_ROOT"] = str(ROOT)
    env["MDORM_INSTALL"] = str(install)
    env["MDORM_PROVA_KAPLAMADA_KIR"] = "mdorm/b.txt"
    import subprocess

    proc = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "ESIT" in proc.stdout
    assert (install / "mdorm" / "a.txt").read_text(encoding="utf-8") == "eski-a"
    assert not (install / "mdorm" / "b.txt").exists()
    assert (install / "backup" / "kaplama-kok.txt").is_file()


def test_prova_saglik_hatasi_yalniz_dev_ve_izole_port(monkeypatch):
    class Ayar:
        def __init__(self, env, port):
            self.env = env
            self.port = port

    monkeypatch.delenv("MDORM_PROVA_SAGLIK_HATASI", raising=False)
    assert _prova_saglik_hatasi(Ayar("DEV", 18872)) is False
    monkeypatch.setenv("MDORM_PROVA_SAGLIK_HATASI", "1")
    assert _prova_saglik_hatasi(Ayar("DEV", 18872)) is True
    assert _prova_saglik_hatasi(Ayar("dev", 18872)) is True
    assert _prova_saglik_hatasi(Ayar("DEV", 8741)) is False
    assert _prova_saglik_hatasi(Ayar("UAT", 18872)) is False
    assert _prova_saglik_hatasi(Ayar("DEV", None)) is False
    assert _prova_saglik_hatasi(Ayar("DEV", 0)) is False


def test_prova_saglik_ucu_izole_devde_duser(app):
    app.state.settings = app.state.settings.model_copy(update={"port": 18872, "env": "DEV"})
    os.environ["MDORM_PROVA_SAGLIK_HATASI"] = "1"
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            broken = client.get("/v1/health")
            app.state.settings = app.state.settings.model_copy(update={"port": 8741})
            live = client.get("/v1/health")
        assert broken.status_code == 500
        assert live.status_code == 200
    finally:
        os.environ.pop("MDORM_PROVA_SAGLIK_HATASI", None)
