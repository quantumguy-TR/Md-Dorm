"""Çıplak yerel komut çalışma dizininden seçilmez."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mdorm.clm_acl import resolve_command
from mdorm.gerial import _paket_araci
from mdorm.roots import _layout_paths

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def _pwsh() -> str:
    found = shutil.which("pwsh")
    for path in (found, "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Betik çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def _plant(path: Path, token: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\nprintf '%s\\n' {token}\n", encoding="utf-8")
    path.chmod(0o755)


def test_pg_araclari_paket_ici_tam_yol():
    layout = _layout_paths(r"C:\MDORM-DEV", r"C:\MDORM-DEV", kod="YERINDE", mesaj="tam")
    for key in ("psql", "pg_dump", "pg_restore", "pg_ctl"):
        assert layout[key].endswith("\\pgsql\\bin\\" + key + ".exe")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "function Resolve-MdrmNativePath" in ortak
    assert 'Join-Path $env:SystemRoot "System32"' in ortak
    assert "Çalışma dizini aday sayılmadı" in ortak
    assert "Göreli ad reddedildi" in ortak
    assert "entryRooted" in ortak
    for path in WIN.glob("*.ps1"):
        text = path.read_text(encoding="utf-8-sig")
        for bare in ("psql.exe", "pg_dump.exe", "pg_restore.exe", "pg_ctl.exe", "initdb.exe"):
            assert f'-FilePath "{bare}"' not in text
    with pytest.raises(RuntimeError) as raised:
        _paket_araci("psql", "psql")
    assert "Göreli ad aranmaz" in str(raised.value)
    with pytest.raises(RuntimeError):
        _paket_araci(r".\psql.exe", "psql")
    with pytest.raises(RuntimeError):
        _paket_araci("./psql", "psql")
    assert _paket_araci(r"C:\MDORM-DEV\pgsql\bin\psql.exe", "psql").endswith("psql.exe")
    assert _paket_araci("/usr/lib/postgresql/16/bin/psql", "psql").endswith("/psql")


def test_python_sistem_araci_calisma_dizinini_atlar(tmp_path: Path):
    system = tmp_path / "Windows" / "System32"
    system.mkdir(parents=True)
    (system / "icacls.exe").write_text("sys", encoding="utf-8")
    path_dir = tmp_path / "bin"
    path_dir.mkdir()
    (path_dir / "netstat.exe").write_text("path", encoding="utf-8")
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    (cwd / "icacls.exe").write_text("cwd", encoding="utf-8")
    (cwd / "netstat.exe").write_text("cwd", encoding="utf-8")
    chosen = resolve_command(
        "icacls.exe",
        windows=True,
        system_root=str(tmp_path / "Windows"),
        path_env=str(path_dir),
        cwd=str(cwd),
    )
    assert chosen == str((system / "icacls.exe").resolve())
    fallen = resolve_command(
        "netstat.exe",
        windows=True,
        system_root=str(tmp_path / "Windows"),
        path_env=str(path_dir),
        cwd=str(cwd),
    )
    assert fallen == str((path_dir / "netstat.exe").resolve())
    goreli = resolve_command(
        "netstat.exe",
        windows=True,
        system_root=str(tmp_path / "bos-windows"),
        path_env="evil" + os.pathsep + str(path_dir),
        cwd=str(cwd),
    )
    assert goreli == str((path_dir / "netstat.exe").resolve())
    with pytest.raises(OSError) as raised:
        resolve_command("yok.exe", windows=True, system_root=str(tmp_path / "Windows"), path_env="", cwd=str(cwd))
    assert "Çalışma dizini aday sayılmadı" in str(raised.value)
    assert resolve_command("python3", windows=False) == "python3"


def test_pwsh_ciplak_ad_tam_yol_ve_pathsiz(tmp_path: Path):
    """PS 5.1 ve 7 aynı çözücüyü kullanır. PATH boşken tam yol durur, çıplak ad düşer."""
    pwsh = _pwsh()
    if shutil.which("python3") is None:
        pytest.skip("python3 PATH'te yok. Çıplak ad koşulmadı. Atlama geçti sayılmaz.")
    bin_dir = tmp_path / "bin"
    cwd = tmp_path / "cwd"
    _plant(bin_dir / "mdorm-yol-070", "PATHHIT")
    _plant(bin_dir / "mdorm-sys-070", "PATHSYS")
    _plant(cwd / "mdorm-yol-070", "CWDHIT")
    _plant(cwd / "python3", "CWDHIT")
    _plant(tmp_path / "Windows" / "System32" / "mdorm-sys-070", "SYSHIT")
    missing = tmp_path / "yok" / "mdorm-yok.exe"
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            '$saved = $env:PATH',
            "try {",
            f'    Set-Location -LiteralPath "{cwd}"',
            f'    $env:PATH = "{bin_dir}" + [IO.Path]::PathSeparator + $saved',
            '    $bare = Invoke-MdrmNative -FilePath "mdorm-yol-070"',
            '    if ($bare.Text -ne "PATHHIT") { throw "bare $($bare.Text)" }',
            '    $py = Invoke-MdrmNative -FilePath "python3" -ArgumentList @("-c","print(\'PY3\')")',
            '    if ($py.Text -ne "PY3") { throw "py $($py.Text)" }',
            "    try {",
            '        Invoke-MdrmNative -FilePath "mdorm-yok-070" | Out-Null',
            '        throw "yok calisti"',
            "    } catch {",
            '        if ([string]$_.Exception.Message -notmatch "bulunamad") { throw }',
            "    }",
            "    try {",
            f'        Invoke-MdrmNative -FilePath "{missing}" | Out-Null',
            '        throw "yol calisti"',
            "    } catch {",
            '        if ([string]$_.Exception.Message -notmatch "PATH aranmad") { throw }',
            "    }",
            "    try {",
            '        Invoke-MdrmNative -FilePath "psql.exe" | Out-Null',
            '        throw "psql calisti"',
            "    } catch {",
            '        if ([string]$_.Exception.Message -notmatch "Paket") { throw }',
            "    }",
            '    $env:PATH = ""',
            "    try {",
            '        Invoke-MdrmNative -FilePath "mdorm-yol-070" | Out-Null',
            '        throw "pathsiz calisti"',
            "    } catch {",
            '        if ([string]$_.Exception.Message -notmatch "Çalışma dizini") { throw }',
            "    }",
            f'    $full = Invoke-MdrmNative -FilePath "{sys.executable}" -ArgumentList @("-c","print(\'TAMYOL\')")',
            '    if ($full.Text -ne "TAMYOL") { throw "tam $($full.Text)" }',
            "    function Test-MdrmWindows { return $true }",
            f'    $env:SystemRoot = "{tmp_path / "Windows"}"',
            f'    $env:PATH = "{bin_dir}"',
            '    $sys = Invoke-MdrmNative -FilePath "mdorm-sys-070"',
            '    if ($sys.Text -ne "SYSHIT") { throw "sys $($sys.Text)" }',
            '    Write-Output "YOL_OK"',
            "} finally {",
            "    $env:PATH = $saved",
            "}",
        ]
    )
    path = tmp_path / "yol.ps1"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "YOL_OK" in done.stdout
    assert "CWDHIT" not in done.stdout


def test_pwsh_goreli_yol_ve_goreli_path_atlanir(tmp_path: Path):
    pwsh = _pwsh()
    bin_dir = tmp_path / "bin"
    cwd = tmp_path / "cwd"
    _plant(bin_dir / "mdorm-goreli-071", "ABS")
    _plant(cwd / "evil" / "mdorm-goreli-071", "REL")
    _plant(cwd / "mdorm-goreli-071", "CWD")
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            f'. "{WIN / "Mdrm-Ortak.ps1"}"',
            f'Set-Location -LiteralPath "{cwd}"',
            f'$env:PATH = "evil" + [IO.Path]::PathSeparator + "{bin_dir}"',
            '    $bare = Invoke-MdrmNative -FilePath "mdorm-goreli-071"',
            'if ($bare.Text -ne "ABS") { throw "bare $($bare.Text)" }',
            "try {",
            '    Invoke-MdrmNative -FilePath ".\\mdorm-goreli-071" | Out-Null',
            '    throw "goreli calisti"',
            "} catch {",
            '    if ([string]$_.Exception.Message -notmatch "reddedildi") { throw }',
            "}",
            'Write-Output "GORELI_OK"',
        ]
    )
    path = tmp_path / "goreli.ps1"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    lines = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    assert "GORELI_OK" in lines
    assert "REL" not in lines and "CWD" not in lines
