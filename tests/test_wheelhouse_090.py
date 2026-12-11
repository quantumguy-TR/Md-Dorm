"""Windows tekerlek deposu requirements.lock ile çözülür. Eksik tekerlek kurmaz."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mdorm.wheelhouse import missing_wheels

ROOT = Path(__file__).resolve().parents[1]
HOUSE = ROOT / "deploy" / "wheelhouse"
LOCK = ROOT / "requirements.lock"


def _pip(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pip", *args],
        text=True,
        capture_output=True,
        check=False,
    )


def test_win_amd64_cp312_kilit_kuru_cozulur(tmp_path: Path):
    manifest = (HOUSE / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    wheels = sorted(p for p in HOUSE.glob("*.whl"))
    assert manifest and len(manifest) == len(wheels)
    seen = {}
    for line in manifest:
        digest, name = line.split("  ", 1)
        seen[name] = digest
        assert (HOUSE / name).is_file()
        assert hashlib.sha256((HOUSE / name).read_bytes()).hexdigest() == digest
    target = tmp_path / "hedef"
    target.mkdir()
    done = _pip(
        "install",
        "--dry-run",
        "--target",
        str(target),
        "--no-index",
        "--find-links",
        str(HOUSE),
        "--only-binary=:all:",
        "--platform",
        "win_amd64",
        "--python-version",
        "3.12",
        "--implementation",
        "cp",
        "--abi",
        "cp312",
        "-r",
        str(LOCK),
    )
    assert done.returncode == 0, done.stderr
    assert "Would install" in (done.stdout + done.stderr)
    assert not any(target.iterdir())
    eksik = tmp_path / "eksik"
    eksik.mkdir()
    for path in wheels:
        if path.name.startswith("bcrypt-"):
            continue
        try:
            os.symlink(path, eksik / path.name)
        except OSError as exc:
            # W-145-3: yükseltilmemiş Windows oturumunda sembolik bağ ayrıcalığı yoktur (WinError 1314); kopya aynı işi görür.
            if getattr(exc, "winerror", None) != 1314:
                raise
            shutil.copyfile(path, eksik / path.name)
    bozuk = _pip(
        "install",
        "--dry-run",
        "--target",
        str(target),
        "--no-index",
        "--find-links",
        str(eksik),
        "--only-binary=:all:",
        "--platform",
        "win_amd64",
        "--python-version",
        "3.12",
        "--implementation",
        "cp",
        "--abi",
        "cp312",
        "-r",
        str(LOCK),
    )
    assert bozuk.returncode != 0
    assert "bcrypt" in (bozuk.stdout + bozuk.stderr).lower()
    _win32_belirtec_eksiksiz()
    ek = tmp_path / "ek.lock"
    ek.write_text(LOCK.read_text(encoding="utf-8") + "tzdata\ncolorama\n", encoding="utf-8")
    genis = _pip(
        "install",
        "--dry-run",
        "--target",
        str(target),
        "--no-index",
        "--find-links",
        str(HOUSE),
        "--only-binary=:all:",
        "--platform",
        "win_amd64",
        "--python-version",
        "3.12",
        "--implementation",
        "cp",
        "--abi",
        "cp312",
        "-r",
        str(ek),
    )
    assert genis.returncode == 0, genis.stderr
    assert "tzdata" in (genis.stdout + genis.stderr).lower()
    assert "colorama" in (genis.stdout + genis.stderr).lower()


def _win32_belirtec_eksiksiz() -> None:
    import zipfile

    from packaging.requirements import Requirement

    env = {
        "sys_platform": "win32",
        "platform_system": "Windows",
        "platform_machine": "AMD64",
        "os_name": "nt",
        "python_version": "3.12",
        "python_full_version": "3.12.3",
        "implementation_name": "cpython",
        "implementation_version": "3.12.3",
        "platform_python_implementation": "CPython",
        "platform_release": "11",
        "platform_version": "10.0.0",
        "extra": "",
    }
    wanted: set[str] = set()
    have = {path.name.split("-", 1)[0].replace("_", "-").lower() for path in HOUSE.glob("*.whl")}
    for whl in HOUSE.glob("*.whl"):
        with zipfile.ZipFile(whl) as archive:
            meta = next(name for name in archive.namelist() if name.endswith(".dist-info/METADATA"))
            text = archive.read(meta).decode("utf-8", "replace")
        for line in text.splitlines():
            if not line.startswith("Requires-Dist: "):
                continue
            req = Requirement(line.split(": ", 1)[1])
            if req.marker is None or req.marker.evaluate(env):
                wanted.add(req.name.lower().replace("_", "-"))
    assert "tzdata" in wanted and "colorama" in wanted
    assert wanted <= have


def test_eksik_tekerlek_adi_yazilir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    lock = tmp_path / "requirements.lock"
    lock.write_text("bcrypt==5.0.0\n", encoding="utf-8")
    house = tmp_path / "deploy" / "wheelhouse"
    house.mkdir(parents=True)
    monkeypatch.setattr("mdorm.wheelhouse._installed", lambda name: None)
    monkeypatch.setattr("mdorm.wheelhouse.sys.platform", "win32")
    missing = missing_wheels(lock, [house])
    assert any(line.startswith("Tekerlek yok: bcrypt==5.0.0") for line in missing)
