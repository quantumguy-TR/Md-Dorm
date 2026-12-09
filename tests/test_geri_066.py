"""0.1.66 geri alma anahtarı, bağlı yedek yolu ve zaman aşımı."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from mdorm.backupcrypto import BAGIMLILIK, bagimlilik_metni, encrypt_file, sha_karsilastir, yedek_kimligi
from mdorm.gerial import uygula, yerinde_geri
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
LAB_PASSWORD = "lab-not-a-production-secret"


def _ps1(*names: str) -> str:
    return "\n".join((WIN / name).read_text(encoding="utf-8-sig") for name in names)


def test_anahtar_ve_yedek_yolu_bagli():
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    yedek = (WIN / "Yedek-Veritabani.ps1").read_text(encoding="utf-8-sig")
    geri = (WIN / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8-sig")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    guncelle = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    betikler = "\n".join(path.read_text(encoding="utf-8-sig") for path in WIN.glob("*.ps1"))
    assert "LastWriteTime" not in betikler
    assert "db-*.dump.aes" not in betikler
    assert "Sort-Object Name -Descending" not in geri
    assert "-AnahtarDosyasi \"\"" not in yukselt
    assert "-AnahtarDosyasi $anahtarYol" in yukselt
    assert "Read-MdrmKeyBytes -Path $anahtarYol" in geri
    assert "Örtük yol seçilmedi" in yukselt and "Örtük yol seçilmedi" in geri
    assert "SonucDosyasi" in yedek and "SonucDosyasi" in yukselt
    ilk = yukselt.index("KALDI. Yedek SHA uyuşmuyor. Yükseltme başlamadı.")
    ikinci = yukselt.index("KALDI. Yedek SHA uyuşmuyor. Geri alma başlatılmadı.")
    assert ilk < yukselt.index("-Dogrula") < ikinci < yukselt.index("GeriAl-Yerinde.ps1")
    assert "Get-MdrmInstallPython" in ortak and "PYTHONNOUSERSITE" in ortak
    assert "Bagimlilik yok: cryptography" in ortak
    assert "ZamanAsimiSaniye" in geri
    assert "Örtük yol seçilmedi" in yedek
    geri_yukle = (WIN / "GeriYukle-Kopya.ps1").read_text(encoding="utf-8-sig")
    assert "Örtük yol seçilmedi" in geri_yukle
    assert "Write-MdrmAtomicText" in yedek
    assert "Kaplama geri alındı. Veritabanı tamamlanmadı." in geri
    assert "-Kurtar" in geri
    assert "Read-Host" not in geri and "Read-Host" not in yukselt
    assert "kaplama-kok.txt" in geri and "kaplama-kok.txt" in guncelle
    assert "py -3.12" not in yedek and "py -3.12" not in yukselt and "py -3.12" not in geri
    note = (ROOT / "docs" / "YUKSELTME-0.1.66.md").read_text(encoding="utf-8")
    assert "LastWriteTime" not in note
    assert "SonucDosyasi" in note
    assert "KALDI. Yedek SHA uyuşmuyor" in note
    assert "pytest tests" in note
    assert "Atlama geçti sayılmaz" in note


def test_sha_uyusmazligi_kaldi_ve_bagimlilik_metni():
    govde = b"yedek-govdesi"
    kimlik = yedek_kimligi(r"C:\kurulum\backup\db-1.dump.aes", govde)
    assert kimlik["sha256"] == sha_karsilastir(govde, kimlik["sha256"])["sha256"]
    assert sha_karsilastir(govde, "ab" * 32)["sonuc"] == "KALDI"
    assert "SHA" in sha_karsilastir(b"x", "ab" * 32)["mesaj"]

    def _yok(*_args, **_kwargs):
        raise ImportError("yok")

    assert bagimlilik_metni(_yok) == BAGIMLILIK
    assert bagimlilik_metni() is None


def test_cryptography_cli_acik_yol(tmp_path: Path):
    key = os.urandom(32)
    source = tmp_path / "a.dump"
    secret = tmp_path / "a.dump.aes"
    source.write_bytes(b"metin")
    encrypt_file(source, secret, key)
    env = os.environ.copy()
    env.pop("MDORM_BACKUP_KEY", None)
    done = subprocess.run(
        [sys.executable, "-m", "mdorm.backupcrypto", "dogrula", str(secret)],
        input=key,
        capture_output=True,
        env=env,
        check=False,
    )
    assert done.returncode == 0
    assert done.stdout == b"ACILDI"
    assert b"Bagimlilik yok" not in done.stderr
    assert key not in done.stdout + done.stderr


def test_pg_restore_zaman_asimi_kaldi(tmp_path: Path, monkeypatch):
    dump = tmp_path / "a.dump"
    dump.write_bytes(b"x")

    def _boom(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd="pg_restore", timeout=1)

    monkeypatch.setattr("mdorm.gerial.subprocess.run", _boom)
    result = yerinde_geri(
        psql=r"C:\MDORM-DEV\pgsql\bin\psql.exe",
        pg_restore=r"C:\MDORM-DEV\pgsql\bin\pg_restore.exe",
        dump_path=dump,
        database="mdorm_geri_lab66",
        host="127.0.0.1",
        port=1,
        super_user="mdorm_bootstrap",
        owner_user="mdorm_owner",
        super_env={},
        owner_env={},
    )
    assert result["sonuc"] == "KALDI"
    assert result["kod"] == "ZAMAN"
    assert "Zaman aşımı" in result["mesaj"]
    assert "Stdin" in result["mesaj"]


def _bos_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _psql(psql: str, port: int, user: str, database: str, sql: str) -> None:
    env = os.environ.copy()
    env["PGPASSWORD"] = LAB_PASSWORD
    done = subprocess.run(
        [psql, "-h", "127.0.0.1", "-p", str(port), "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-c", sql],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout or "psql")[:240])


def test_farkli_anahtar_goc_sonrasi_otomatik_gerial_esit(tmp_path, monkeypatch):
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    assert "-AnahtarDosyasi $anahtarYol" in yukselt
    assert "-AnahtarDosyasi \"\"" not in yukselt
    name = "mdorm_geri_lab66"
    port = _bos_port()
    data = tmp_path / "pgdata"
    dump = tmp_path / "geri.dump"
    secret = tmp_path / "geri.dump.aes"
    sock_clause, sock_dir = unix_socket_clause()
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, init.stderr[-400:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    pg_dump = str(lab_tool(initdb, "pg_dump"))
    pg_restore = str(lab_tool(initdb, "pg_restore"))
    log = tmp_path / "pg.log"
    key_b = os.urandom(32)
    key_a = os.urandom(32)
    assert key_a != key_b
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE DATABASE {name} OWNER mdorm_owner")
        _psql(psql, port, "mdorm_owner", name, "CREATE TABLE public.ornek (id int); INSERT INTO public.ornek VALUES (1)")
        env = os.environ.copy()
        env["PGPASSWORD"] = LAB_PASSWORD
        dumped = subprocess.run(
            [pg_dump, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", name, "-Fc", "-f", str(dump)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert dumped.returncode == 0, dumped.stderr[-240:]
        encrypt_file(dump, secret, key_b)
        dump.unlink()
        _psql(psql, port, "mdorm_owner", name, "INSERT INTO public.ornek VALUES (2)")
        monkeypatch.setenv("MDORM_PG_SUPER_PASSWORD", LAB_PASSWORD)
        monkeypatch.setenv("MDORM_DB_OWNER_PASSWORD", LAB_PASSWORD)
        monkeypatch.delenv("MDORM_BACKUP_KEY", raising=False)
        facts = {
            "database": name,
            "host": "127.0.0.1",
            "port": port,
            "psql": psql,
            "pg_restore": pg_restore,
            "super_user": "mdorm_bootstrap",
            "owner_user": "mdorm_owner",
            "backup_dir": str(tmp_path),
            "dump_aes": str(secret),
        }
        yanlis = uygula(facts, key=key_a)
        assert yanlis["sonuc"] == "KALDI"
        dogru = uygula(facts, key=key_b)
        assert dogru["sonuc"] == "ESIT", dogru
        say = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", name, "-At", "-c", "SELECT count(*) FROM public.ornek"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert say.stdout.strip() == "1"
        assert key_b.hex().encode() not in str(dogru).encode()
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
