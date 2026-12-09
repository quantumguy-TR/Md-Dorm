"""Oturum ortamı çocuk sürece kalır. HTTPS'siz parola girişi kapalıdır."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
_ATAMA = re.compile(
    r"(\$env:(?:MDORM_[A-Za-z0-9_]+|PGPASSWORD|PGPORT|PGHOST|PGHOSTADDR|PGDATABASE|PGUSER|PGPASSFILE|PYTHONPATH|PGBIN)\s*=|Set-Item\s+(?:-Path\s+)?[\"']?Env:|\[Environment\]::SetEnvironmentVariable|New-Item\s+(?:-Path\s+)?[\"']?Env:)",
    re.I,
)


def _yardimci_satirlari(text: str) -> set[int]:
    lines = text.splitlines()
    skip: set[int] = set()
    for name in ("function Import-MdrmSecretEnv", "function Push-MdrmCallerEnv", "function Restore-MdrmCallerEnv"):
        if name not in text:
            continue
        start = next(i for i, line in enumerate(lines) if line.startswith(name))
        end = next((i for i, line in enumerate(lines[start + 1 :], start + 1) if line.startswith("function ")), len(lines))
        skip.update(range(start, end))
    return skip


def test_mdorm_ortam_atamasi_finally_ile_kapanir():
    bulgu: list[str] = []
    for path in sorted(WIN.glob("*.ps1")):
        text = path.read_text(encoding="utf-8-sig")
        skip = _yardimci_satirlari(text)
        geri = "Restore-MdrmCallerEnv" in text and "finally" in text
        for index, line in enumerate(text.splitlines(), 1):
            if index - 1 in skip or line.strip().startswith("#"):
                continue
            if not _ATAMA.search(line):
                continue
            if "Push-MdrmCallerEnv" in line and geri:
                continue
            bulgu.append(f"{path.name}:{index}: {line.strip()}")
    assert bulgu == []
    ilk = (WIN / "Ilk-Yonetici.ps1").read_text(encoding="utf-8-sig")
    assert "-ChildEnvironment" in ilk
    assert "$env:MDORM_" not in ilk
    assert "MDORM_AUTH_LOCAL_LOOPBACK" in ilk


def test_pwsh_ilk_yonetici_oturumu_birakmaz(tmp_path: Path):
    found = shutil.which("pwsh")
    pwsh = found if found and os.access(found, os.X_OK) else "/home/ubuntu/.local/pwsh/pwsh"
    if not os.access(pwsh, os.X_OK):
        pytest.skip("pwsh yok. Betik çalıştırılmadı. Atlama geçti sayılmaz.")
    root = tmp_path / "kurulum"
    (root / "secrets").mkdir(parents=True)
    (root / ".venv" / "Scripts").mkdir(parents=True)
    (root / "secrets" / "mdorm-dev.env").write_text(
        "MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:gizli-degil@127.0.0.1:55572/mdorm_dev\n",
        encoding="utf-8",
    )
    (root / "install-manifest.json").write_text('{"port": 18872}\n', encoding="utf-8")
    tool = root / ".venv" / "Scripts" / "python.exe"
    side = tmp_path / "cocuk.txt"
    tool.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        f"open({str(side)!r}, 'w', encoding='utf-8').write(os.environ.get('MDORM_AUTH_LOCAL', ''))\n"
        "print('Veritabani baglantisi yok. Hesap yazilmadi. Parola basilmadi.')\n"
        "sys.exit(2)\n",
        encoding="utf-8",
    )
    tool.chmod(0o755)
    script = "\n".join(
        [
            '$ErrorActionPreference = "Stop"',
            'Remove-Item Env:MDORM_AUTH_LOCAL -ErrorAction SilentlyContinue',
            'Remove-Item Env:MDORM_DATABASE_URL -ErrorAction SilentlyContinue',
            '$env:MDORM_AUTH_LOCAL = "onceki"',
            f'$env:USERPROFILE = "{tmp_path}"',
            "try {",
            f'    & "{WIN / "Ilk-Yonetici.ps1"}" -InstallRoot "{root}" -Kullanici yonetici',
            '    throw "beklendiginden bitti"',
            "} catch {",
            '    if ([string]$_.Exception.Message -notmatch "Veritabani baglantisi yok") { throw }',
            "}",
            'if ($env:MDORM_AUTH_LOCAL -ne "onceki") { throw "auth kaldi" }',
            'if ($env:MDORM_DATABASE_URL) { throw "url kaldi" }',
            'Write-Output "ORTAM_OK"',
        ]
    )
    path = tmp_path / "ortam.ps1"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "ORTAM_OK" in done.stdout
    assert "gizli-degil" not in done.stdout
    assert side.read_text(encoding="utf-8").strip() == "1"


def _mdorm_ortami(pwsh: str, script: str, tmp: Path) -> str:
    path = tmp / "oturum.ps1"
    path.write_text(script, encoding="utf-8")
    done = subprocess.run([pwsh, "-NoProfile", "-File", str(path)], text=True, capture_output=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def test_pwsh_resmi_betikler_mdorm_ortamini_birakir(tmp_path: Path):
    found = shutil.which("pwsh")
    pwsh = found if found and os.access(found, os.X_OK) else "/home/ubuntu/.local/pwsh/pwsh"
    if not os.access(pwsh, os.X_OK):
        pytest.skip("pwsh yok. Betik çalıştırılmadı. Atlama geçti sayılmaz.")
    root = tmp_path / "kurulum"
    (root / "secrets").mkdir(parents=True)
    (root / "pgdata").mkdir()
    (root / "pgsql" / "bin").mkdir(parents=True)
    (root / "deploy" / "sql").mkdir(parents=True)
    (root / "backup").mkdir()
    (root / ".venv" / "Scripts").mkdir(parents=True)
    (root / "secrets" / "mdorm-dev.env").write_text(
        "MDORM_ALLOW_SYNTHETIC_OIDC=1\nMDORM_ENV=LEAK\nMDORM_HOST=192.0.2.9\n"
        "PGPORT=55572\nMDORM_DB_OWNER_PASSWORD=owner-degil\nMDORM_PG_SUPER_PASSWORD=super-degil\n"
        "MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:gizli-degil@127.0.0.1:55572/mdorm_dev\n",
        encoding="utf-8",
    )
    (root / "install-manifest.json").write_text('{"urun":"mdorm","ortam":"DEV","port":18872}\n', encoding="utf-8")
    (root / "deploy" / "sql" / "03_cluster_attest.sql").write_text("-- attest\n", encoding="utf-8")
    (root / "deploy" / "sql" / "02_grant_app.sql").write_text("-- grant\n", encoding="utf-8")
    for name in ("psql.exe", "pg_dump.exe", "pg_restore.exe"):
        tool = root / "pgsql" / "bin" / name
        tool.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        tool.chmod(0o755)
    py = root / ".venv" / "Scripts" / "python.exe"
    if py.exists() or py.is_symlink():
        py.unlink()
    py.symlink_to(sys.executable)
    key = tmp_path / "backup.key"
    key.write_bytes(b"k" * 32)
    key.chmod(0o600)
    calls = [
        f'& "{WIN / "Goc-MDORM.ps1"}" -Mod klon -Database mdorm_restore_a -RuntimeRoot "{root}" -PgRoot "{root}"',
        f'& "{WIN / "Yedek-Veritabani.ps1"}" -RuntimeRoot "{root}" -PgRoot "{root}" -Database mdorm_dev -AnahtarDosyasi "{key}"',
        f'& "{WIN / "GeriYukle-Kopya.ps1"}" -RuntimeRoot "{root}" -PgRoot "{root}" -BackupFile "{root / "backup" / "yok.dump.aes"}" -CopyName mdorm_restore_a -AnahtarDosyasi "{key}"',
        f'& "{WIN / "GeriAl-Yerinde.ps1"}" -YerindeGeriAl -RuntimeRoot "{root}" -PgRoot "{root}" -AnahtarDosyasi "{key}" -OnayMetni "yok"',
        f'& "{WIN / "Baslat-MDORM.ps1"}" -Port 18872 -Database mdorm_dev -RuntimeRoot "{root}" -PgRoot "{root}"',
        f'& "{WIN / "Ilk-Yonetici.ps1"}" -InstallRoot "{root}" -Kullanici yonetici',
        f'& "{WIN / "Yukselt-Canli.ps1"}" -YerindeYukselt -RuntimeRoot "{root}" -PgRoot "{root}" -WorkspaceRoot "{tmp_path}" -StagingRoot "{ROOT}" -BackupFile "{key}" -ProvaDosyasi "{tmp_path / "yok.json"}" -OnayMetni "yok" -AnahtarDosyasi "{key}"',
    ]
    for index, call in enumerate(calls):
        script = "\n".join(
            [
                '$ErrorActionPreference = "Continue"',
                '$env:MDORM_ALLOW_SYNTHETIC_OIDC = "SENTINEL"',
                '$env:MDORM_ENV = "SENTINEL"',
                '$env:MDORM_HOST = "SENTINEL"',
                '$env:PYTHONPATH = "SENTINEL_PATH"',
                '$env:PGBIN = "SENTINEL_BIN"',
                "function Snap {",
                "    $satir = @(Get-ChildItem Env:MDORM_* -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object { $_.Name + '=' + $_.Value })",
                '    foreach ($ad in @("PYTHONPATH", "PGBIN")) {',
                '        $oge = Get-Item -Path "Env:$ad" -ErrorAction SilentlyContinue',
                '        if ($oge) { $satir += ($oge.Name + "=" + $oge.Value) }',
                "    }",
                '    return ($satir -join "`n")',
                "}",
                "$once = (Snap)",
                "try { " + call + " } catch { }",
                "if ((Snap) -ne $once) { Write-Output 'ORTAM_FARK'; exit 2 }",
                'if ($env:MDORM_ENV -ne "SENTINEL") { Write-Output "ENV_KALDI"; exit 2 }',
                'Write-Output "BETIK_ORTAM_OK"',
            ]
        )
        run = tmp_path / f"run{index}"
        run.mkdir()
        out = _mdorm_ortami(pwsh, script, run)
        assert "BETIK_ORTAM_OK" in out, call
        assert "LEAK" not in out and "gizli-degil" not in out
