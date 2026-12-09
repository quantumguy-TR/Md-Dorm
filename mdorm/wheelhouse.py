"""Tekerlek deposu. Kurulum python'u göçten önce eksik tekerleği adlandırır."""

from __future__ import annotations

import re
import sys
from pathlib import Path

_REQ = re.compile(r"^([A-Za-z0-9_.-]+)==([^\\\s#]+)$")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_lock(path: Path) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = _REQ.match(line)
        if match is None:
            continue
        found.append((match.group(1), match.group(2)))
    return found


def parse_wheel(filename: str) -> tuple[str, str, str, str, str] | None:
    if not filename.endswith(".whl"):
        return None
    parts = filename[:-4].split("-")
    if len(parts) < 5:
        return None
    platform, abi, python = parts[-1], parts[-2], parts[-3]
    rest = parts[:-3]
    if rest and rest[-1].isdigit():
        rest = rest[:-1]
    if len(rest) < 2:
        return None
    version = rest[-1]
    name = "-".join(rest[:-1])
    return name, version, python, abi, platform


def _platform_ok(platform: str) -> bool:
    if platform == "any":
        return True
    if sys.platform == "win32":
        wanted = "win_amd64" if sys.maxsize > 2**32 else "win32"
        return platform == wanted
    return "manylinux" in platform or platform.startswith("linux")


def _tag_ok(python: str, abi: str, platform: str) -> bool:
    if not _platform_ok(platform):
        return False
    current = f"cp{sys.version_info.major}{sys.version_info.minor}"
    if abi == "none":
        return python in {"py3", "py2.py3"} or python.startswith("py3")
    if abi == "abi3" and python.startswith("cp3") and sys.version_info.major == 3:
        minor = python[3:]
        return minor.isdigit() and int(minor) <= sys.version_info.minor
    return python == current and abi == current


def _installed(name: str) -> str | None:
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:
        return None
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def missing_wheels(lock: Path, houses: list[Path]) -> list[str]:
    """Kurulu sürüm kilitten farklıysa ve uygun tekerlek yoksa adını döndürür."""
    wheels = []
    for house in houses:
        if not house.is_dir():
            continue
        for path in house.glob("*.whl"):
            parsed = parse_wheel(path.name)
            if parsed is not None:
                wheels.append(parsed)
    missing: list[str] = []
    if sys.platform == "win32" and sys.maxsize > 2**32:
        tag = f"cp{sys.version_info.major}{sys.version_info.minor} win_amd64"
    elif sys.platform == "win32":
        tag = "win32"
    else:
        tag = "bu platform"
    for name, ver in read_lock(lock):
        got = _installed(name)
        if got == ver:
            continue
        needle = normalize(name)
        found = False
        for wheel_name, wheel_ver, python, abi, platform in wheels:
            if normalize(wheel_name) != needle or wheel_ver != ver:
                continue
            if _tag_ok(python, abi, platform):
                found = True
                break
        if not found:
            missing.append(f"Tekerlek yok: {name}=={ver} ({tag})")
    return missing


def houses_for(root: Path) -> list[Path]:
    primary = root / "deploy" / "wheelhouse"
    found = [primary]
    if sys.platform != "win32":
        linux = root / "deploy" / "wheelhouse-linux"
        if linux.is_dir():
            found.append(linux)
    return found


def main(argv: list[str] | None = None) -> int:
    import sys as _sys

    args = argv if argv is not None else _sys.argv[1:]
    root = Path(args[0]).resolve() if args else Path.cwd()
    lock = root / "requirements.lock"
    lines = missing_wheels(lock, houses_for(root))
    for line in lines:
        _sys.stdout.write(line + "\n")
    if lines:
        _sys.stdout.write("Göç başlamadı. Veritabanı değişmedi.\n")
        return 2
    _sys.stdout.write("Tekerlek deposu bu python için tam.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
