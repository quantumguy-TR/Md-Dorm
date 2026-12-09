"""Kurulu köke kod kaplaması. Sır, veri ve sanal ortam kopyalanmaz."""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

_SKIP = {".venv", "__pycache__", "secrets", "incoming", "pgdata", "pgsql", "pgsql-unpack", "backup"}
_DENY = {".venv", "secrets", "incoming", "pgdata", "pgsql", "pgsql-unpack", "backup"}


def iter_overlay_files(root: Path | None = None) -> tuple[str, ...]:
    root = root or Path(__file__).resolve().parents[1]
    found: list[str] = []
    for relative in ("mdorm", "alembic", "deploy/windows", "deploy/sql", "deploy/linux", "openapi", "docs", "tests"):
        base = root / relative
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix == ".pyc":
                continue
            if any(part in _SKIP for part in path.parts):
                continue
            name = path.name
            if name.startswith("overlay-") and name.endswith(".sha256"):
                continue
            found.append(path.relative_to(root).as_posix())
    for name in ("pyproject.toml", "requirements.lock", "requirements-lab.lock", "alembic.ini", "README.md", "deploy/pypdf.sha256", "deploy/pika.sha256", "deploy/rabbitmq.sha256"):
        if (root / name).is_file():
            found.append(name)
    return tuple(sorted(set(found)))


OVERLAY_FILES = iter_overlay_files()

_VERSION_RE = re.compile(r'__version__\s*=\s*"([0-9A-Za-z._-]+)"')

_DENY = (".venv", "secrets", "incoming", "pgdata", "pgsql", "pgsql-unpack", "backup")


def pin_rel(surum: str) -> str:
    if not re.fullmatch(r"[0-9A-Za-z._-]+", surum or ""):
        raise ValueError("surum")
    return f"deploy/windows/overlay-{surum}.sha256"


def kopyala_arac_ozeti(paket: Path, kurulum: Path) -> str:
    """Kaplama listesi kendi özet dosyasını içermez. Kuruluma ayrıca kopyalanır."""
    rel = pin_rel(read_installed_version(paket))
    src = paket / rel
    if not src.is_file():
        raise FileNotFoundError(rel)
    dst = kurulum / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    temporary = dst.with_name(dst.name + ".yeni")
    temporary.write_bytes(src.read_bytes())
    os.replace(temporary, dst)
    return rel


def read_installed_version(root: Path) -> str:
    path = root / "mdorm" / "__init__.py"
    if not path.is_file():
        return "bilinmiyor"
    match = _VERSION_RE.search(path.read_text(encoding="utf-8"))
    if not match:
        return "bilinmiyor"
    return match.group(1)


def guncelle_manifest_metni(raw: str, surum: str) -> bytes:
    """Kaplama sonrası manifesto. BOM okunur, sürüm yazılır, BOM'suz döner."""
    import json

    text = raw.lstrip("\ufeff")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("manifest")
    data["surum"] = surum
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if encoded.startswith(b"\xef\xbb\xbf"):
        raise ValueError("bom")
    return encoded


def package_version() -> str:
    from mdorm import __version__

    return __version__


def backup_folder_name(version: str, stamp: str) -> str:
    if not re.fullmatch(r"[0-9A-Za-z._-]+", version):
        raise ValueError("surum")
    if not re.fullmatch(r"[0-9]{14}", stamp):
        raise ValueError("zaman")
    name = f"backup/{version}-{stamp}"
    if name == "backup/0.1.1-20261108004200":
        raise ValueError("ilk yedek")
    return name


def plan_overlay_file(relative: str) -> dict:
    text = str(relative).replace("\\", "/").strip()
    if not text or text.startswith("/") or ".." in text.split("/"):
        return {"uygun": False, "kod": "YOL", "mesaj": "Kaplama yolu güvenli değil."}
    first = text.split("/", 1)[0]
    if first in _DENY or text in _DENY:
        return {"uygun": False, "kod": "DURUM", "mesaj": "Sır, veri veya sanal ortam kaplamaya girmez."}
    if text not in OVERLAY_FILES:
        return {"uygun": False, "kod": "LISTE_DISI", "mesaj": "Dosya kaplama listesinde yok."}
    return {"uygun": True, "kod": "TAMAM", "mesaj": text}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mdorm.overlay")
    sub = parser.add_subparsers(dest="command", required=True)
    installed = sub.add_parser("installed-version")
    installed.add_argument("--root", required=True)
    sub.add_parser("package-version")
    backup = sub.add_parser("backup-name")
    backup.add_argument("--version", required=True)
    backup.add_argument("--stamp", required=True)
    args = parser.parse_args(argv)
    if args.command == "installed-version":
        sys.stdout.buffer.write((read_installed_version(Path(args.root)) + "\n").encode("ascii"))
    elif args.command == "package-version":
        sys.stdout.buffer.write((package_version() + "\n").encode("ascii"))
    else:
        sys.stdout.buffer.write((backup_folder_name(args.version, args.stamp) + "\n").encode("ascii"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
