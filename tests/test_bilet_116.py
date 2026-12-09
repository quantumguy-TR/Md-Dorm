"""Windows dizin kipi bilet okumasını düşürmez. POSIX üst dizin denetimi durur."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from mdorm.grants import bilet_oku


def _eski_ust_dizin(path: Path) -> None:
    """0.1.115 denetimi. Windows attributes_to_mode bunu her dizinde düşürür."""
    ust = path.parent
    while True:
        kip = ust.stat().st_mode
        if (kip & 0o022) and not (kip & stat.S_ISVTX):
            raise ValueError("acl")
        if ust.parent == ust:
            break
        ust = ust.parent


def test_windows_dizin_kipi_bilet_okur(tmp_path: Path, monkeypatch):
    bilet = "ab" * 32
    dosya = tmp_path / "sir" / "karar.bilet"
    dosya.parent.mkdir()
    dosya.write_text(bilet + "\n", encoding="ascii")
    if os.name == "nt":
        from mdorm.dosya_acl import protect_private

        protect_private(dosya)
    else:
        dosya.chmod(0o600)
    orijinal = Path.stat

    def attributes_to_mode(self, *args, **kwargs):
        sonuc = orijinal(self, *args, **kwargs)
        if stat.S_ISDIR(sonuc.st_mode):
            return os.stat_result((0o40777,) + sonuc[1:])
        return sonuc

    monkeypatch.setattr(Path, "stat", attributes_to_mode)
    monkeypatch.setattr("mdorm.grants._windows", lambda: True)
    with pytest.raises(ValueError, match="acl"):
        _eski_ust_dizin(dosya)
    assert bilet_oku(dosya) == bilet


def test_posix_yazilabilir_ust_dizin_red(tmp_path: Path):
    if os.name == "nt":
        pytest.skip("POSIX dizin kipi")
    kok = tmp_path / "acik"
    kok.mkdir()
    kok.chmod(0o777)
    dosya = kok / "karar.bilet"
    dosya.write_text(("cd" * 32) + "\n", encoding="ascii")
    dosya.chmod(0o600)
    with pytest.raises(ValueError, match="acl"):
        bilet_oku(dosya)
    kok.chmod(0o700)
    assert bilet_oku(dosya) == "cd" * 32


def test_bilet_okuma_yalniz_posix_kip_varsayimi():
    kok = Path(__file__).resolve().parents[1] / "mdorm"
    bulunan = []
    for yol in kok.rglob("*.py"):
        metin = yol.read_text(encoding="utf-8")
        if "0o022" in metin or "S_IWOTH" in metin or "S_IWGRP" in metin:
            bulunan.append(yol.name)
    assert bulunan == ["grants.py"]
    govde = (kok / "grants.py").read_text(encoding="utf-8")
    denetim = govde.split("if not _windows():", 1)[1].split("metin = hedef.read_text", 1)[0]
    assert "0o022" in denetim
    for ad in ("dosya_acl.py", "clm_gate.py"):
        govde = (kok / ad).read_text(encoding="utf-8")
        assert "os.name" in govde.split("0o077", 1)[0]
