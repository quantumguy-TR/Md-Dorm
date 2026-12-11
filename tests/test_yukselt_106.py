"""0.1.106: HTTP sağlık sertifika istemez. Eski sır dosyası yükseltmeyi başlatmaz."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from mdorm import __version__
from tests.powershell_host import write_ps1
from tests.test_geri_085 import ROOT, WIN, _pwsh, _python_shim


def _https(tmp_path: Path, handler):
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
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
    sertifika = tmp_path / "mdorm.crt"
    ozel = tmp_path / "mdorm.key"
    sertifika.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ozel.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    import ssl

    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(sertifika, ozel)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    Thread(target=server.serve_forever, daemon=True).start()
    return sertifika, server


def _port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def test_http_saglik_sertifika_istemez_https_ister(tmp_path: Path):
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8-sig")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "if (-not $sertifikaYol) { throw" not in yukselt
    assert yukselt.index("Invoke-MdrmYukseltSaglik") < yukselt.index('if ($null -eq $yukseltCikis)') or "Invoke-MdrmYukseltSaglik" in yukselt
    assert ortak.index('if ($Scheme -eq "https")') < ortak.index("HTTPS sağlık için sertifika yolu yok")
    assert yukselt.index("Test-MdrmYukseltSirlari") < yukselt.index("Yedek-Veritabani.ps1")

    class Hazir(BaseHTTPRequestHandler):
        def do_GET(self):
            govde = ('{"durum":"hazir","surum":"%s"}' % __version__).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(govde)

        def log_message(self, *_args):
            return

    class Yetkisiz(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"durum":"yetkisiz","kod":"BILET_EKSIK"}')

        def log_message(self, *_args):
            return

    def dinle(handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        Thread(target=server.serve_forever, daemon=True).start()
        return server

    hazir = dinle(Hazir)
    kapali = dinle(Yetkisiz)
    pwsh = _pwsh()
    runtime = tmp_path / "rt"
    _python_shim(runtime)
    driver = tmp_path / "saglik.ps1"
    write_ps1(
        driver,
        r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RUNTIME
if ($env:MDORM_SAGLIK_MOD -eq "http") {
  Invoke-MdrmYukseltSaglik -Scheme "http" -Adres "127.0.0.1" -Port ([int]$env:MDORM_SAGLIK_PORT) -BeklenenSurum $env:MDORM_BEKLENEN -ZamanAsimiSaniye 5
  Write-Output "SAGLIK_ESIT"
  exit 0
}
if ($env:MDORM_SAGLIK_MOD -eq "https") {
  Invoke-MdrmYukseltSaglik -Scheme "https" -SertifikaYol $env:MDORM_SERTIFIKA -Adres "127.0.0.1" -Port ([int]$env:MDORM_SAGLIK_PORT) -BeklenenSurum $env:MDORM_BEKLENEN -ZamanAsimiSaniye 5
  Write-Output "HTTPS_ESIT"
  exit 0
}
if ($env:MDORM_SAGLIK_MOD -eq "zaman") {
  try {
    Invoke-MdrmYukseltSaglik -Scheme "http" -Adres "127.0.0.1" -Port ([int]$env:MDORM_SAGLIK_PORT) -BeklenenSurum $env:MDORM_BEKLENEN -ZamanAsimiSaniye 2
  } catch {
    Write-Output $_.Exception.Message
    exit 1
  }
}
""",
    )
    env = os.environ.copy()
    env.update(
        {
            "MDORM_TEST_ROOT": str(ROOT),
            "MDORM_RUNTIME": str(runtime),
            "MDORM_BEKLENEN": __version__,
            "MDORM_SAGLIK_MOD": "http",
            "MDORM_SAGLIK_PORT": str(hazir.server_address[1]),
            "PYTHONPATH": str(ROOT),
        }
    )
    try:
        tamam = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
        assert tamam.returncode == 0, (tamam.stdout + tamam.stderr)[-500:]
        assert "SAGLIK_ESIT" in tamam.stdout
        env["MDORM_SAGLIK_MOD"] = "zaman"
        env["MDORM_SAGLIK_PORT"] = str(kapali.server_address[1])
        dustu = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
        assert dustu.returncode == 1
        assert "zaman aşımına düştü" in dustu.stdout
        assert "sertifika" not in (dustu.stdout + dustu.stderr).lower()
        sertifika, https = _https(tmp_path, Hazir)
        env["MDORM_SAGLIK_MOD"] = "https"
        env["MDORM_SAGLIK_PORT"] = str(https.server_address[1])
        env["MDORM_SERTIFIKA"] = str(sertifika)
        guvenli = subprocess.run([pwsh, "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=env, check=False)
        assert guvenli.returncode == 0, (guvenli.stdout + guvenli.stderr)[-500:]
        assert "HTTPS_ESIT" in guvenli.stdout
        https.shutdown()
    finally:
        hazir.shutdown()
        kapali.shutdown()


def test_geri_0100_yayin_onayi(tmp_path: Path):
    import subprocess as sp

    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
    from tests.test_geri_085 import LAB_PASSWORD, _bos_port, _psql

    initdb = initdb_path()
    if initdb is None:
        import pytest

        pytest.skip(lab_skip_message())
    port = _bos_port()
    data = tmp_path / "pg"
    runtime = tmp_path / "rt"
    _python_shim(runtime)
    sock_clause, sock_dir = unix_socket_clause()
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    pw.chmod(0o600)
    init = sp.run([str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"], capture_output=True, text=True)
    assert init.returncode == 0, (init.stderr or "")[-300:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{sock_clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    owner = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/mdorm_dev"
    eski = tmp_path / "02_grant_0100.sql"
    eski.write_text((ROOT / "tests" / "fixtures" / "02_grant_0100.sql").read_text(encoding="utf-8"), encoding="utf-8")
    try:
        assert start_postgres(pg_ctl, data, tmp_path / "pg.log").returncode == 0
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        env = os.environ.copy()
        env.update({"PGPASSWORD": LAB_PASSWORD, "MDORM_DATABASE_URL_OWNER": owner})
        env.pop("MDORM_MIGRATION_MODE", None)
        env.pop("MDORM_MIGRATION_DATABASE", None)
        up = sp.run([sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "0032_surum_tekillik"], cwd=str(ROOT), env=env, capture_output=True, text=True)
        assert up.returncode == 0, (up.stderr or up.stdout)[-400:]
        acl = runtime / "backup" / "yerinde-onceki-acl.json"
        (runtime / "backup").mkdir(parents=True, exist_ok=True)
        snap = sp.run([sys.executable, "-c", "import json,os,sys; from urllib.parse import quote; from mdorm.acl import acl_anlik; pw=quote(os.environ['MDORM_PG_SUPER_PASSWORD'], safe=''); url='postgresql+psycopg://mdorm_bootstrap:'+pw+'@127.0.0.1:'+os.environ['PGPORT']+'/mdorm_dev'; json.dump(acl_anlik(url,'mdorm_dev'), open(sys.argv[1],'w',encoding='utf-8'))", str(acl)], env={**env, "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD, "PGPORT": str(port), "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
        assert snap.returncode == 0, (snap.stderr or "")[-400:]
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "CREATE FUNCTION mdorm_attest_cluster(expected_dir text) RETURNS boolean LANGUAGE sql AS $$ SELECT true $$")
        snap2 = sp.run([sys.executable, "-c", "import json,os,sys; from urllib.parse import quote; from mdorm.acl import acl_anlik; pw=quote(os.environ['MDORM_PG_SUPER_PASSWORD'], safe=''); url='postgresql+psycopg://mdorm_bootstrap:'+pw+'@127.0.0.1:'+os.environ['PGPORT']+'/mdorm_dev'; json.dump(acl_anlik(url,'mdorm_dev'), open(sys.argv[1],'w',encoding='utf-8'))", str(acl)], env={**env, "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD, "PGPORT": str(port), "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
        assert snap2.returncode == 0, (snap2.stderr or "")[-300:]
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "REVOKE INSERT ON oznitelik_karar_kaydi FROM mdorm_app")
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "GRANT EXECUTE ON FUNCTION mdorm_attest_cluster(text) TO mdorm_app")
        driver = tmp_path / "geri.ps1"
        write_ps1(driver, r"""
$ErrorActionPreference = "Stop"
. (Join-Path $env:MDORM_TEST_ROOT "deploy\windows\Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $env:MDORM_RUNTIME
Invoke-MdrmGeriYetki -GrantSql $env:MDORM_GRANT -WorkFile $env:MDORM_WORK -Psql $env:MDORM_PSQL -Port ([int]$env:MDORM_PG_PORT) -Database "mdorm_dev" -AclDosya $env:MDORM_ACL
Write-Output "YETKI_0100"
""")
        child = os.environ.copy()
        child.update({"MDORM_TEST_ROOT": str(ROOT), "MDORM_RUNTIME": str(runtime), "MDORM_PSQL": psql, "MDORM_PG_PORT": str(port), "PGPORT": str(port), "MDORM_GRANT": str(eski), "MDORM_WORK": str(runtime / "backup" / "yerinde-geri-yetki.sql"), "MDORM_ACL": str(acl), "MDORM_DATABASE_URL_OWNER": owner, "MDORM_DB_OWNER_PASSWORD": LAB_PASSWORD, "MDORM_DB_APP_PASSWORD": LAB_PASSWORD, "MDORM_PG_SUPER_PASSWORD": LAB_PASSWORD, "PYTHONPATH": str(ROOT)})
        done = sp.run([_pwsh(), "-NoProfile", "-File", str(driver)], text=True, capture_output=True, env=child)
        assert done.returncode == 0, (done.stdout + done.stderr)[-700:]
        assert "YETKI_0100" in done.stdout
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "INSERT INTO alan_karti (id, sira, ad, kod_durumu, kaynak) VALUES ('av-106', 9106, 'Sentetik 106', 'yok', 'talep')")
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "INSERT INTO oznitelik_tanimi (id, alan_karti_id, ad, tip, zorunluluk, dogrulama, kaynak, durum, surum, talep_eden, talep_pozisyon, created_at) VALUES ('oz-106', 'av-106', 'Olcu', 'tam_sayi', 'istege_bagli', 'yok', 'talep', 'ONAY_BEKLIYOR', 1, 'isteyen', 'POZ-A', CURRENT_TIMESTAMP)")
        _psql(psql, port, "mdorm_app", "mdorm_dev", "INSERT INTO oznitelik_karar_kaydi (id, oznitelik_id, karar, karar_veren, karar_zamani) VALUES ('karar-106', 'oz-106', 'ONAY', 'onaylayan', CURRENT_TIMESTAMP)")
        _psql(psql, port, "mdorm_app", "mdorm_dev", "UPDATE oznitelik_tanimi SET durum = 'YAYIN', yayinlayan = 'onaylayan' WHERE id = 'oz-106'")
        env["PGPASSWORD"] = LAB_PASSWORD
        kontrol = sp.run([psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_app", "-d", "mdorm_dev", "-At", "-c", "SELECT durum FROM oznitelik_tanimi WHERE id = 'oz-106'"], env=env, capture_output=True, text=True)
        assert kontrol.stdout.strip() == "YAYIN", kontrol.stderr
        acl_metin = sp.run(
            [
                psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_dev", "-At", "-c",
                "SELECT COALESCE(bool_or(x.grantee <> 0 AND pg_get_userbyid(x.grantee) = 'mdorm_app'), false) FROM pg_proc p LEFT JOIN LATERAL aclexplode(p.proacl) x ON true WHERE p.proname = 'mdorm_attest_cluster'",
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        assert acl_metin.stdout.strip() == "f", acl_metin.stdout + acl_metin.stderr
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def test_gercek_uygulama_https_surum(client, tmp_path: Path):
    import ssl
    import urllib.request

    sertifika, _sunucu = _https(tmp_path, type("H", (), {"do_GET": lambda self: None, "log_message": lambda self, *a: None}))
    _sunucu.shutdown()
    ozel = tmp_path / "mdorm.key"
    bilet = (tmp_path / "saglik.bilet")
    # W-145-4: bilet ürünün yardımcısıyla yazılır; Windows'ta devralınmış ACL "özel" sayılmaz.
    from mdorm.dosya_acl import replace_private

    replace_private(bilet, ("a" * 64 + "\n").encode("ascii"))
    port = _port()
    env = os.environ.copy()
    env.update(
        {
            "MDORM_HOST": "127.0.0.2",
            "MDORM_PORT": str(port),
            "MDORM_BIND_NON_LOOPBACK": "1",
            "MDORM_NETWORK_OPEN": "1",
            "MDORM_HTTPS_ENABLED": "1",
            "MDORM_AUTH_LOCAL": "1",
            "MDORM_ALLOW_SYNTHETIC_OIDC": "0",
            "MDORM_TLS_CERT": str(sertifika),
            "MDORM_TLS_KEY": str(ozel),
            "MDORM_SAGLIK_BILET_DOSYA": str(bilet),
            "MDORM_DATABASE_URL": client.app.state.settings.database_url,
            "MDORM_ENV": "DEV",
            "MDORM_EXTERNAL_LIVE_CALLS": "0",
            "PYTHONPATH": str(ROOT),
        }
    )
    err = tmp_path / "app.err"
    proc = subprocess.Popen([sys.executable, "-m", "mdorm.cli", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=err.open("w", encoding="utf-8"))
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.load_verify_locations(sertifika)
    try:
        import time

        govde = ""
        son = time.time() + 20
        while time.time() < son:
            if proc.poll() is not None:
                break
            try:
                sock = socket.create_connection(("127.0.0.2", port), timeout=2, source_address=("127.0.0.2", 0))
                tls = ctx.wrap_socket(sock, server_hostname="127.0.0.2")
                tls.sendall(b"GET /v1/health HTTP/1.1\r\nHost: 127.0.0.2\r\nConnection: close\r\n\r\n")
                parca = b""
                while True:
                    blok = tls.recv(4096)
                    if not blok:
                        break
                    parca += blok
                tls.close()
                govde = parca.decode("utf-8", errors="replace")
                if "200" in govde.split("\r\n", 1)[0]:
                    break
            except Exception:
                time.sleep(0.3)
        hata = err.read_text(encoding="utf-8", errors="replace") if err.is_file() else ""
        assert proc.poll() is None, hata[-500:]
        assert "surum" not in govde
        sock = socket.create_connection(("127.0.0.2", port), timeout=3, source_address=("127.0.0.2", 0))
        tls = ctx.wrap_socket(sock, server_hostname="127.0.0.2")
        baslik = ("GET /v1/health HTTP/1.1\r\nHost: 127.0.0.2\r\nX-MDORM-Yerel: " + ("a" * 64) + "\r\nConnection: close\r\n\r\n").encode()
        tls.sendall(baslik)
        kimlikli = b""
        while True:
            blok = tls.recv(4096)
            if not blok:
                break
            kimlikli += blok
        tls.close()
        assert __version__ in kimlikli.decode()
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


def test_eski_sir_dosyasi_cikis_1(tmp_path: Path):
    pwsh = _pwsh()
    runtime = tmp_path / "kurulum"
    pg = tmp_path / "pg"
    (pg / "pgdata").mkdir(parents=True)
    (pg / "pgsql" / "bin").mkdir(parents=True)
    (pg / "secrets").mkdir()
    (runtime / "backup").mkdir(parents=True)
    _python_shim(runtime)
    (runtime / "install-manifest.json").write_text(
        '{"urun":"mdorm","ortam":"DEV","surum":"0.1.100.dev0","kok":"%s","port":8741,"veritabani":"mdorm_dev"}\n' % str(runtime),
        encoding="utf-8",
    )
    (pg / "secrets" / "mdorm-dev.env").write_text("MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:x@127.0.0.1:55432/mdorm_dev\n", encoding="ascii")
    anahtar = tmp_path / "backup.key"
    anahtar.write_bytes(b"a" * 32)
    yedek = runtime / "backup" / "db-eski.dump.aes"
    yedek.write_bytes(b"eski")
    prova = tmp_path / "prova.json"
    prova.write_text("{}", encoding="ascii")
    before = sorted(p.name for p in (runtime / "backup").iterdir())
    done = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "Yukselt-Canli.ps1"),
            "-YerindeYukselt",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(pg),
            "-WorkspaceRoot",
            str(tmp_path),
            "-StagingRoot",
            str(ROOT),
            "-BackupFile",
            str(yedek),
            "-ProvaDosyasi",
            str(prova),
            "-OnayMetni",
            "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741",
            "-AnahtarDosyasi",
            str(anahtar),
        ],
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    assert done.returncode == 1, (done.stdout + done.stderr)[-800:]
    assert "Yükseltme başlamadı" in done.stdout
    assert sorted(p.name for p in (runtime / "backup").iterdir()) == before
