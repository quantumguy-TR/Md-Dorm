"""PowerShell 5.1 sürücüsü. BOM ve gerçek py başlatıcısı."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path


def write_ps1(path: Path, text: str) -> None:
    path.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))


def install_py(directory: Path, body: str) -> dict[str, str]:
    directory.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        script = directory / "mdorm_py_shim.py"
        script.write_text(body, encoding="utf-8")
        (directory / "py.cmd").write_text(
            '@echo off\r\n"%MDORM_TEST_PYTHON%" "%MDORM_PY_SHIM%" %*\r\n',
            encoding="ascii",
        )
        return {"MDORM_TEST_PYTHON": sys.executable, "MDORM_PY_SHIM": str(script)}
    shim = directory / "py"
    shim.write_text(body, encoding="utf-8")
    shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
    return {}
