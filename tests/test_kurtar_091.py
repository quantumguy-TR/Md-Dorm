"""0.1.91 Geri: manifesto kendine yazılmaz, eski yetki dosyası ve sağlık."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from mdorm.grants import expected_privileges
from mdorm.yerinde import plan_onceki_canli
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
RUNTIME = r"C:\Operator\MDORM-DEV"
LEGACY_GRANT = """
GRANT USAGE ON SCHEMA public TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON
  party,
  party_identifier
TO mdorm_app;
GRANT SELECT, INSERT ON
  audit_log,
  decision_trace,
  idempotency_record
TO mdorm_app;
"""


def _pwsh() -> str:
    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Kurtarma 0.1.91 çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def test_eski_grant_isaretsiz_okunur():
    assert "MDORM_GRANT_BODY_BEGIN" not in LEGACY_GRANT
    tables = {item[1] for item in expected_privileges(LEGACY_GRANT) if item[0] == "table"}
    assert "party" in tables and "idempotency_record" in tables and "decision_trace" in tables


def test_onceki_canli_0_1_1_kabul_eder():
    manifest = {"urun": "mdorm", "surum": "0.1.1.dev0", "kok": RUNTIME, "port": 8741, "veritabani": "mdorm_dev"}
    assert plan_onceki_canli({"manifest": manifest, "runtime_root": RUNTIME})["uygun"] is True
    bayrak = dict(manifest)
    bayrak["yerinde_yukseltme"] = True
    assert plan_onceki_canli({"manifest": bayrak, "runtime_root": RUNTIME})["uygun"] is False
    yeni = dict(manifest)
    yeni["surum"] = "0.1.90.dev0"
    yeni["yerinde_yukseltme"] = True
    kabul = plan_onceki_canli({"manifest": yeni, "runtime_root": RUNTIME})
    assert kabul["uygun"] is True and kabul["surum"] == "0.1.90.dev0"
    eski = dict(manifest)
    eski["surum"] = "0.1.2.dev0"
    assert plan_onceki_canli({"manifest": eski, "runtime_root": RUNTIME})["uygun"] is False


def test_kurtar_betigi_dogrulamadan_sonra_yazar():
    kurtar = (WIN / "Kurtar-Bolunme.ps1").read_text(encoding="utf-8-sig")
    geri = (WIN / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8-sig")
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "$onceki = $manifestPath" not in kurtar
    assert "Copy-MdrmManifestAyrica" in geri
    assert geri.index('$sonuc.sonuc -ne "ESIT"') < geri.index("Copy-MdrmManifestAyrica")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "yerinde-onceki-yedek.json" in yukselt
    assert "yerinde-onceki-yedek.json" in ortak
    assert "Resolve-MdrmYerindeYedek" in kurtar
    assert kurtar.index("Onkontrol-Venv.ps1") < kurtar.index("Write-MdrmAtomicText -Path $manifestPath")
    assert "Wait-MdrmKurtarSaglik" in kurtar
    assert "KALDI. Geri alinan surum ayaga kalkmadi" in kurtar
    assert "exit 1" in kurtar
    assert kurtar.index("Wait-MdrmKurtarSaglik -BeklenenSurum $paketSurum") < kurtar.index("kaplama-kok.txt silindi.")
    note = (ROOT / "docs" / "YUKSELTME-0.1.91.md").read_text(encoding="utf-8")
    assert "db-20261117040042.dump.aes" in note
    assert "d5b5ffc9f4df465f7d5e24feaf71fe940398b749de961f5bee1b4cec37f81f99" in note


def test_manifesto_kendine_kopyalanmaz_ve_kayitli_yedek_okunur(tmp_path: Path):
    pwsh = _pwsh()
    kok = tmp_path / "kurulum"
    yedek = kok / "backup"
    yedek.mkdir(parents=True)
    manifest = kok / "install-manifest.json"
    manifest.write_text('{"urun":"mdorm","surum":"0.1.1.dev0","yerinde_yukseltme":true}\n', encoding="utf-8")
    dump = yedek / "db-20261117040042.dump.aes"
    dump.write_bytes(b"sentetik-yedek")
    (yedek / "yerinde-onceki-yedek.json").write_text(
        '{"yol":"' + str(dump).replace("\\", "\\\\") + '","sha256":"abc"}\n',
        encoding="utf-8",
    )
    driver = tmp_path / "driver.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$kok = $env:MDORM_KOK
$manifest = Join-Path $kok "install-manifest.json"
$once = Get-Content -LiteralPath $manifest -Raw
$kopya = Copy-MdrmManifestAyrica -Source $manifest -Destination $manifest
if ($kopya) { throw "kendine kopya" }
if ((Get-Content -LiteralPath $manifest -Raw) -ne $once) { throw "manifesto degisti" }
$ayri = Join-Path $kok "backup\yerinde-onceki-manifest.json"
Set-Content -LiteralPath $ayri -Value '{"surum":"0.1.1.dev0"}' -Encoding utf8
if (-not (Copy-MdrmManifestAyrica -Source $ayri -Destination $manifest)) { throw "ayri kopya yok" }
if ((Get-Content -LiteralPath $manifest -Raw) -notmatch "0.1.1.dev0") { throw "ayri manifesto gelmedi" }
$kayit = Resolve-MdrmYerindeYedek -BackupDir (Join-Path $kok "backup")
if ($kayit.yol -notmatch "db-20261117040042.dump.aes") { throw "kayitli yedek secilmedi" }
if ($kayit.sha256 -ne "abc") { throw "ozet yok" }
Write-Output "GERI_GUVENLI"
""",
    )
    env = os.environ.copy()
    env["MDORM_TEST_ROOT"] = str(ROOT)
    env["MDORM_KOK"] = str(kok)
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "GERI_GUVENLI" in done.stdout
