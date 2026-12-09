"""Guncelle-Betik kopya döngüsü pwsh altında gerçekten çalışır. PowerShell 5.1 issue 27558.

Windows yol kapısı sürücü harfi ister. Döngünün kendisi betik dosyasından
ayrılıp aynı pwsh sürecinde çalıştırılır; @($plan) hatası burada görülür.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from mdorm.yerinde import karar_yukselt_hata
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def _pwsh() -> str:
    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Kaplama döngüsü çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _loop_text() -> str:
    raw = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    start = raw.index("$added = New-Object System.Collections.Generic.List[string]")
    end = raw.index("$kurulumManifest = Join-Path $installFull")
    loop = raw[start:end]
    assert "foreach ($item in $plan.ToArray())" in loop
    assert "@($plan)" not in loop
    assert "Assert-MdrmOverlayKaynak" in loop
    assert "Restore-MdrmKaplamaDosyalari" in loop
    return loop


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _invoke(pwsh: str, tmp: Path, stage: Path, install: Path, backup: Path, hashes: dict[str, str], extra: dict | None = None) -> subprocess.CompletedProcess:
    driver = tmp / "driver.ps1"
    driver.parent.mkdir(parents=True, exist_ok=True)
    body = r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$stagingFull = $env:MDORM_STAGE
$installFull = $env:MDORM_INSTALL
$backupRoot = $env:MDORM_BACKUP
$expected = @{ "README.md" = $env:MDORM_HASH_README; "mdorm/a.txt" = $env:MDORM_HASH_A }
$files = [pscustomobject]@{ Text = "README.md`nmdorm/a.txt`n" }
""" + _loop_text() + r"""
Write-Output "DONGU_TAMAM"
"""
    write_ps1(driver, body)
    env = os.environ.copy()
    env.update(
        {
            "MDORM_TEST_ROOT": str(ROOT),
            "MDORM_STAGE": str(stage),
            "MDORM_INSTALL": str(install),
            "MDORM_BACKUP": str(backup),
            "MDORM_HASH_README": hashes["README.md"],
            "MDORM_HASH_A": hashes["mdorm/a.txt"],
            "MDORM_ENV": "dev",
        }
    )
    env.pop("MDORM_PORT", None)
    env.pop("MDORM_PROVA_KAPLAMADA_KIR", None)
    if extra:
        env.update(extra)
    return subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)


def test_kopya_dongusu_basari_uyusmazlik_kirik_ve_izin(tmp_path: Path):
    pwsh = _pwsh()
    stage = tmp_path / "paket"
    install = tmp_path / "kurulum"
    (stage / "mdorm").mkdir(parents=True)
    (install / "mdorm").mkdir(parents=True)
    (install / "backup").mkdir()
    (stage / "README.md").write_text("yeni-readme", encoding="utf-8")
    (stage / "mdorm" / "a.txt").write_text("yeni-a", encoding="utf-8")
    (install / "README.md").write_text("eski-readme", encoding="utf-8")
    (install / "install-manifest.json").write_text('{"urun":"mdorm","port":18872,"ortam":"DEV"}\n', encoding="utf-8")
    good = {"README.md": _sha(stage / "README.md"), "mdorm/a.txt": _sha(stage / "mdorm" / "a.txt")}
    bad = dict(good)
    bad["mdorm/a.txt"] = "0" * 64
    mismatch = _invoke(pwsh, tmp_path / "uyusmaz", stage, install, str(install / "backup" / "uyusmaz"), bad)
    assert mismatch.returncode != 0, mismatch.stdout + mismatch.stderr
    assert "Argument types do not match" not in (mismatch.stdout + mismatch.stderr)
    assert "uyuşmuyor" in (mismatch.stdout + mismatch.stderr).lower() or "uyusmuyor" in (mismatch.stdout + mismatch.stderr).lower()
    assert (install / "README.md").read_text(encoding="utf-8") == "eski-readme"
    assert not (install / "backup" / "kaplama-kok.txt").exists()
    assert not (install / "mdorm" / "a.txt").exists()

    broken = _invoke(
        pwsh,
        tmp_path / "kirik",
        stage,
        install,
        str(install / "backup" / "kirik"),
        good,
        {"MDORM_PROVA_KAPLAMADA_KIR": "mdorm/a.txt", "MDORM_ENV": "dev"},
    )
    text = broken.stdout + broken.stderr
    assert broken.returncode != 0, text
    assert "Argument types do not match" not in text
    assert "Prova kaplama kirildi" in text
    assert "Kaplama dosyalari ESIT" in text
    assert "Geri alma ESIT" not in text
    assert (install / "README.md").read_text(encoding="utf-8") == "eski-readme"
    assert not (install / "mdorm" / "a.txt").exists()
    assert (install / "backup" / "kaplama-kok.txt").is_file()

    if os.geteuid() == 0:
        shutil.rmtree(install / "mdorm")
        (install / "mdorm").write_text("dizin degil", encoding="utf-8")
    else:
        (install / "mdorm").chmod(0o555)
    try:
        denied = _invoke(pwsh, tmp_path / "izin", stage, install, str(install / "backup" / "izin"), good)
        denied_text = denied.stdout + denied.stderr
        assert denied.returncode != 0, denied_text
        assert "Argument types do not match" not in denied_text
        assert "Kaplama dosyalari ESIT" in denied_text
        assert (install / "README.md").read_text(encoding="utf-8") == "eski-readme"
    finally:
        target = install / "mdorm"
        if target.is_dir():
            target.chmod(0o755)
        elif target.exists():
            target.unlink()
            target.mkdir()
    ok = _invoke(pwsh, tmp_path / "tamam", stage, install, str(install / "backup" / "tamam"), good)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "DONGU_TAMAM" in ok.stdout
    assert "Argument types do not match" not in (ok.stdout + ok.stderr)
    assert (install / "README.md").read_text(encoding="utf-8") == "yeni-readme"
    assert (install / "mdorm" / "a.txt").read_text(encoding="utf-8") == "yeni-a"


def test_veritabani_kaldi_baslatmaz():
    pwsh = _pwsh()
    script = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "Resolve-MdrmGeriKarar" in script
    assert '-match "Geri alma ESIT"' not in script
    driver = Path("/tmp") 
    # driver is written per call below
    del driver
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as raw:
        path = Path(raw) / "karar.ps1"
        write_ps1(
            path,
            r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
$metin = "Kaplama dosyalari ESIT.`nGeri alma ESIT. Tablo 1, satir 1.`nKALDI. Kaplama geri alindi. Veritabani tamamlanmadi."
$karar = Resolve-MdrmGeriKarar -Metin $metin
if ($karar -ne "KALDI") { throw "kaldi degil: $karar" }
$esit = "Kaplama dosyalari ESIT.`nTablo 1, satir 1.`nGeri alma ESIT"
if ((Resolve-MdrmGeriKarar -Metin $esit) -ne "ESIT") { throw "esit degil" }
if ((Resolve-MdrmGeriKarar -Metin "Kaplama dosyalari ESIT.") -ne "HATA") { throw "dosya satiri esit sayildi" }
Write-Output "KARAR"
""",
        )
        env = os.environ.copy()
        env["MDORM_TEST_ROOT"] = str(ROOT)
        proc = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "KARAR"
    kaldi = karar_yukselt_hata("goc", False, "KALDI")
    assert kaldi["baslat"] is False and kaldi["kod"] == "KALDI"
    esit = karar_yukselt_hata("kaplama", False, "ESIT")
    assert esit["baslat"] is True and esit["surum"] == "0.1.3.dev0"
