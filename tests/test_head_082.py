"""Yerinde plan paket Alembic başını okur. Sabit revizyon head'den ayrılırsa düşer."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from mdorm.db import make_engine
from mdorm.yerinde import HEAD, ONAY_METNI, packaged_head

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
REV = __import__("re").compile(r"""["'](\d{4}_[A-Za-z0-9_]+)["']""")


def test_sabit_revizyon_head_ile_ayni():
    assert HEAD == packaged_head()
    bad: list[str] = []
    for path in (ROOT / "mdorm").rglob("*.py"):
        for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            for found in REV.findall(line):
                if found != HEAD:
                    bad.append(f"{path.relative_to(ROOT)}:{index}:{found}")
    assert bad == [], bad


def test_pytest_havuzu_baglanti_tutmaz():
    engine = make_engine("postgresql+psycopg://mdorm_app@127.0.0.1:1/mdorm_test")
    try:
        assert type(engine.pool).__name__ == "NullPool"
    finally:
        engine.dispose()


def _pwsh() -> str:
    import shutil

    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Yukselt planı çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def test_yukselt_plan_head_klonunu_kabul_eder(tmp_path: Path):
    from tests.env_gate import require_migrate_database

    pwsh = _pwsh()
    clone = require_migrate_database()
    env = os.environ.copy()
    env["MDORM_DATABASE_URL_OWNER"] = clone
    env.pop("MDORM_MIGRATION_MODE", None)
    env.pop("MDORM_MIGRATION_DATABASE", None)
    python = Path(__import__("sys").executable)
    upgraded = subprocess.run(
        [str(python), "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upgraded.returncode == 0, (upgraded.stderr or "")[-500:]
    probe = create_engine(clone)
    with probe.connect() as conn:
        seen = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    probe.dispose()
    assert seen == HEAD

    runtime = (tmp_path / "alan" / "kurulum").resolve()
    workspace = runtime.parent
    stage = ROOT
    (runtime / "pgdata").mkdir(parents=True)
    (runtime / "pgsql").mkdir()
    (runtime / "backup").mkdir()
    (runtime / "secrets").mkdir()
    py = runtime / ".venv" / "Scripts" / "python.exe"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\nexec " + str(python) + ' "$@"\n', encoding="utf-8")
    py.chmod(py.stat().st_mode | stat.S_IEXEC)
    (runtime / "install-manifest.json").write_text(
        json.dumps({"urun": "mdorm", "ortam": "DEV", "kok": str(runtime), "port": 18882, "surum": "0.1.82.dev0"}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (runtime / "secrets" / "mdorm-dev.env").write_text("PGPORT=5432\nMDORM_DATABASE_URL=postgresql://mdorm_app@127.0.0.1:5432/mdorm_dev\n", encoding="ascii")
    backup = runtime / "backup" / "db-20261117000000.dump.aes"
    backup.write_bytes(b"PGDMP-sentetik")
    digest = hashlib.sha256(backup.read_bytes()).hexdigest()
    key = runtime / "backup" / "anahtar.bin"
    key.write_bytes(b"k" * 32)
    prova = runtime / "backup" / "yerinde-prova.json"
    from mdorm.yerinde import paket_ozeti

    prova.write_text(
        json.dumps(
            {
                "yedek_sha256": digest,
                "yedek_adi": backup.name,
                "yedek_zamani": datetime.now(timezone.utc).isoformat(),
                "paket_sha256": paket_ozeti(ROOT),
                "veritabani": "mdorm_restore_h082",
                "alembic": seen,
                "goc": True,
                "bos_kapsam": {"lokasyon_sayisi": 0, "lokasyon_kodlari": [], "org_sayisi": 0, "org_kodlari": []},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    done = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Yukselt-Canli.ps1"),
            "-YerindeYukselt",
            "-Plan",
            "-IzoleProva",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(runtime),
            "-WorkspaceRoot",
            str(workspace),
            "-StagingRoot",
            str(stage),
            "-BackupFile",
            str(backup),
            "-ProvaDosyasi",
            str(prova),
            "-OnayMetni",
            ONAY_METNI,
            "-AnahtarDosyasi",
            str(key),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Yerinde plan" in done.stdout
    assert "Yazilmadi." in done.stdout
    assert "head göçünü göstermiyor" not in (done.stdout + done.stderr)
    assert "PYTHONDONTWRITEBYTECODE" in (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
