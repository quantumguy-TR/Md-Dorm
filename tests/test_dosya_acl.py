"""Sır dosyası izni. POSIX kip, Windows ACL. Atlama yok."""

import os
import subprocess
from pathlib import Path

import pytest

from mdorm.dosya_acl import access_is_private, protect_private, reddet_reparse_zinciri, replace_private


def test_windows_var_olan_dosya_acl_ile_yazilir(tmp_path: Path, monkeypatch):
    import mdorm.dosya_acl as acl

    monkeypatch.setattr(acl, "_nt", lambda: True)
    calls: list[tuple] = []

    def icacls(_path, *args, required):
        calls.append(args)
        if required is False:
            return

    monkeypatch.setattr(acl, "_icacls", icacls)
    monkeypatch.setattr(acl, "_sahip_ata", lambda _path: None)
    monkeypatch.setattr(acl, "_current_user_sid", lambda: "S-1-5-21-100-200-300-1001")
    monkeypatch.setattr(acl, "_windows_user", lambda: "OP")
    monkeypatch.setattr(acl, "_readonly_kaldir", lambda _path: calls.append(("readonly",)))
    monkeypatch.setattr(acl, "access_is_private", lambda _path: True)
    monkeypatch.setattr(acl, "owned_by_account", lambda _path: True)
    chmod_cagrilari: list[tuple] = []

    def chmod_yasak(*args, **_kwargs):
        chmod_cagrilari.append(args)

    monkeypatch.setattr(acl.Path, "chmod", chmod_yasak)
    hedef = tmp_path / "sir" / "karar.bilet"
    hedef.parent.mkdir()
    eski = b"a" * 64 + b"\r\n"
    hedef.write_bytes(eski)
    replace_private(hedef, b"b" * 64 + b"\n")
    assert chmod_cagrilari == []
    assert hedef.read_bytes() == b"b" * 64 + b"\n"
    assert ("readonly",) in calls
    assert ("/inheritance:r",) in calls
    assert any(arg[:1] == ("/grant:r",) and any("S-1-5-18" in parca for parca in arg) and any("S-1-5-32-544" in parca for parca in arg) for arg in calls)
    yabanci = tmp_path / "sir" / "sistem.bilet"
    yabanci.write_bytes(eski)
    monkeypatch.setattr(acl, "owned_by_account", lambda _path: False)
    with pytest.raises(OSError, match="WinError 5"):
        replace_private(yabanci, b"yeni\n")
    assert yabanci.read_bytes() == eski
    kilit = tmp_path / "sir" / "kilit.bilet"
    kilit.write_bytes(eski)
    monkeypatch.setattr(acl, "owned_by_account", lambda _path: True)
    gercek = os.replace

    def tasinamaz(kaynak, hedef, *args, **kwargs):
        if Path(hedef) == kilit:
            raise PermissionError(13, "Access is denied")
        return gercek(kaynak, hedef, *args, **kwargs)

    monkeypatch.setattr(acl.os, "replace", tasinamaz)
    with pytest.raises(OSError, match="errno 13"):
        replace_private(kilit, b"yeni\n")
    assert kilit.read_bytes() == eski


def test_yonetici_sahip_erisim_ozel_kalir(tmp_path: Path, monkeypatch):
    import mdorm.dosya_acl as acl
    from mdorm.clm_acl import SID_ADMINISTRATORS, SID_SYSTEM

    user = "S-1-5-21-100-200-300-1001"
    aces = [
        {"sid": user, "read": True, "allow": True, "inherited": False},
        {"sid": SID_SYSTEM, "read": True, "allow": True, "inherited": False},
        {"sid": SID_ADMINISTRATORS, "read": True, "allow": True, "inherited": False},
    ]
    monkeypatch.setattr(acl.os, "name", "nt")
    monkeypatch.setattr(acl, "path_is_reparse", lambda _path: False)
    monkeypatch.setattr(acl, "_current_user_sid", lambda: user)
    monkeypatch.setattr(acl, "read_windows_acl", lambda _path: (SID_ADMINISTRATORS, aces))
    hedef = tmp_path / "saglik.bilet"
    hedef.write_bytes(b"bilet\n")
    assert acl.access_is_private(hedef) is True
    assert acl.owned_by_account(hedef) is True
    monkeypatch.setattr(acl, "read_windows_acl", lambda _path: ("S-1-5-21-8-8-8-8", aces))
    assert acl.access_is_private(hedef) is False
    assert acl.owned_by_account(hedef) is False


def test_replace_satir_sonu_bayt_aynen(tmp_path: Path):
    """Windows metin kipi \\n yazısını \\r\\n yapar. Denetim aynen bayt ister."""
    hedef = tmp_path / "sir" / "karar.bilet"
    hedef.parent.mkdir()
    govde = b"sentetik-2\n"
    replace_private(hedef, govde)
    assert hedef.read_bytes() == govde


def test_replace_eski_icerik_basari_sayilmaz(tmp_path: Path, monkeypatch):
    import mdorm.dosya_acl as acl

    hedef = tmp_path / "bilet"
    hedef.write_bytes(b"eski\n")
    monkeypatch.setattr(acl.os, "replace", lambda *_args, **_kwargs: None)
    with pytest.raises(OSError, match="guncellenmedi"):
        replace_private(hedef, b"yeni\n")
    assert hedef.read_bytes() == b"eski\n"


def test_yukseltilmis_oturum_bilet_yazar(tmp_path: Path):
    if os.name != "nt":
        pytest.skip("Windows değil. Yükseltilmiş ACL bu konakta çalışmaz. Bu atlama geçti sayılmaz.")
    from mdorm.dosya_acl import oturum_yukseltilmis

    durum = oturum_yukseltilmis()
    if durum is None:
        pytest.skip("Oturum belirteci okunamadı. Bu atlama geçti sayılmaz.")
    if not durum:
        pytest.skip("Oturum yükseltilmemiş. Bu atlama geçti sayılmaz.")
    hedef = tmp_path / "sir" / "saglik.bilet"
    hedef.parent.mkdir()
    replace_private(hedef, b"sentetik-bilet\n")
    assert access_is_private(hedef) is True
    assert hedef.read_bytes() == b"sentetik-bilet\n"


def test_acik_dosya_red_kapali_dosya_kabul(tmp_path: Path):
    loose = tmp_path / "acik.txt"
    loose.write_text("acik", encoding="ascii")
    loose.chmod(0o644)
    if os.name != "nt":
        assert access_is_private(loose) is False
    secret = tmp_path / "siki.txt"
    secret.write_text("sır", encoding="utf-8")
    protect_private(secret)
    assert access_is_private(secret) is True
    if os.name != "nt":
        assert secret.stat().st_mode & 0o077 == 0


def test_sembolik_bag_ve_baska_hesap_yazilmaz(tmp_path: Path, monkeypatch):
    hedef = tmp_path / "gercek.txt"
    hedef.write_text("eski", encoding="utf-8")
    bag = tmp_path / "bag.txt"
    try:
        bag.symlink_to(hedef)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip(f"Sembolik bağ ayrıcalığı yok: WinError 1314. Bu atlama geçti sayılmaz.")
        raise
    with pytest.raises(OSError):
        replace_private(bag, b"yeni\n")
    assert hedef.read_text(encoding="utf-8") == "eski"
    dis = tmp_path / "dis"
    dis.mkdir()
    ic = tmp_path / "ic"
    try:
        ic.symlink_to(dis, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip(f"Sembolik bağ ayrıcalığı yok: WinError 1314. Bu atlama geçti sayılmaz.")
        raise
    with pytest.raises(OSError):
        replace_private(ic / "dosya.txt", b"kacis\n")
    assert not (dis / "dosya.txt").exists()
    kendi = tmp_path / "kendi.txt"
    kendi.write_text("eski", encoding="utf-8")
    monkeypatch.setattr("mdorm.dosya_acl.owned_by_account", lambda _path: False)
    with pytest.raises(OSError):
        replace_private(kendi, b"yeni\n")
    assert kendi.read_text(encoding="utf-8") == "eski"


def _symlink_or_skip(link: Path, target: Path, *, directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError as exc:
        pytest.skip(f"Sembolik bağ ayrıcalığı yok: {exc}. Bu atlama geçti sayılmaz.")


def test_ebeveyn_junction_ve_dosya_symlink_reddedilir(tmp_path: Path):
    hedef = tmp_path / "gercek.txt"
    hedef.write_text("eski", encoding="utf-8")
    bag = tmp_path / "bag.txt"
    _symlink_or_skip(bag, hedef)
    with pytest.raises(OSError):
        reddet_reparse_zinciri(bag)
    with pytest.raises(OSError):
        replace_private(bag, b"yeni\n")
    assert hedef.read_text(encoding="utf-8") == "eski"
    kok = tmp_path / "kok"
    kok.mkdir()
    (kok / "secrets").mkdir()
    ic = kok / "secrets" / "backup.key"
    ic.write_bytes(b"x" * 32)
    junction = tmp_path / "junction"
    if os.name == "nt":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(kok)], capture_output=True, text=True)
        if done.returncode != 0:
            pytest.fail(f"Junction ayrıcalıksız kurulamadı: {done.stderr.strip()}")
    else:
        _symlink_or_skip(junction, kok, directory=True)
    with pytest.raises(OSError):
        replace_private(junction / "secrets" / "backup.key", b"y" * 32)
    assert ic.read_bytes() == b"x" * 32


def test_w1_dacl_sacl_tasimaz(tmp_path: Path):
    """Erişim listesi SACL ile geri yazılmaz. SeSecurityPrivilege gerekmez."""
    betik = Path(__file__).resolve().parents[1] / "deploy" / "windows" / "Mdrm-Ortak.ps1"
    govde = betik.read_text(encoding="utf-8-sig").split("function Protect-MdrmPrivateFile", 1)[1].split("\nfunction ", 1)[0]
    assert "GetAccessControl($Path, 'Access')" in govde
    assert "SetAccessControl($Path, $liste)" in govde
    assert "GetAccessControl($Path, 'Owner')" in govde
    assert "Get-Acl" not in govde and "Set-Acl" not in govde
    if os.name != "nt":
        pytest.skip("Protect-MdrmPrivateFile iki kez: Windows oturumu yok. Bu atlama geçti sayılmaz.")
    import shutil
    import sys

    pwsh = shutil.which("powershell") or shutil.which("pwsh")
    if not pwsh:
        pytest.skip("powershell yok. Bu atlama geçti sayılmaz.")
    runtime = tmp_path / "kurulum"
    python = runtime / ".venv" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    shutil.copy2(sys.executable, python)
    cfg = Path(sys.prefix) / "pyvenv.cfg"
    if cfg.is_file():
        shutil.copy2(cfg, runtime / ".venv" / "pyvenv.cfg")
    else:
        taban = getattr(sys, "_base_executable", "") or ""
        if taban and Path(taban).is_file():
            shutil.copy2(taban, python)
    dosya = tmp_path / "sir" / "karar.bilet"
    dosya.parent.mkdir()
    dosya.write_text("bilet\n", encoding="ascii")
    kok = betik.resolve().parents[2]
    cagri = (
        "$ErrorActionPreference='Stop'; "
        f". '{betik}'; "
        f"Set-MdrmInstallPython -RuntimeRoot '{runtime}'; "
        f"$env:PYTHONPATH = '{kok}'; "
        f"Protect-MdrmPrivateFile -Path '{dosya}'; "
        f"Protect-MdrmPrivateFile -Path '{dosya}'; "
        "Write-Output 'IKI'"
    )
    done = subprocess.run(
        [pwsh, "-NoProfile", "-Command", cagri],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "IKI" in done.stdout
    assert "erişim listesi yazılamadı" not in (done.stdout + done.stderr)
