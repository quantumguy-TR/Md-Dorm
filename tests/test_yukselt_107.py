"""0.1.107: gerçek uygulama, ağ açık, kendinden imzalı HTTPS. Çıkış 0 ve çıkış 2."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from mdorm import __version__
from mdorm.overlay import pin_rel
from mdorm.yerinde import ONAY_METNI, packaged_head
from tests.test_geri_085 import LAB_PASSWORD, ROOT, WIN, _bos_port, _psql, _pwsh
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause

DINLEME = "127.0.0.2"


def _dinleme_hazir() -> None:
    sock = socket.socket()
    try:
        sock.bind((DINLEME, 0))
    except OSError:
        pytest.skip("127.0.0.2 geri döngü adresi yok. Host ağı değiştirilmedi.")
    finally:
        sock.close()


def _sertifika(hedef: Path) -> tuple[Path, Path]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, DINLEME)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    crt = hedef / "mdorm.crt"
    ozel = hedef / "mdorm.key"
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ozel.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    ozel.chmod(0o600)
    return crt, ozel


def _sarmal(yol: Path, gercek: Path) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text("#!/bin/sh\nexec " + json.dumps(str(gercek)) + ' "$@"\n', encoding="utf-8")
    yol.chmod(yol.stat().st_mode | stat.S_IEXEC)


def _py(yol: Path) -> None:
    yol.write_text(
        "#!/bin/sh\n"
        "while [ $# -gt 0 ]; do\n"
        '  case "$1" in\n'
        "    -3.12|-P) shift ;;\n"
        "    *) break ;;\n"
        "  esac\n"
        "done\n"
        "exec " + json.dumps(sys.executable) + ' "$@"\n',
        encoding="utf-8",
    )
    yol.chmod(yol.stat().st_mode | stat.S_IEXEC)


def _netstat(yol: Path) -> None:
    yol.write_text(
        "#!/usr/bin/env python3\n"
        "from pathlib import Path\n"
        "ports=set()\n"
        "for ad in ('tcp','tcp6'):\n"
        "    kaynak=Path('/proc/net')/ad\n"
        "    if not kaynak.is_file():\n"
        "        continue\n"
        "    for satir in kaynak.read_text().splitlines()[1:]:\n"
        "        parca=satir.split()\n"
        "        if len(parca)>3 and parca[3]=='0A':\n"
        "            ports.add(int(parca[1].rsplit(':',1)[1],16))\n"
        "for port in sorted(ports):\n"
        "    print(f'  TCP    0.0.0.0:{port}    0.0.0.0:0    LISTENING')\n",
        encoding="utf-8",
    )
    yol.chmod(yol.stat().st_mode | stat.S_IEXEC)


def _kopya(kaynak: Path, hedef: Path) -> None:
    def atla(_dizin: str, adlar: list[str]) -> set[str]:
        return {ad for ad in adlar if ad in {".git", ".venv", "var", "secrets", "__pycache__"}}

    shutil.copytree(kaynak, hedef, ignore=atla)


def _pin_yaz(kok: Path) -> None:
    from mdorm.overlay import iter_overlay_files

    satirlar = [f"{hashlib.sha256((kok / goreli).read_bytes()).hexdigest()}  {goreli}" for goreli in iter_overlay_files(kok)]
    (kok / pin_rel(__version__)).write_text("\n".join(satirlar) + "\n", encoding="ascii")


def _prova(yol: Path, yedek: Path, paket: Path) -> None:
    from mdorm.yerinde import paket_ozeti

    govde = {
        "yedek_sha256": hashlib.sha256(yedek.read_bytes()).hexdigest(),
        "yedek_adi": yedek.name,
        "yedek_zamani": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "paket_sha256": paket_ozeti(paket),
        "veritabani": "mdorm_restore_h107",
        "alembic": packaged_head(),
        "goc": True,
        "bos_kapsam": {"lokasyon_sayisi": 0, "lokasyon_kodlari": [], "org_sayisi": 0, "org_kodlari": []},
    }
    yol.write_text(json.dumps(govde, ensure_ascii=False) + "\n", encoding="utf-8")


def _calistir(pwsh: str, runtime: Path, pg: Path, alan: Path, paket: Path, yedek: Path, prova: Path, anahtar: Path, env: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Yukselt-Canli.ps1"),
            "-YerindeYukselt",
            "-IzoleProva",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(pg),
            "-WorkspaceRoot",
            str(alan),
            "-StagingRoot",
            str(paket),
            "-BackupFile",
            str(yedek),
            "-ProvaDosyasi",
            str(prova),
            "-OnayMetni",
            ONAY_METNI,
            "-AnahtarDosyasi",
            str(anahtar),
            "-SaglikZamanAsimiSaniye",
            "40",
        ],
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )


def _govde(port: int, crt: Path, bilet: str | None) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.load_verify_locations(crt)
    sock = socket.create_connection((DINLEME, port), timeout=3, source_address=(DINLEME, 0))
    tls = ctx.wrap_socket(sock, server_hostname=DINLEME)
    baslik = f"GET /v1/health HTTP/1.1\r\nHost: {DINLEME}\r\n"
    if bilet:
        baslik += f"X-MDORM-Yerel: {bilet}\r\n"
    baslik += "Connection: close\r\n\r\n"
    tls.sendall(baslik.encode())
    parca = b""
    while True:
        blok = tls.recv(4096)
        if not blok:
            break
        parca += blok
    tls.close()
    return parca.decode("utf-8", errors="replace")


def _sureci_kapat(runtime: Path, port: int) -> None:
    pid_dosya = runtime / "run" / "app.pid"
    if pid_dosya.is_file():
        try:
            os.kill(int(pid_dosya.read_text(encoding="ascii").strip()), 15)
        except (OSError, ValueError):
            pass
        pid_dosya.unlink(missing_ok=True)
    (runtime / "run" / "app.started").unlink(missing_ok=True)
    son = time.time() + 8
    while time.time() < son:
        sock = socket.socket()
        try:
            sock.bind((DINLEME, port))
            return
        except OSError:
            time.sleep(0.2)
        finally:
            sock.close()


def test_gercek_uygulama_cikis_0_ve_2(tmp_path: Path):
    pwsh = _pwsh()
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    _dinleme_hazir()
    port = _bos_port()
    app_port = _bos_port()
    while app_port in {80, 443, 800, 8000, 8741, 8800, 55432, port}:
        app_port = _bos_port()
    alan = tmp_path / "alan"
    runtime = alan / "kurulum"
    pg = alan / "pg"
    data = pg / "pgdata"
    paket = alan / "paket"
    runtime.mkdir(parents=True)
    (pg / "pgsql" / "bin").mkdir(parents=True)
    (pg / "secrets").mkdir()
    (runtime / "backup").mkdir(parents=True)
    (runtime / "run").mkdir()
    (runtime / "sir").mkdir()
    _kopya(ROOT, paket)
    _pin_yaz(paket)
    _sarmal(runtime / ".venv" / "Scripts" / "python.exe", Path(sys.executable))
    for ad in ("psql", "pg_dump", "pg_restore", "pg_ctl", "pg_isready"):
        _sarmal(pg / "pgsql" / "bin" / f"{ad}.exe", lab_tool(initdb, ad))
    araclari = tmp_path / "arac"
    araclari.mkdir()
    _netstat(araclari / "netstat.exe")
    _py(araclari / "py")
    crt, ozel = _sertifika(runtime / "sir")
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    pw.chmod(0o600)
    sock_clause, sock_dir = unix_socket_clause()
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, (init.stderr or "")[-300:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    quoted = quote(LAB_PASSWORD, safe="")
    owner = f"postgresql+psycopg://mdorm_owner:{quoted}@127.0.0.1:{port}/mdorm_dev"
    app = f"postgresql+psycopg://mdorm_app:{quoted}@127.0.0.1:{port}/mdorm_dev"
    secret = pg / "secrets" / "mdorm-dev.env"
    secret.write_text(
        "\n".join(
            [
                f"PGPORT={port}",
                f"MDORM_DATABASE_URL={app}",
                f"MDORM_DATABASE_URL_OWNER={owner}",
                f"MDORM_DB_APP_PASSWORD={LAB_PASSWORD}",
                f"MDORM_DB_OWNER_PASSWORD={LAB_PASSWORD}",
                f"MDORM_PG_SUPER_PASSWORD={LAB_PASSWORD}",
                "MDORM_ENV=DEV",
                "MDORM_EXTERNAL_LIVE_CALLS=0",
                "MDORM_ALLOW_SYNTHETIC_OIDC=0",
                "",
            ]
        ),
        encoding="ascii",
    )
    secret.chmod(0o600)
    anahtar = runtime / "backup" / "anahtar.bin"
    anahtar.write_bytes(b"k" * 32)
    anahtar.chmod(0o600)
    manifest = {
        "urun": "mdorm",
        "ortam": "DEV",
        "surum": __version__,
        "kok": str(runtime),
        "port": app_port,
        "veritabani": "mdorm_dev",
        "yerinde_yukseltme": True,
        "yerinde_onay": ONAY_METNI,
        "yerinde_prova_sha": "0" * 64,
        "ag": {
            "acik": True,
            "https": True,
            "dinleme": DINLEME,
            "izinli_ag": ["127.0.0.0/8"],
            "kimlik": "mdm",
            "program": str(runtime / ".venv" / "Scripts" / "python.exe"),
            "sifir_ag": False,
            "sertifika": str(crt),
            "anahtar": str(ozel),
        },
    }
    (runtime / "install-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
    log = tmp_path / "pg.log"
    try:
        assert start_postgres(pg_ctl, data, log).returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        env = os.environ.copy()
        env["PGPASSWORD"] = LAB_PASSWORD
        env["PATH"] = str(araclari) + os.pathsep + env.get("PATH", "")
        env["PYTHONPATH"] = str(ROOT)
        env["MDORM_TEST_DINLEME"] = "1"
        env["MDORM_ENV"] = "TEST"
        dump = tmp_path / "onceki.dump"
        dumped = subprocess.run(
            [str(lab_tool(initdb, "pg_dump")), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-Fc", "-f", str(dump)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert dumped.returncode == 0, (dumped.stderr or "")[-300:]
        from mdorm.backupcrypto import encrypt_file

        yedek = runtime / "backup" / "db-prova.dump.aes"
        encrypt_file(dump, yedek, b"k" * 32)
        dump.unlink()
        prova = runtime / "backup" / "yerinde-prova.json"
        _prova(prova, yedek, paket)
        manifest["yerinde_prova_sha"] = hashlib.sha256(yedek.read_bytes()).hexdigest()
        (runtime / "install-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
        tamam = _calistir(pwsh, runtime, pg, alan, paket, yedek, prova, anahtar, env)
        assert tamam.returncode == 0, (tamam.stdout + tamam.stderr)[-2500:]
        assert "Yerinde yükseltme tamam" in tamam.stdout
        assert "BP-CLM 443=" in tamam.stdout and "8000" not in tamam.stdout
        acik = _govde(app_port, crt, None)
        assert "surum" not in acik.split("\r\n\r\n", 1)[-1]
        bilet = (runtime / "sir" / "saglik.bilet").read_text(encoding="ascii").strip()
        assert __version__ in _govde(app_port, crt, bilet)
        _sureci_kapat(runtime, app_port)
        kirik = alan / "paket-kirik"
        _kopya(paket, kirik)
        cli = kirik / "mdorm" / "cli.py"
        govde = cli.read_text(encoding="utf-8")
        cli.write_text(govde.replace("def _serve() -> int:\n", "def _serve() -> int:\n    raise SystemExit(2)\n", 1), encoding="utf-8")
        _pin_yaz(kirik)
        _prova(prova, yedek, kirik)
        (runtime / "install-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
        geri = _calistir(pwsh, runtime, pg, alan, kirik, yedek, prova, anahtar, env)
        geri_metin = geri.stdout + "\n" + geri.stderr
        ilgili = "\n".join(
            satir
            for satir in geri_metin.splitlines()
            if satir.strip() and "NOTICE" not in satir and "authlib" not in satir and "DeprecationWarning" not in satir and not satir.startswith("  ")
        )
        assert geri.returncode == 2, ilgili[-2000:]
        assert "Geri alma ESIT" in geri.stdout
        assert "surum" not in _govde(app_port, crt, None).split("\r\n\r\n", 1)[-1]
        assert __version__ in _govde(app_port, crt, bilet)
        assert "raise SystemExit(2)" not in (runtime / "mdorm" / "cli.py").read_text(encoding="utf-8")
    finally:
        _sureci_kapat(runtime, app_port)
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
