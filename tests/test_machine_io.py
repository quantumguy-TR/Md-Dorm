"""cp1252 standart çıktıda Türkçe JSON makine arayüzü."""

import json
import os
import subprocess
import sys
from pathlib import Path

from mdorm.overlay import backup_folder_name, plan_overlay_file, read_installed_version
from mdorm.pg_artifact import EDB_PG16_SHA256

ROOT = Path(__file__).resolve().parents[1]


def _run(module: str, args: list[str], payload: dict | None, env_encoding: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["PYTHONIOENCODING"] = env_encoding
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        input=None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        capture_output=True,
        env=env,
        check=False,
    )


def test_cp1252_bootstrap_turkce_json_tuketici():
    facts = {
        "incoming_exists": True,
        "incoming_is_directory": True,
        "incoming_reparse": False,
        "zip_exists": True,
        "zip_sha256": EDB_PG16_SHA256,
        "official_sha256": EDB_PG16_SHA256,
        "pgdata_exists": False,
        "secrets_exists": True,
        "pgsql_exists": False,
        "unpack_exists": False,
        "unpack_entries": [r"pgsql\Şırnak İlçe\initdb.exe"],
        "allow_download": False,
        "archive_supplied": False,
    }
    completed = _run("mdorm.pg_bootstrap", ["plan"], facts, "cp1252")
    assert completed.returncode == 2
    decoded = completed.stdout.decode("ascii")
    report = json.loads(decoded)
    assert report["kod"] == "SIR_VAR"
    assert "ı" in report["mesaj"]
    assert "Şırnak" in json.dumps(facts, ensure_ascii=False)


def test_cp1252_politika_turkce_yol():
    completed = _run(
        "mdorm.install_policy",
        [
            "--workspace",
            r"C:\Operator\Şırnak Kullanıcı",
            "--staging",
            r"C:\Operator\Şırnak Kullanıcı\MDORM-0.1.3-dev",
            "--install-root",
            r"C:\Operator\Şırnak Kullanıcı\MDORM-DEV",
            "--port",
            "8741",
            "--explicit",
            "true",
            "--listening",
            "",
        ],
        None,
        "cp1252",
    )
    assert completed.returncode == 2
    report = json.loads(completed.stdout.decode("ascii"))
    assert report["uygun"] is False
    assert "ş" in report["mesaj"] or "ı" in report["mesaj"] or "Ç" in report["mesaj"]


def test_yedek_adi_ilk_yedegi_ezmez_ve_durum_korunur(tmp_path: Path):
    init = tmp_path / "mdorm" / "__init__.py"
    init.parent.mkdir()
    init.write_text('__version__ = "0.1.2.dev0"\n', encoding="utf-8")
    assert read_installed_version(tmp_path) == "0.1.2.dev0"
    name = backup_folder_name("0.1.2.dev0", "20261108090000")
    assert name == "backup/0.1.2.dev0-20261108090000"
    assert name != "backup/0.1.1-20261108004200"
    assert plan_overlay_file("secrets/mdorm-dev.env")["uygun"] is False
    assert plan_overlay_file("incoming/postgresql-16.15-5-windows-x64-binaries.zip")["uygun"] is False
    assert plan_overlay_file(".venv/Scripts/python.exe")["uygun"] is False
    assert plan_overlay_file("backup/0.1.1-20261108004200/mdorm/__init__.py")["uygun"] is False
    assert plan_overlay_file("mdorm/pg_bootstrap.py")["uygun"] is True
