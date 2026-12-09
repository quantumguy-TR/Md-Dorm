"""0.1.95: yükseltme çıkış kodu ve taze prova komutu."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mdorm.yerinde import prova_uygun, yukselt_cikis_kodu

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def _pwsh() -> str:
    import shutil

    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Yükseltme 0.1.95 çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def test_dort_hata_senaryosu_cikis_kodu():
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert 'Write-Output "Geri alma ESIT"\n            exit 2' in yukselt
    assert "exit 3" in yukselt
    assert 'Write-Output "Geri alma ESIT"\n            exit 0' not in yukselt
    note = (ROOT / "docs" / "YUKSELTME-0.1.95.md").read_text(encoding="utf-8")
    assert "Çıkış 0" in note and "Çıkış 2" in note and "Çıkış 3" in note
    assert "db-20261117040042" not in note
    for faz in ("kaplama", "goc", "baslat", "saglik"):
        ayakta = yukselt_cikis_kodu(faz, "ESIT", True)
        kaldi = yukselt_cikis_kodu(faz, "KALDI", False)
        assert ayakta["cikis"] == 2, faz
        assert kaldi["cikis"] == 3, faz
    assert yukselt_cikis_kodu("port", "", False)["cikis"] == 1


def test_tamamla_tek_basina_prova_yazamaz(tmp_path: Path):
    pwsh = _pwsh()
    runtime = (tmp_path / "alan" / "kurulum").resolve()
    workspace = runtime.parent
    stage = (workspace / "paket").resolve()
    (runtime / "pgdata").mkdir(parents=True)
    (runtime / "pgsql").mkdir()
    (runtime / "backup").mkdir()
    (runtime / "secrets").mkdir()
    stage.mkdir()
    python = Path(__import__("sys").executable)
    py = runtime / ".venv" / "Scripts" / "python.exe"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\nexec " + str(python) + ' "$@"\n', encoding="utf-8")
    py.chmod(py.stat().st_mode | stat.S_IEXEC)
    (runtime / "install-manifest.json").write_text(
        json.dumps(
            {"urun": "mdorm", "ortam": "DEV", "kok": str(runtime), "port": 18895, "surum": "0.1.90.dev0"},
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    (runtime / "secrets" / "mdorm-dev.env").write_text(
        "PGPORT=5432\nMDORM_DATABASE_URL=postgresql://mdorm_app@127.0.0.1:5432/mdorm_dev\n",
        encoding="ascii",
    )
    backup = runtime / "backup" / "db-taze-095.dump.aes"
    backup.write_bytes(b"PGDMP-sentetik-095")
    digest = hashlib.sha256(backup.read_bytes()).hexdigest()
    prova = runtime / "backup" / "yerinde-prova.json"
    prova.write_text(
        json.dumps({"bos_kapsam": {"lokasyon_sayisi": 0, "lokasyon_kodlari": [], "org_sayisi": 0, "org_kodlari": []}}) + "\n",
        encoding="utf-8",
    )
    key = runtime / "backup" / "anahtar.bin"
    key.write_bytes(b"k" * 32)
    done = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Prova-Yerinde.ps1"),
            "-Tamamla",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(runtime),
            "-BackupFile",
            str(backup),
            "-CopyName",
            "mdorm_restore_095",
            "-AnahtarDosyasi",
            str(key),
            "-ProvaDosyasi",
            str(prova),
        ],
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    assert done.returncode != 0, done.stdout + done.stderr
    assert "kopya ve göç olmadan" in (done.stdout + done.stderr)
    assert prova_uygun(json.loads(prova.read_text(encoding="utf-8")), digest, datetime.now(timezone.utc).isoformat())["uygun"] is False
    eski = backup.stat().st_mtime - 90000
    os.utime(backup, (eski, eski))
    reddedildi = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Prova-Yerinde.ps1"),
            "-Uygula",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(runtime),
            "-BackupFile",
            str(backup),
            "-CopyName",
            "mdorm_restore_095",
            "-AnahtarDosyasi",
            str(key),
            "-ProvaDosyasi",
            str(prova),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert reddedildi.returncode != 0
    assert "24 saat" in (reddedildi.stdout + reddedildi.stderr)
    goc = (WIN / "Goc-MDORM.ps1").read_text(encoding="utf-8-sig")
    assert "-c" in goc and "$alembicKok" in goc and "KodKoku" in goc
    for ad in ("Prova-Yerinde.ps1", "Yukselt-Canli.ps1"):
        assert (WIN / ad).read_bytes().startswith(b"\xef\xbb\xbf")
    assert "Surum $oncekiSurum" in (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
