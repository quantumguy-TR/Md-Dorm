"""Windows kurulum yolu ve port ilkesi.

Varsayılan çalışma alanı kullanıcının MDORM-STAGE klasörüdür. Başka bir kök
yalnız açıkça verilirse kabul edilir. Seçilen kökün dışına, yeniden ayrıştırma
noktasına ve dolu köke yazılmaz.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

RESERVED_PORTS = {
    80: "80 MDORM portu değildir.",
    443: "443 MDORM portu değildir.",
    8000: "8000 mevcut python dinleyicisine aittir. Süreç durdurulmaz.",
    8800: "8800 Nexus portudur.",
}

# Tam yol eşleşmesi. Alt klasörler ayrıca işaretlenir.
SENSITIVE_EXACT = {
    "C:\\",
    "C:\\USERS",
    "C:\\MDORM",
    "C:\\MDORM-DEV",
    "C:\\MDORMSECURE",
}
SENSITIVE_TREES = (
    "C:\\WINDOWS",
    "C:\\PROGRAM FILES",
    "C:\\PROGRAM FILES (X86)",
    "C:\\NEXUS",
    "C:\\MDORM",
    "C:\\MDORM-DEV",
    "C:\\MDORMSECURE",
    "C:\\USERS\\PUBLIC",
)

DEFAULT_WORKSPACE = "C:\\Operator\\MDORM-STAGE"
TEMP_ROOT = "C:\\TEMP"
INSTALL_DIR_NAME = "MDORM-DEV"
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class PolicyError(Exception):
    def __init__(self, kod: str, mesaj: str):
        super().__init__(mesaj)
        self.kod = kod
        self.mesaj = mesaj


def _yol_parcasi(part: str) -> None:
    if part.endswith(" ") or part.endswith(".") or ":" in part:
        raise PolicyError("YOL_GECERSIZ", "Yol parçası geçersiz.")
    if re.search(r"~\d", part):
        raise PolicyError("KISA_AD", "Kısa ad veya tilde takma adı çözülmedi. Uzun yolu yazın. GetLongPathName bu ortamda çalıştırılmaz.")


def _normalize_posix(raw: str) -> str:
    """Laboratuvar mutlak yolu. Windows sürücü kuralı durur. Üst dizine çıkış reddedilir."""
    parts: list[str] = []
    for part in str(raw).split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                raise PolicyError("YOL_TRAVERSAL", "Yol kökünün dışına çıkar.")
            parts.pop()
            continue
        _yol_parcasi(part)
        parts.append(part)
    if not parts:
        return "\\"
    return "\\" + "\\".join(parts)


def normalize_windows_path(raw: str) -> str:
    if raw is None or not str(raw).strip():
        raise PolicyError("YOL_BOS", "Yol boş.")
    original = str(raw)
    if "\x00" in original:
        raise PolicyError("YOL_YASAK", "UNC, boş bayt veya göreli kök kabul edilmez.")
    text = original.replace("/", "\\")
    if text.startswith("\\\\"):
        raise PolicyError("YOL_YASAK", "UNC, boş bayt veya göreli kök kabul edilmez.")
    match = re.match(r"^([A-Za-z]):\\(.*)$", text)
    if not match:
        if os.name != "nt" and original.startswith("/") and not original.startswith("//"):
            return _normalize_posix(original)
        raise PolicyError("YOL_MUTLAK", "Yol sürücü harfiyle mutlak olmalıdır.")
    drive = match.group(1).upper() + ":"
    parts: list[str] = []
    for part in match.group(2).split("\\"):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                raise PolicyError("YOL_TRAVERSAL", "Yol sürücü kökünün dışına çıkar.")
            parts.pop()
            continue
        _yol_parcasi(part)
        parts.append(part)
    if not parts:
        return drive + "\\"
    return drive + "\\" + "\\".join(parts)


def _key(path: str) -> str:
    return normalize_windows_path(path).upper()


def _parent(path: str) -> str | None:
    norm = normalize_windows_path(path)
    if norm.endswith("\\"):
        return None
    parent, _, _leaf = norm.rpartition("\\")
    if parent.endswith(":"):
        return parent + "\\"
    return parent


def _profile_root() -> str:
    raw = os.environ.get("USERPROFILE")
    if raw and re.match(r"^[A-Za-z]:[\\/]", raw):
        return normalize_windows_path(raw)
    return r"C:\Operator"


def is_temp_path(path: str) -> bool:
    key = _key(path).rstrip("\\")
    root = _key(TEMP_ROOT).rstrip("\\")
    return key == root or key.startswith(root + "\\")


def is_under_profile(path: str) -> bool:
    profile = _key(_profile_root()).rstrip("\\")
    key = _key(path).rstrip("\\")
    return key == profile or key.startswith(profile + "\\")


def is_sensitive(path: str) -> bool:
    key = _key(path).rstrip("\\")
    if key in {item.rstrip("\\") for item in SENSITIVE_EXACT} or key == "C:":
        return True
    for root in SENSITIVE_TREES:
        root_key = root.rstrip("\\")
        if key == root_key or key.startswith(root_key + "\\"):
            return True
    return False


def windows_prefix(root: str) -> str:
    """Kardeş klasör öneki geçmesin. Kökün sonuna ayırıcı eklenir."""
    return str(root).rstrip("\\") + "\\"


def windows_under(path: str, root: str) -> bool:
    return str(path).startswith(windows_prefix(root))


def is_strict_child(parent: str, child: str) -> bool:
    parent_key = _key(parent).rstrip("\\")
    child_key = _key(child).rstrip("\\")
    return child_key.startswith(parent_key + "\\")


def is_direct_child(parent: str, child: str, name: str) -> bool:
    expected = _key(parent).rstrip("\\") + "\\" + name.upper()
    return _key(child) == expected


def _ancestors(path: str) -> list[str]:
    found = []
    current = normalize_windows_path(path)
    while True:
        found.append(current)
        parent = _parent(current)
        if parent is None or parent == current:
            break
        current = parent
    return found


def _real_reparse(path: str) -> bool:
    if os.path.islink(path):
        return True
    try:
        attrs = getattr(os.lstat(path), "st_file_attributes", 0)
    except OSError:
        return False
    return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)


def _real_exists(path: str) -> bool:
    return os.path.lexists(path)


def decide_install_layout(
    *,
    workspace: str,
    staging: str,
    install_root: str,
    port: int,
    listening_ports: set[int] | None = None,
    explicit_workspace: bool = False,
    existing_paths: set[str] | None = None,
    reparse_paths: set[str] | None = None,
) -> dict:
    """Kurulum yerleşimini kabul veya reddeder. Yazma yapmaz."""
    if not explicit_workspace:
        workspace = DEFAULT_WORKSPACE
    workspace_norm = normalize_windows_path(workspace)
    staging_norm = normalize_windows_path(staging)
    install_norm = normalize_windows_path(install_root)
    if any(is_temp_path(path) for path in (workspace_norm, staging_norm, install_norm)):
        raise PolicyError("TEMP_YASAK", "C:\\TEMP ve altı çalışma alanı olamaz.")
    if is_sensitive(workspace_norm):
        raise PolicyError("CALISMA_ALANI_YASAK", "Çalışma alanı hassas veya sürücü kökü.")
    if not is_under_profile(workspace_norm):
        raise PolicyError("PROFIL_DISI", "Çalışma alanı yalnız kullanıcı profilinin altında olabilir.")
    if not explicit_workspace and _key(workspace_norm) != _key(DEFAULT_WORKSPACE):
        raise PolicyError("VARSAYILAN_KOK", "Varsayılan çalışma alanı yalnız kullanıcı sahnesi MDORM-STAGE olur.")
    if not is_strict_child(workspace_norm, staging_norm):
        raise PolicyError("SAHNE_DISI", "Kurulum kaynağı seçilen çalışma alanının içinde değil.")
    if not is_direct_child(workspace_norm, install_norm, INSTALL_DIR_NAME):
        raise PolicyError("KURULUM_COCUGU", "Kurulum kökü çalışma alanının MDORM-DEV çocuğu olmalıdır.")
    if is_strict_child(staging_norm, install_norm) or is_strict_child(install_norm, staging_norm):
        raise PolicyError("KOK_IC_ICE", "Kaynak ve kurulum kökü iç içe olamaz.")
    if is_sensitive(install_norm) or is_sensitive(staging_norm):
        raise PolicyError("HASSAS_YOL", "Hassas dizine yazılmaz.")
    listening = set(listening_ports or ())
    if port in RESERVED_PORTS:
        raise PolicyError("PORT_YASAK", RESERVED_PORTS[port])
    if port < 1 or port > 65535:
        raise PolicyError("PORT_GECERSIZ", "Port geçersiz.")
    if port in listening:
        raise PolicyError("PORT_DOLU", "Port dolu. Mevcut süreç durdurulmaz.")

    def exists(path: str) -> bool:
        if existing_paths is not None:
            return _key(path) in {_key(item) for item in existing_paths}
        return _real_exists(path)

    def reparse(path: str) -> bool:
        if reparse_paths is not None and _key(path) in {_key(item) for item in reparse_paths}:
            return True
        if existing_paths is not None:
            return False
        return _real_reparse(path)

    for label, path in (("çalışma alanı", workspace_norm), ("kaynak", staging_norm), ("kurulum", install_norm)):
        for ancestor in _ancestors(path):
            if reparse(ancestor):
                raise PolicyError("REPARSE", f"{label} yeniden ayrıştırma noktası içeriyor.")
    if not exists(workspace_norm):
        raise PolicyError("CALISMA_ALANI_YOK", "Çalışma alanı yok. Betik onu oluşturmaz.")
    if not exists(staging_norm):
        raise PolicyError("SAHNE_YOK", "Kurulum kaynağı yok.")
    if exists(install_norm):
        raise PolicyError("UZERINE_YAZMA", "Kurulum kökü zaten var. Üzerine yazılmaz.")
    return {
        "uygun": True,
        "workspace": workspace_norm,
        "staging": staging_norm,
        "install_root": install_norm,
        "port": port,
        "explicit_workspace": explicit_workspace,
    }


def decide_remove(
    *,
    workspace: str,
    install_root: str,
    explicit_workspace: bool,
    existing_paths: set[str] | None = None,
    reparse_paths: set[str] | None = None,
) -> dict:
    """Kaldırma yalnız seçilen çalışma alanındaki MDORM-DEV kökünü hedefler."""
    if not explicit_workspace:
        workspace = DEFAULT_WORKSPACE
    workspace_norm = normalize_windows_path(workspace)
    install_norm = normalize_windows_path(install_root)
    if is_temp_path(workspace_norm) or is_temp_path(install_norm):
        raise PolicyError("TEMP_YASAK", "C:\\TEMP ve altı çalışma alanı olamaz.")
    if is_sensitive(workspace_norm) or is_sensitive(install_norm):
        raise PolicyError("HASSAS_YOL", "Hassas dizinden silme yapılmaz.")
    if not is_under_profile(workspace_norm):
        raise PolicyError("PROFIL_DISI", "Çalışma alanı yalnız kullanıcı profilinin altında olabilir.")
    if not is_direct_child(workspace_norm, install_norm, INSTALL_DIR_NAME):
        raise PolicyError("KURULUM_COCUGU", "Silinecek kök çalışma alanının MDORM-DEV çocuğu değil.")

    def exists(path: str) -> bool:
        if existing_paths is not None:
            return _key(path) in {_key(item) for item in existing_paths}
        return _real_exists(path)

    def reparse(path: str) -> bool:
        if reparse_paths is not None and _key(path) in {_key(item) for item in reparse_paths}:
            return True
        if existing_paths is not None:
            return False
        return _real_reparse(path)

    for ancestor in _ancestors(install_norm):
        if reparse(ancestor):
            raise PolicyError("REPARSE", "Kaldırma yolu yeniden ayrıştırma noktası içeriyor.")
    if not exists(install_norm):
        raise PolicyError("KURULUM_YOK", "Kurulum kökü yok. Başka yol silinmedi.")
    return {"uygun": True, "workspace": workspace_norm, "install_root": install_norm}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mdorm.install_policy")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--staging", default="")
    parser.add_argument("--install-root", required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--listening", default="")
    parser.add_argument("--explicit", choices=("true", "false"), required=True)
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args(argv)
    listening = {int(item) for item in args.listening.split(",") if item.strip()}
    try:
        if args.remove:
            report = decide_remove(
                workspace=args.workspace,
                install_root=args.install_root,
                explicit_workspace=args.explicit == "true",
            )
        else:
            report = decide_install_layout(
                workspace=args.workspace,
                staging=args.staging,
                install_root=args.install_root,
                port=args.port,
                listening_ports=listening,
                explicit_workspace=args.explicit == "true",
            )
    except PolicyError as exc:
        from mdorm.machine_io import write_json

        write_json({"uygun": False, "kod": exc.kod, "mesaj": exc.mesaj})
        return 2
    from mdorm.machine_io import write_json

    write_json(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
