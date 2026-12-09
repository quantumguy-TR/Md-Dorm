"""0.1.94: bayat kaplama kökü ve 0.1.90 geri alma kapısı."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from mdorm.yerinde import plan_onceki_canli
from tests.powershell_host import write_ps1

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
RUNTIME = r"C:\Operator\MDORM-DEV"


def _pwsh() -> str:
    for path in (shutil.which("pwsh"), "/home/ubuntu/.local/pwsh/pwsh"):
        if path and os.access(path, os.X_OK):
            return path
    pytest.skip("pwsh yok. Yükseltme 0.1.94 çalıştırılmadı. Atlama geçti sayılmaz.")
    return ""


def test_betik_bayat_koku_goc_ve_sagliktan_once_tutar():
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "function Sync-MdrmKaplamaKok" in ortak
    assert yukselt.index("Sync-MdrmKaplamaKok") < yukselt.index("Yedek-Veritabani.ps1")
    assert yukselt.index("Kaplama denetimi dustu") < yukselt.index("GeriAl-Yerinde.ps1")
    assert "$updated.surum = $beklenenYeni" in yukselt
    assert "Beklenen sürüm:" in yukselt
    assert yukselt.index("$beklenenSurum = $oncekiSurum") < yukselt.index("Geri alinan surum ayaga kalkmadi")
    note = (ROOT / "docs" / "YUKSELTME-0.1.94.md").read_text(encoding="utf-8")
    assert "C:\\Operator\\MDORM-DEV" in note
    assert "Yukselt-Canli.ps1" in note
    assert "0.1.90" in note and "0.1.94" in note


def test_onceki_090_gec_saglik_ve_kaplama_kapisi():
    manifest = {
        "urun": "mdorm",
        "surum": "0.1.90.dev0",
        "kok": RUNTIME,
        "port": 8741,
        "veritabani": "mdorm_dev",
        "yerinde_yukseltme": True,
    }
    for _ in ("kaplama", "saglik", "goc"):
        karar = plan_onceki_canli({"manifest": manifest, "runtime_root": RUNTIME})
        assert karar["uygun"] is True and karar["surum"] == "0.1.90.dev0"


def test_bayat_kok_ve_kaplama_denetimi_090_ayakta(tmp_path: Path):
    pwsh = _pwsh()
    owner = os.environ.get("MDORM_MIGRATE_DATABASE_URL_OWNER") or ""
    if not owner:
        pytest.skip("Göç URL'si yok. Senaryo veritabanına yazılmadı. Atlama geçti sayılmaz.")
    config = Config(str(ROOT / "alembic.ini"))
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_DATABASE_URL_OWNER"] = owner
    server = None
    try:
        command.downgrade(config, "0026_butce_satir")
        engine = create_engine(owner)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0026_butce_satir"
        engine.dispose()
        runtime = tmp_path / "MDORM-DEV"
        (runtime / "mdorm").mkdir(parents=True)
        (runtime / "backup" / "0.1.3.dev0-20200101010101").mkdir(parents=True)
        (runtime / "install-manifest.json").write_text(
            json.dumps({"urun": "mdorm", "surum": "0.1.90.dev0", "kok": str(runtime), "port": 8741, "veritabani": "mdorm_dev"}) + "\n",
            encoding="utf-8",
        )
        (runtime / "mdorm" / "__init__.py").write_text('__version__ = "0.1.90.dev0"\n', encoding="utf-8")
        eski = runtime / "backup" / "0.1.3.dev0-20200101010101"
        (eski / "install-manifest.json").write_text('{"urun":"mdorm","surum":"0.1.3.dev0"}\n', encoding="utf-8")
        (eski / "mdorm").mkdir()
        (eski / "mdorm" / "__init__.py").write_text('__version__ = "0.1.3.dev0"\n', encoding="utf-8")
        (runtime / "backup" / "kaplama-kok.txt").write_text(str(eski) + "\n", encoding="utf-8")

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/v1/health":
                    self.send_response(404)
                    self.end_headers()
                    return
                body = b'{"durum":"hazir","surum":"0.1.90.dev0"}'
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        driver = tmp_path / "senaryo.ps1"
        write_ps1(
            driver,
            """
$ErrorActionPreference = 'Stop'
. $env:MDORM_ORTAK
Sync-MdrmKaplamaKok -RuntimeRoot $env:MDORM_RUNTIME
$kok = (Get-Content -LiteralPath (Join-Path $env:MDORM_RUNTIME 'backup\\kaplama-kok.txt') -Raw).Trim()
$eski = Join-Path $env:MDORM_RUNTIME 'backup\\0.1.3.dev0-20200101010101'
if ($kok -eq $eski) { throw 'bayat kok duruyor' }
$manifest = Get-Content -LiteralPath (Join-Path $kok 'install-manifest.json') -Raw | ConvertFrom-Json
if ([string]$manifest.surum -ne '0.1.90.dev0') { throw 'yedek surum 0.1.90 degil' }
$surum = (Get-Content -LiteralPath (Join-Path $env:MDORM_RUNTIME 'mdorm\\__init__.py') -Raw)
if ($surum -notmatch '0.1.90.dev0') { throw 'kurulum surumu degisti' }
try {
    $yanit = Invoke-WebRequest -Uri $env:MDORM_SAGLIK -UseBasicParsing -TimeoutSec 3
    if ($yanit.StatusCode -ne 200) { throw 'saglik degil' }
    $govde = $yanit.Content | ConvertFrom-Json
    if ([string]$govde.surum -ne '0.1.90.dev0') { throw 'saglik surumu degil' }
} catch {
    throw ('API ayakta degil: ' + $_.Exception.Message)
}
Write-Output 'SENARYO_090'
""",
        )
        env = os.environ.copy()
        env["MDORM_ORTAK"] = str(WIN / "Mdrm-Ortak.ps1")
        env["MDORM_RUNTIME"] = str(runtime)
        env["MDORM_SAGLIK"] = f"http://127.0.0.1:{port}/v1/health"
        done = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
        assert done.returncode == 0, done.stdout + done.stderr
        assert "SENARYO_090" in done.stdout
        assert "Bayat kaplama koku guncel kurulumdan yenilendi." in done.stdout
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0026_butce_satir"
        engine.dispose()
    finally:
        if server is not None:
            server.shutdown()
        os.environ["MDORM_DATABASE_URL_OWNER"] = owner
        command.upgrade(config, "head")
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
