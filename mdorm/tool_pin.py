"""Dış durdurma aracı. Runtime paketinden import edilmez.

Başlatma, göç ve kaplama bu kapıyı kullanmaz. Yükleyici yalnız durdurma
modüllerini araç kökünden açar. Özet uyuşmazsa runtime koduna düşmez.
"""

from __future__ import annotations

import hashlib
import os
import re
import runpy
import sys
from pathlib import Path

REQUIRED = (
    "mdorm/__init__.py",
    "mdorm/tool_pin.py",
    "mdorm/roots.py",
    "mdorm/process_tree.py",
    "mdorm/install_policy.py",
    "mdorm/machine_io.py",
    "deploy/windows/Durdur-MDORM.ps1",
    "deploy/windows/Mdrm-Ortak.ps1",
)
_ALLOWED = {"mdorm.roots": {"durdur", "yol"}, "mdorm.process_tree": {""}}
_VERSION = re.compile(r'__version__\s*=\s*"([0-9A-Za-z._-]+)"')


def verify_tool_package(tool: Path) -> str:
    """Araç dosyalarını kendi overlay özetiyle karşılaştırır. Boş dizgi uyumdur."""
    root = Path(tool)
    init = root / "mdorm" / "__init__.py"
    if not init.is_file():
        return "Araç sürümü okunamadı. Runtime koduna düşülmedi."
    match = _VERSION.search(init.read_text(encoding="utf-8"))
    if not match:
        return "Araç sürümü okunamadı. Runtime koduna düşülmedi."
    overlay = root / "deploy" / "windows" / f"overlay-{match.group(1)}.sha256"
    if not overlay.is_file():
        return "Araç özeti yok. Runtime koduna düşülmedi."
    expected: dict[str, str] = {}
    for line in overlay.read_text(encoding="utf-8").splitlines():
        if len(line) > 66 and line[64:66] == "  ":
            expected[line[66:].replace("\\", "/")] = line[:64].lower()
    for relative in REQUIRED:
        digest = expected.get(relative)
        path = root / relative
        if not digest or not path.is_file():
            return f"Araç özetinde yok: {relative}. Runtime koduna düşülmedi."
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            return f"Araç özeti uyuşmuyor: {relative}. Runtime koduna düşülmedi."
    return ""


def pin_sys_path(tool: Path, runtime: Path) -> None:
    tool_resolved = tool.resolve()
    runtime_resolved = runtime.resolve()
    kept: list[str] = []
    for entry in list(sys.path):
        if not entry:
            continue
        try:
            resolved = Path(entry).resolve()
        except OSError:
            continue
        if resolved == tool_resolved or resolved == runtime_resolved or _under(resolved, runtime_resolved):
            continue
        kept.append(entry)
    sys.path[:] = [str(tool_resolved), *kept]


def _under(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def main() -> None:
    tool = Path(os.environ["MDORM_TOOL_ROOT"]).resolve()
    runtime = Path(os.environ["MDORM_RUNTIME_ROOT"]).resolve()
    if Path(__file__).resolve() != (tool / "mdorm" / "tool_pin.py").resolve():
        raise SystemExit(3)
    if tool == runtime:
        raise SystemExit(3)
    module = os.environ.get("MDORM_PINNED_MODULE") or ""
    argument = os.environ.get("MDORM_PINNED_ARGV") or ""
    if argument not in _ALLOWED.get(module, set()):
        raise SystemExit(3)
    pin_sys_path(tool, runtime)
    reason = verify_tool_package(tool)
    if reason:
        sys.stderr.write(reason + "\n")
        raise SystemExit(3)
    sys.argv = [module] if not argument else [module, argument]
    import mdorm

    loaded = Path(mdorm.__file__).resolve()
    if loaded != (tool / "mdorm" / "__init__.py").resolve():
        raise SystemExit(3)
    runpy.run_module(module, run_name="__main__")


if __name__ == "__main__":
    main()
