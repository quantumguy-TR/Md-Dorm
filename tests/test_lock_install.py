"""Kurulum kilidi resmi pip komutuyla kurulabilmeli."""

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_kilit_pip_komutu():
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.lock"), "--dry-run", "--no-index"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, (proc.stdout + proc.stderr)[-800:]
    assert "Hashes are required" not in (proc.stderr or "")


def test_pypdf_ozeti_ayri_dosyada(tmp_path: Path):
    line = (ROOT / "deploy" / "pypdf.sha256").read_text(encoding="utf-8").strip()
    digest, name = line.split()
    assert name == "pypdf-6.1.1-py3-none-any.whl"
    assert digest == "7781f99493208a37a7d4275601d883e19af24e62a525c25844d22157c2e4cde7"
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert "pypdf==6.1.1" in lock
    assert "--hash=" not in lock
    from mdorm.overlay import iter_overlay_files

    overlay = iter_overlay_files(ROOT)
    assert "deploy/pypdf.sha256" in overlay
    assert "deploy/pika.sha256" in overlay
    assert "deploy/rabbitmq.sha256" in overlay
    wheel = ROOT / "deploy" / "wheelhouse" / "pypdf-6.1.1-py3-none-any.whl"
    assert wheel.is_file()
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == digest
