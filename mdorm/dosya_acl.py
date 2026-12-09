"""Sır dosyası erişimi. POSIX kip, Windows ACL.

Windows'ta chmod grup bitini düşürmez. Karar SID iledir: sahip, SYSTEM
S-1-5-18 ve Administrators S-1-5-32-544 okuyabilir. Everyone, Users ve
Authenticated Users okuyamaz.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from mdorm.clm_acl import SID_ADMINISTRATORS, SID_AUTHENTICATED_USERS, SID_EVERYONE, SID_SYSTEM, SID_USERS, acl_is_private, read_windows_acl, resolve_command, sahip_kabul

_BROAD = (SID_EVERYONE, SID_USERS, SID_AUTHENTICATED_USERS)


def _nt() -> bool:
    return os.name == "nt"


def access_is_private(path: Path) -> bool:
    """POSIX'te grup ve diğerleri kapalıdır. Windows'ta ACL yalnız sahip, SYSTEM ve Administrators okur."""
    if os.name == "nt":
        try:
            owner, aces = read_windows_acl(path)
        except OSError:
            return False
        ok, _message = acl_is_private(owner, aces, _current_user_sid())
        return ok
    return (path.stat().st_mode & 0o077) == 0


def _windows_user() -> str:
    found = subprocess.run([resolve_command("whoami.exe")], capture_output=True, text=True, check=False)
    name = (found.stdout or "").strip()
    if name:
        return name
    return os.environ.get("USERNAME") or ""


def _icacls(path: Path, *args: str, required: bool) -> None:
    done = subprocess.run([resolve_command("icacls.exe"), str(path), *args], capture_output=True, text=True, check=False)
    if required and done.returncode != 0:
        raise OSError(done.stderr.strip() or "icacls")


def path_is_reparse(path: Path) -> bool:
    """Sembolik bağ ve Windows yeniden ayrıştırma noktası hedeftir. İzlenmez."""
    if os.path.islink(path):
        return True
    if os.name != "nt" or not os.path.lexists(path):
        return False
    import ctypes

    attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
    invalid = 0xFFFFFFFF
    reparse = 0x400
    return attrs != invalid and bool(attrs & reparse)


def reddet_reparse_zinciri(path: Path) -> None:
    """Dosya veya ebeveyn yeniden ayrıştırma noktasıysa istisna. İçerik okunmaz."""
    current = Path(path)
    while True:
        if path_is_reparse(current):
            raise OSError("Yeniden ayrıştırma noktası var. İçerik okunmadı.")
        parent = current.parent
        if parent == current:
            break
        current = parent


def owned_by_account(path: Path) -> bool:
    """Üzerine yazılacak dosya yalnız bu hesabınsa doğrudur."""
    if path_is_reparse(path) or not os.path.lexists(path):
        return False
    if os.name != "nt":
        return path.lstat().st_uid == os.geteuid()
    try:
        owner, _aces = read_windows_acl(path)
    except OSError:
        return False
    return sahip_kabul(owner, _current_user_sid())


def _current_user_sid() -> str:
    found = subprocess.run([resolve_command("whoami.exe"), "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=False)
    text = (found.stdout or "").strip()
    if "," not in text:
        return ""
    sid = text.split(",")[-1].strip().strip('"')
    if sid.upper().startswith("S-1-"):
        return sid
    return ""


def oturum_yukseltilmis() -> bool | None:
    """None: whoami belirteci okunamadı. True: yüksek bütünlük (TokenElevation).

    OpenProcessToken tutamacı 64 bitte kesildiği için kullanılmaz. `_current_user_sid` ile aynı whoami yolu.
    """
    if os.name != "nt":
        return None
    try:
        found = subprocess.run(
            [resolve_command("whoami.exe"), "/groups", "/fo", "csv"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    grup = found.stdout or ""
    if "S-1-16-" not in grup:
        return None
    return "S-1-16-12288" in grup or "S-1-16-16384" in grup


def _izin_hatasi(eylem: str, exc: BaseException | None = None) -> OSError:
    parcalar: list[str] = []
    if exc is not None:
        win = getattr(exc, "winerror", None)
        err = getattr(exc, "errno", None)
        if isinstance(win, int):
            parcalar.append(f"WinError {win}")
        if isinstance(err, int):
            parcalar.append(f"errno {err}")
    etiket = (" " + ", ".join(parcalar) + ".") if parcalar else " WinError 5."
    return OSError(
        "Var olan dosya yazilamadi."
        + etiket
        + " Salt okunur, baska sahip veya devralinmis ACL. "
        + eylem
        + " Icerik degistirilmedi."
    )


def _readonly_kaldir(path: Path) -> None:
    """Windows salt okunur özniteliğini kaldırır. POSIX'te iş yoktur."""
    if not _nt() or not os.path.lexists(path):
        return
    import ctypes

    get_attr = ctypes.windll.kernel32.GetFileAttributesW
    set_attr = ctypes.windll.kernel32.SetFileAttributesW
    readonly = 0x1
    invalid = 0xFFFFFFFF
    attrs = get_attr(str(path))
    if attrs == invalid or not (attrs & readonly):
        return
    if not set_attr(str(path), attrs & ~readonly):
        raise _izin_hatasi("Salt okunur ozellik kalkmadi.")


def allow_replace(path: Path) -> None:
    """Var olan (R) dosyanın üzerine yazılabilsin. Kalıcı ACL protect_private ile kapanır."""
    if not _nt():
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return
    _readonly_kaldir(path)
    user = _windows_user()
    if not user:
        raise OSError("Windows kullanıcısı okunamadı. Dosya değiştirilmedi.")
    try:
        _icacls(path, "/grant", f"{user}:(F)", required=True)
    except OSError as exc:
        raise _izin_hatasi("Yazma izni acilamadi.", exc) from exc


def _tam_yaz(fd: int, data: bytes) -> None:
    kalan = memoryview(data)
    while kalan:
        yazilan = os.write(fd, kalan)
        if yazilan <= 0:
            raise OSError("Dosya yazilamadi.")
        kalan = kalan[yazilan:]


def _gecici_sil(temporary: Path) -> None:
    if not os.path.lexists(temporary):
        return
    try:
        if _nt():
            allow_replace(temporary)
        temporary.unlink()
    except OSError:
        return


def _icerik_dogrula(path: Path, data: bytes) -> None:
    try:
        bulunan = path.read_bytes()
    except OSError as exc:
        raise _izin_hatasi("Dosya dogrulanamadi.", exc) from exc
    if bulunan != data:
        raise OSError("Dosya icerigi guncellenmedi.")


def replace_private(path: Path, data: bytes) -> None:
    """Aynı dizinde geçici dosyaya yazar, korur, os.replace ile değiştirir.

    Var olan salt okunur dosyada önce silme hakkı açılır. Taşıma bitince
    baytlar geri okunur; eski içerik duruyorsa başarı dönülmez.
    """
    reddet_reparse_zinciri(path)
    temporary = path.with_name(path.name + ".yeni")
    reddet_reparse_zinciri(temporary.parent)
    if path_is_reparse(temporary):
        raise OSError("Yeniden ayrıştırma noktası veya sembolik bağ. Yazılmadı.")
    if os.path.lexists(path):
        if not owned_by_account(path):
            raise _izin_hatasi("Dosya baska hesabin.")
    if os.path.lexists(temporary):
        if path_is_reparse(temporary):
            raise OSError("Yeniden ayrıştırma noktası veya sembolik bağ. Yazılmadı.")
        _gecici_sil(temporary)
        if os.path.lexists(temporary):
            raise _izin_hatasi("Gecici dosya silinemedi.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.name == "sir" and not _nt():
        try:
            path.parent.chmod(0o700)
        except OSError:
            pass
    fd = os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        _tam_yaz(fd, data)
    finally:
        os.close(fd)
    try:
        protect_private(temporary)
        if os.path.lexists(path):
            if path_is_reparse(path):
                raise OSError("Yeniden ayrıştırma noktası veya sembolik bağ. Yazılmadı.")
            if not owned_by_account(path):
                raise _izin_hatasi("Dosya baska hesabin.")
            allow_replace(path)
        if _nt():
            allow_replace(temporary)
        try:
            os.replace(temporary, path)
        except OSError as exc:
            raise _izin_hatasi("Dosya tasinamadi.", exc) from exc
        protect_private(path)
        _icerik_dogrula(path, data)
    except OSError:
        _gecici_sil(temporary)
        raise


def protect_private(path: Path) -> None:
    """Dosyayı sahip okumasına kapatır. Windows'ta DACL yeniden yazılır, chmod yoktur."""
    if not _nt():
        path.chmod(0o600)
        return
    _readonly_kaldir(path)
    user = _windows_user()
    if not user:
        raise OSError("Windows kullanıcısı okunamadı. ACL yazılmadı.")
    try:
        _icacls(path, "/inheritance:r", required=True)
        _icacls(
            path,
            "/grant:r",
            f"*{SID_SYSTEM}:(R)",
            f"*{SID_ADMINISTRATORS}:(R)",
            f"{user}:(R)",
            required=True,
        )
        _icacls(path, "/remove", *(f"*{sid}" for sid in _BROAD), required=False)
    except OSError as exc:
        raise _izin_hatasi("ACL yazilamadi.", exc) from exc
    _sahip_ata(path)
    if not access_is_private(path):
        raise OSError("Dosya ACL'i sahip, SYSTEM ve Administrators dışında açık kaldı.")


def _sahip_ata(path: Path) -> None:
    """Yeni dosyanın sahibini oturum SID'ine çeker. Yükseltilmiş oturumda sahip Administrators kalmasın.

    SetNamedSecurityInfo. runas ve icacls /setowner yok. Başarısız olursa ACL kararı sürer.
    """
    if os.name != "nt":
        return
    sid = _current_user_sid()
    if not sid:
        return
    import ctypes
    from ctypes import wintypes

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psid = ctypes.c_void_p()
    if not adv.ConvertStringSidToSidW(ctypes.c_wchar_p(sid), ctypes.byref(psid)):
        return
    try:
        adv.SetNamedSecurityInfoW.argtypes = [
            wintypes.LPWSTR,
            wintypes.INT,
            wintypes.DWORD,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        adv.SetNamedSecurityInfoW.restype = wintypes.DWORD
        adv.SetNamedSecurityInfoW(ctypes.c_wchar_p(str(path)), 1, 0x1, psid, None, None, None)
    finally:
        if psid:
            kernel.LocalFree(psid)
