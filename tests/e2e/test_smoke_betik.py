"""Duman betiği sahip adresini de reddeder ve bu kontrolü çalıştırır."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.e2e.kurulum import kurulum_koku

BETIK = Path(__file__).resolve().parents[2] / "scripts" / "windows" / "e2e-smoke.ps1"
KOK = Path(__file__).resolve().parents[2]


def test_duman_betigi_redleri():
    metin = BETIK.read_text(encoding="utf-8")
    assert "mdorm_dev" in metin
    assert "MDORM_DATABASE_URL_OWNER" in metin
    assert "PROD" in metin
    assert "Duz HTTP reddedildi" in metin
    assert "Invoke-WebRequest" not in metin
    assert "Invoke-RestMethod" not in metin
    assert "StagingRoot" in metin
    assert "Database" in metin


def _yaz(kok: Path, uygulama: str, sahip: str) -> None:
    (kok / "secrets" / "mdorm-dev.env").write_text(
        "\n".join(
            [
                "MDORM_DATABASE_URL=" + uygulama,
                "MDORM_DATABASE_URL_OWNER=" + sahip,
                "MDORM_ENV=DEV",
                "MDORM_PORT=8742",
                "MDORM_HOST=127.0.0.1",
                "MDORM_ALLOW_SYNTHETIC_OIDC=1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _pwsh(*arg: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["pwsh", "-NoProfile", "-File", str(BETIK), *arg],
        cwd=str(KOK),
        env={anahtar: deger for anahtar, deger in os.environ.items() if not anahtar.startswith("MDORM_")}
        | {"PYTHONPATH": str(KOK), "PYTHONNOUSERSITE": "1"},
        capture_output=True,
        text=True,
        check=False,
    )


def test_duman_sahip_adresi_calisir(app, tmp_path):
    if shutil.which("pwsh") is None:
        import pytest

        pytest.skip("pwsh yok")
    kok = kurulum_koku(tmp_path)
    uygulama = os.environ["MDORM_DATABASE_URL"]
    _yaz(kok, uygulama, uygulama.replace("/mdorm_test", "/mdorm_dev"))
    sahip = _pwsh("-StagingRoot", str(kok), "-Database", "mdorm_test")
    assert sahip.returncode != 0
    assert "Sahip veritabani adi parametreyle uyusmuyor" in (sahip.stdout + sahip.stderr)
    _yaz(kok, "http://127.0.0.1/mdorm_test", "http://127.0.0.1/mdorm_test")
    duz = _pwsh("-StagingRoot", str(kok), "-Database", "mdorm_test")
    assert duz.returncode != 0
    assert "Duz HTTP reddedildi" in (duz.stdout + duz.stderr)
    _yaz(kok, uygulama, os.environ["MDORM_DATABASE_URL_OWNER"])
    kuru = _pwsh("-StagingRoot", str(kok), "-Database", "mdorm_test", "-Python", sys.executable, "-Islem", "kuru")
    assert kuru.returncode == 0, (kuru.stdout + kuru.stderr)[-400:]
    assert "tamam" in kuru.stdout
