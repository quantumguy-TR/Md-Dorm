"""Kurulum kökü. Ortamda MDORM_ değişkeni bırakmaz. Sır yazdırılmaz."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]


def temiz_ortam() -> dict:
    return {anahtar: deger for anahtar, deger in os.environ.items() if not anahtar.startswith("MDORM_")} | {
        "PYTHONPATH": str(KOK),
        "PYTHONNOUSERSITE": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
    }


def kurulum_koku(tmp_path: Path) -> Path:
    from mdorm.grants import bilet_dosyaya, bilet_oku

    kok = tmp_path / "MDORM-STAGE"
    (kok / "secrets").mkdir(parents=True)
    (kok / "sir").mkdir()
    bilet_dosyaya(kok / "sir" / "karar.bilet", bilet_oku(os.environ["MDORM_KARAR_BILET_DOSYA"]))
    satirlar = [
        "MDORM_DATABASE_URL=" + os.environ["MDORM_DATABASE_URL"],
        "MDORM_DATABASE_URL_OWNER=" + os.environ["MDORM_DATABASE_URL_OWNER"],
        "MDORM_ENV=DEV",
        "MDORM_PORT=" + os.environ.get("MDORM_PORT", "8742"),
        "MDORM_HOST=127.0.0.1",
        "MDORM_ALLOW_SYNTHETIC_OIDC=1",
    ]
    (kok / "secrets" / "mdorm-dev.env").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    (kok / "install-manifest.json").write_text('{"port": ' + os.environ.get("MDORM_PORT", "8742") + '}\n', encoding="utf-8")
    return kok


def komut(kok: Path, *arg: str) -> subprocess.CompletedProcess[str]:
    env = temiz_ortam()
    assert not any(anahtar.startswith("MDORM_") for anahtar in env)
    return subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", *arg, "--kurulum", str(kok)],
        cwd=kok,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
