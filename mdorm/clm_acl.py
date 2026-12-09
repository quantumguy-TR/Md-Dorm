"""CLM sır dosyası ACL'i. Karar SID iledir; yerelleştirilmiş ad kabul edilmez.

SYSTEM S-1-5-18, Administrators S-1-5-32-544 ve dosya sahibinin SID'i okuyabilir.
Everyone S-1-1-0, Users S-1-5-32-545 ve Authenticated Users S-1-5-11 okuyamaz.
Windows okuması .NET GetAccessRules(SecurityIdentifier) çıktısıdır.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

SID_SYSTEM = "S-1-5-18"
SID_ADMINISTRATORS = "S-1-5-32-544"
SID_EVERYONE = "S-1-1-0"
SID_USERS = "S-1-5-32-545"
SID_AUTHENTICATED_USERS = "S-1-5-11"
_ALLOWED = {SID_SYSTEM, SID_ADMINISTRATORS}
_DENIED = {SID_EVERYONE, SID_USERS, SID_AUTHENTICATED_USERS}


def resolve_command(
    name: str,
    *,
    windows: bool | None = None,
    system_root: str | None = None,
    path_env: str | None = None,
    cwd: str | None = None,
) -> str:
    """Windows sistem aracı. Önce System32, sonra PATH. Çalışma dizini aday değildir."""
    is_windows = (os.name == "nt") if windows is None else windows
    if not is_windows:
        return name
    root = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or ""
    if system_root is not None:
        root = system_root
    here = os.path.abspath(os.getcwd() if cwd is None else cwd)
    if root:
        system32 = os.path.join(root, "System32")
        for candidate in (name, name if name.lower().endswith(".exe") else name + ".exe"):
            full = os.path.join(system32, candidate)
            if os.path.isfile(full):
                return os.path.abspath(full)
    search = os.environ.get("PATH", "") if path_env is None else path_env
    suffixes = ("",) if name.lower().endswith(".exe") else ("", ".exe")
    for folder in search.split(os.pathsep):
        item = folder.strip().strip('"')
        if not item:
            continue
        rooted = item.startswith("\\\\") or item.startswith("/") or (len(item) >= 3 and item[1] == ":" and item[2] in "\\/")
        if not rooted:
            continue
        directory = os.path.abspath(item)
        if os.path.normcase(directory) == os.path.normcase(here):
            continue
        for suffix in suffixes:
            full = os.path.join(directory, name + suffix)
            if os.path.isfile(full):
                return os.path.abspath(full)
    raise OSError(f"Yerel komut yok. {name} bulunamadı. Çalışma dizini aday sayılmadı.")

_ACL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$acl = Get-Acl -LiteralPath $env:MDORM_ACL_PATH
$owner = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
Write-Output ('OWNER ' + $owner)
$rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
foreach ($rule in $rules) {
  $sid = $rule.IdentityReference.Value
  $kind = $rule.AccessControlType.ToString()
  $rights = $rule.FileSystemRights.ToString()
  $inherited = '0'
  if ($rule.IsInherited) { $inherited = '1' }
  Write-Output ('ACE ' + $sid + ' ' + $kind + ' ' + $inherited + ' ' + $rights)
}
"""


def _sid(value: str) -> str:
    return str(value or "").strip().upper()


def _numeric_read(token: str) -> bool:
    try:
        value = int(token, 10)
    except ValueError:
        return False
    bits = value & 0xFFFFFFFF
    # ReadData, ReadControl, and the GenericRead high bit. Write-only stays closed.
    return bool(bits & (0x1 | 0x00020000 | 0x80000000))


def rights_allow_read(access_type: str, rights: str) -> bool:
    if access_type.casefold() != "allow":
        return False
    folded = rights.casefold()
    if any(token in folded for token in ("read", "fullcontrol", "modify", "genericread")):
        return True
    for token in re_split_rights(rights):
        if _numeric_read(token):
            return True
    return False


def re_split_rights(rights: str) -> list[str]:
    return [part.strip() for part in rights.replace(",", " ").split() if part.strip()]


def parse_sid_acl(output: str) -> tuple[str, list[dict]]:
    """OWNER ve ACE satırları. Görünen ad yok."""
    owner = ""
    aces = []
    for raw in output.splitlines():
        line = raw.strip()
        if line.startswith("OWNER "):
            owner = line[6:].strip()
            continue
        if not line.startswith("ACE "):
            continue
        body = line[4:]
        parts = body.split(" ")
        if len(parts) < 3:
            continue
        sid = parts[0]
        kind = parts[1] if len(parts) > 1 else ""
        inherited = False
        rights = ""
        if len(parts) >= 4 and parts[2] in {"0", "1"}:
            inherited = parts[2] == "1"
            rights = " ".join(parts[3:])
        elif len(parts) >= 3:
            rights = " ".join(parts[2:])
        allow = kind.casefold() == "allow"
        aces.append(
            {
                "sid": sid.strip(),
                "read": rights_allow_read(kind, rights),
                "allow": allow,
                "inherited": inherited,
            }
        )
    return owner, aces


def trustee_allowed(sid: str, owner_sid: str) -> bool:
    folded = _sid(sid)
    if not folded or folded in _DENIED:
        return False
    if folded == _sid(owner_sid):
        return True
    return folded in _ALLOWED


def sahip_kabul(owner_sid: str, current_sid: str) -> bool:
    """Dosya sahibi oturum kullanıcısı ya da yükseltilmiş oturumun Administrators grubudur."""
    owner = _sid(owner_sid)
    current = _sid(current_sid)
    if not owner or not current:
        return False
    return owner == current or owner == _sid(SID_ADMINISTRATORS)


def _hak_acar(rights: str) -> bool:
    folded = (rights or "").casefold()
    if any(token in folded for token in ("write", "modify", "fullcontrol", "delete", "genericall", "genericwrite", "changepermissions", "takeownership", "write_dac", "write_owner")):
        return True
    for token in re_split_rights(rights or ""):
        try:
            bits = int(token, 10) & 0xFFFFFFFF
        except ValueError:
            continue
        # DELETE, WRITE_DAC, WRITE_OWNER, GENERIC_ALL, GENERIC_WRITE, FILE_WRITE_DATA
        if bits & (0x00010000 | 0x00040000 | 0x00080000 | 0x10000000 | 0x40000000 | 0x2 | 0x4 | 0x100):
            return True
    return False


def _ace_opens(ace: dict) -> bool:
    if ace.get("allow") is False:
        return False
    if ace.get("read"):
        return True
    rights = str(ace.get("rights") or "")
    if rights and (_hak_acar(rights) or rights_allow_read("Allow", rights)):
        return True
    return bool(ace.get("allow")) and bool(ace.get("read"))


def private_acl_uygun(owner_sid: str, aces: list, current_sid: str) -> dict:
    """Sır dosyası ACL'i. Oturum kullanıcısı, SYSTEM ve yerel Administrators. Devralınan ACE yok.

    Sahip, oturum kullanıcısı ya da BUILTIN\\Administrators olabilir. İzinli ACE
    oturum SID'i, SYSTEM ve Administrators ile sınırlıdır. Users, Authenticated
    Users ve Everyone reddedilir.
    """
    owner = _sid(owner_sid)
    current = _sid(current_sid)
    if not sahip_kabul(owner, current):
        return {"uygun": False, "kod": "SAHIP", "mesaj": "Sır dosyası bu hesabın değil. İçerik okunmadı.", "loglanmaz": True}
    if not isinstance(aces, list) or not aces:
        return {"uygun": False, "kod": "ACL", "mesaj": "Sır dosyasının erişim listesi yok. İçerik okunmadı.", "loglanmaz": True}
    saw_user = False
    for ace in aces:
        if not isinstance(ace, dict):
            return {"uygun": False, "kod": "ACL", "mesaj": "Sır erişim kaydı bozuk. İçerik okunmadı.", "loglanmaz": True}
        if ace.get("inherited") is True:
            return {"uygun": False, "kod": "ACL", "mesaj": "Sır dosyasında devralınan erişim var. İçerik okunmadı.", "loglanmaz": True}
        if ace.get("allow") is False:
            continue
        if ace.get("allow") is not True and not _ace_opens(ace):
            continue
        sid = _sid(str(ace.get("sid") or ""))
        if not sid or sid in _DENIED or (sid != current and sid not in _ALLOWED):
            return {
                "uygun": False,
                "kod": "ACL",
                "mesaj": "Sır dosyasına sahip, SYSTEM ve Administrators dışında erişim var. İçerik okunmadı.",
                "loglanmaz": True,
            }
        if sid == current and (ace.get("read") or rights_allow_read("Allow", str(ace.get("rights") or ""))):
            saw_user = True
    if not saw_user:
        return {"uygun": False, "kod": "ACL", "mesaj": "Sır dosyasını sahibi okuyamıyor. İçerik okunmadı.", "loglanmaz": True}
    return {
        "uygun": True,
        "kod": "ACL",
        "mesaj": "Sır dosyasını sahip, SYSTEM ve Administrators okur. Devralınan erişim yok.",
        "loglanmaz": True,
    }


def acl_is_private(owner_sid: str, aces: list[dict], current_sid: str | None = None) -> tuple[bool, str]:
    report = private_acl_uygun(owner_sid, aces, current_sid or owner_sid)
    if report["uygun"]:
        return True, ""
    if report["kod"] == "SAHIP" or not aces:
        return False, "CLM servis sır dosyasının ACL'i okunamadı. Süreç açılmadı."
    if "sahibi okuyamıyor" in report["mesaj"]:
        return False, "CLM servis sır dosyasının sahibinin okuma hakkı yok. Süreç açılmadı."
    return False, "CLM servis sır dosyasının ACL'i yalnız sahip, SYSTEM ve Administrators olabilir."


def read_windows_acl(path: Path) -> tuple[str, list[dict]]:
    if os.name != "nt":
        raise OSError("Windows ACL bu ortamda okunmaz.")
    env = dict(os.environ)
    env["MDORM_ACL_PATH"] = str(path)
    listed = subprocess.run(
        [resolve_command("powershell.exe"), "-NoProfile", "-NonInteractive", "-Command", _ACL_SCRIPT],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if listed.returncode != 0 or not listed.stdout:
        raise OSError("acl")
    owner, aces = parse_sid_acl(listed.stdout)
    if not owner or not aces:
        raise OSError("acl")
    return owner, aces
