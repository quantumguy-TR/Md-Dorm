"""0.1.109: 0.1.100 geri alma, sahiplik, uzantı kümesi ve göç farkı."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from tests.test_geri_085 import ROOT, WIN


def _katalog(url: str) -> list[str]:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            sinif = conn.execute(
                text(
                    """
                    SELECT n.nspname || ' ' || c.relname || ' ' || c.relkind::text || ' ' || pg_get_userbyid(c.relowner) || ' ' || coalesce(c.relacl::text, '')
                    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname IN ('public', 'mdorm_guard') AND c.relkind IN ('r', 'p', 'S', 'v')
                      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
                    ORDER BY 1
                    """
                )
            ).scalars()
            fonk = conn.execute(
                text(
                    """
                    SELECT n.nspname || ' ' || p.proname || ' ' || pg_get_function_identity_arguments(p.oid) || ' ' || md5(p.prosrc) || ' ' || pg_get_userbyid(p.proowner) || ' ' || coalesce(p.proacl::text, '')
                    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname IN ('public', 'mdorm_guard')
                      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
                    ORDER BY 1
                    """
                )
            ).scalars()
            return [*sinif, *fonk]
    finally:
        engine.dispose()


def test_goc_0038_ve_0032_fark_sifir(tmp_path: Path):
    from urllib.parse import quote

    from alembic import command
    from alembic.config import Config

    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
    from tests.test_geri_085 import LAB_PASSWORD, _psql

    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port_sock = __import__("socket").socket()
    port_sock.bind(("127.0.0.1", 0))
    port = port_sock.getsockname()[1]
    port_sock.close()
    data = tmp_path / "pg"
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"],
        capture_output=True,
        text=True,
    )
    assert init.returncode == 0, (init.stderr or "")[-300:]
    clause, sock = unix_socket_clause()
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    quoted = quote(LAB_PASSWORD, safe="")
    cfg = Config(str(ROOT / "alembic.ini"))
    eski = os.environ.get("MDORM_DATABASE_URL_OWNER")
    try:
        assert start_postgres(pg_ctl, data, tmp_path / "pg.log").returncode == 0
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        for ad in ("mdorm_d110a", "mdorm_d110b", "mdorm_d110c", "mdorm_d110d"):
            _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE DATABASE {ad} OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
            for ext in ("pg_trgm", "unaccent", "btree_gist"):
                _psql(psql, port, "mdorm_bootstrap", ad, f"CREATE EXTENSION IF NOT EXISTS {ext}")
        _psql(psql, port, "mdorm_bootstrap", "mdorm_d110d", "CREATE EXTENSION pgcrypto")

        def bag(ad: str) -> str:
            return f"postgresql+psycopg://mdorm_owner:{quoted}@127.0.0.1:{port}/{ad}"

        os.environ["MDORM_DATABASE_URL_OWNER"] = bag("mdorm_d110a")
        command.upgrade(cfg, "0038_karar_tutar")
        os.environ["MDORM_DATABASE_URL_OWNER"] = bag("mdorm_d110b")
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0038_karar_tutar")
        temiz38 = _katalog(bag("mdorm_d110a"))
        geri38 = _katalog(bag("mdorm_d110b"))
        yalniz_geri = sorted(set(geri38) - set(temiz38))
        yalniz_temiz = sorted(set(temiz38) - set(geri38))
        assert len(yalniz_geri) == 1 and len(yalniz_temiz) == 1, (yalniz_temiz, yalniz_geri)
        assert "mdorm_altin_onay" in yalniz_geri[0] and "mdorm_altin_onay" in yalniz_temiz[0]
        assert "{=X/" in yalniz_temiz[0] or ",=X/" in yalniz_temiz[0]
        assert "{=X/" not in yalniz_geri[0] and ",=X/" not in yalniz_geri[0]
        os.environ["MDORM_DATABASE_URL_OWNER"] = bag("mdorm_d110b")
        command.downgrade(cfg, "0037_karar_kume")
        with create_engine(bag("mdorm_d110b")).connect() as conn:
            acik = conn.execute(
                text(
                    """
                    SELECT pg_get_function_identity_arguments(p.oid) || '|' || coalesce(p.proacl::text, 'NULL')
                    FROM pg_proc p
                    WHERE p.proname = 'mdorm_altin_onay'
                    ORDER BY 1
                    """
                )
            ).scalars().all()
        assert acik, "mdorm_altin_onay yok"
        sekiz = [satir for satir in acik if satir.startswith("p_aday text")]
        acl = sekiz[0].split("|", 1)[1]
        assert sekiz and acl != "NULL" and not acl.startswith("{=X/") and ",=X/" not in acl, acik
        os.environ["MDORM_DATABASE_URL_OWNER"] = bag("mdorm_d110c")
        command.upgrade(cfg, "0032_surum_tekillik")
        temiz = _katalog(bag("mdorm_d110c"))
        os.environ["MDORM_DATABASE_URL_OWNER"] = bag("mdorm_d110b")
        command.downgrade(cfg, "0032_surum_tekillik")
        geri = _katalog(bag("mdorm_d110b"))
        fazla = sorted(set(geri) - set(temiz))
        eksik = sorted(set(temiz) - set(geri))
        assert eksik == []
        assert len(fazla) == 1 and fazla[0].startswith("public mdorm_rol_var "), fazla
        with create_engine(bag("mdorm_d110b")).connect() as conn:
            crypto = conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'pgcrypto'")).scalar()
        assert crypto == "pgcrypto"
        os.environ["MDORM_DATABASE_URL_OWNER"] = bag("mdorm_d110d")
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0032_surum_tekillik")
        sahip = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_d110d", "-At", "-c", "SELECT pg_get_userbyid(extowner) FROM pg_extension WHERE extname = 'pgcrypto'"],
            env={**os.environ, "PGPASSWORD": LAB_PASSWORD},
            capture_output=True,
            text=True,
        )
        assert sahip.stdout.strip() == "mdorm_bootstrap"
        from mdorm.saglik_geri import denetle

        temiz_rapor = denetle(bag("mdorm_d110c"))
        assert temiz_rapor["kod"] == "TEMIZ" and temiz_rapor["rapor"] == []
        _psql(
            psql,
            port,
            "mdorm_bootstrap",
            "mdorm_d110c",
            "INSERT INTO app_user (id, username, password_hash, roles, position_code, active, must_change_password, created_at) VALUES ('sahte-110', 'mdorm_saglik_geri', '!', ARRAY['ANA_VERI_BIRIMI']::text[], 'POZ-A', true, false, now())",
        )
        from mdorm.saglik_geri import denetle

        rapor = denetle(bag("mdorm_d110c"))
        assert rapor["uygun"] is False and rapor["kullanici"] == 1
        kalan = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_d110c", "-At", "-c", "SELECT count(*) FROM app_user WHERE username = 'mdorm_saglik_geri'"],
            env={**os.environ, "PGPASSWORD": LAB_PASSWORD},
            capture_output=True,
            text=True,
        )
        assert kalan.stdout.strip() == "1"
    finally:
        if eski is None:
            os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
        else:
            os.environ["MDORM_DATABASE_URL_OWNER"] = eski
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock)


def test_testlerde_sudo_ve_ifconfig_yok():
    for yol in (ROOT / "tests").rglob("*.py"):
        if yol.name == "test_yukselt_109.py":
            continue
        metin = yol.read_text(encoding="utf-8")
        assert "sudo" not in metin, yol
        assert "ifconfig" not in metin, yol


def test_on_geri_alma_cikis_2(tmp_path: Path):
    import hashlib
    import json
    import socket
    import ssl
    import subprocess
    import time
    from urllib.parse import quote

    from mdorm.backupcrypto import encrypt_file
    from mdorm.yerinde import ONAY_METNI
    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
    from tests.test_geri_085 import LAB_PASSWORD, _psql, _pwsh
    from tests.test_yukselt_107 import DINLEME, _dinleme_hazir, _kopya, _netstat, _pin_yaz, _prova, _py, _sarmal, _sertifika, _sureci_kapat

    pwsh = _pwsh()
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    _dinleme_hazir()
    if socket.socket().connect_ex((DINLEME, 8741)) == 0:
        pytest.skip("8741 dolu")
    port = 55499
    while True:
        deneme = socket.socket()
        try:
            deneme.bind(("127.0.0.1", port))
            break
        except OSError:
            port += 1
        finally:
            deneme.close()
    alan = tmp_path / "alan"
    runtime = alan / "kurulum"
    pg = alan / "pg"
    data = pg / "pgdata"
    paket = alan / "paket"
    (pg / "pgsql" / "bin").mkdir(parents=True)
    (pg / "secrets").mkdir()
    (runtime / "backup").mkdir(parents=True)
    (runtime / "run").mkdir(parents=True)
    (runtime / "sir").mkdir(parents=True)
    arsiv = ROOT / "tests" / "fixtures" / "mdorm-0.1.100.tar"
    if not arsiv.is_file():
        pytest.skip("0.1.100 arşivi yok")
    subprocess.run(["tar", "-x", "-C", str(runtime), "-f", str(arsiv)], check=True)
    _kopya(ROOT, paket)
    cli = paket / "mdorm" / "cli.py"
    cli.write_text(cli.read_text(encoding="utf-8").replace("def _serve() -> int:\n", "def _serve() -> int:\n    raise SystemExit(2)\n", 1), encoding="utf-8")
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
        "surum": "0.1.100.dev0",
        "kok": str(runtime),
        "port": 8741,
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
    env = os.environ.copy()
    env["PGPASSWORD"] = LAB_PASSWORD
    env["PATH"] = str(araclari) + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = str(ROOT)
    env["MDORM_TEST_DINLEME"] = "1"
    env["MDORM_ENV"] = "TEST"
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
        goc = env.copy()
        goc["PYTHONPATH"] = str(runtime)
        goc["MDORM_DATABASE_URL_OWNER"] = owner
        up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0032_surum_tekillik"], cwd=runtime, env=goc, capture_output=True, text=True)
        assert up.returncode == 0, (up.stderr or up.stdout)[-500:]
        grant = subprocess.run(
            [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_dev", "-v", "ON_ERROR_STOP=1", "-v", "mdorm_grant_database=mdorm_dev", "-v", "mdorm_grant_mode=ilk", "-f", str(runtime / "deploy" / "sql" / "02_grant_app.sql")],
            env=env,
            capture_output=True,
            text=True,
        )
        assert grant.returncode == 0, (grant.stderr or "")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", (runtime / "deploy" / "sql" / "03_cluster_attest.sql").read_text(encoding="utf-8"))
        dump = tmp_path / "onceki.dump"
        dumped = subprocess.run(
            [str(lab_tool(initdb, "pg_dump")), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-Fc", "-f", str(dump)],
            env=env,
            capture_output=True,
            text=True,
        )
        assert dumped.returncode == 0, (dumped.stderr or "")[-300:]
        yedek = runtime / "backup" / "db-prova.dump.aes"
        encrypt_file(dump, yedek, b"k" * 32)
        dump.unlink()
        prova = runtime / "backup" / "yerinde-prova.json"
        _prova(prova, yedek, paket)
        manifest["yerinde_prova_sha"] = hashlib.sha256(yedek.read_bytes()).hexdigest()
        (runtime / "install-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
        senaryo = [
            ("bos", "CREATE TABLE IF NOT EXISTS olcu_109 (id int primary key)"),
            ("satir", "INSERT INTO olcu_109 VALUES (2) ON CONFLICT DO NOTHING"),
            ("iki", "INSERT INTO olcu_109 VALUES (3) ON CONFLICT DO NOTHING"),
            ("sutun", "GRANT SELECT (id) ON olcu_109 TO mdorm_app"),
            ("tablo", "GRANT SELECT ON olcu_109 TO mdorm_app"),
            ("dizi", "CREATE SEQUENCE IF NOT EXISTS olcu_109_sira; GRANT USAGE ON SEQUENCE olcu_109_sira TO mdorm_app"),
            ("public", "GRANT SELECT ON olcu_109 TO PUBLIC"),
            ("devir", "GRANT SELECT ON olcu_109 TO mdorm_app WITH GRANT OPTION"),
            ("fonk", "CREATE OR REPLACE FUNCTION olcu_109_f() RETURNS int LANGUAGE sql AS $$ SELECT 1 $$; GRANT EXECUTE ON FUNCTION olcu_109_f() TO mdorm_app"),
            ("enjeksiyon", 'CREATE TABLE IF NOT EXISTS "EXTENSION - dblink" (id int)'),
        ]
        assert len(senaryo) == 10

        def _hesap_metni() -> str:
            sorgu = subprocess.run(
                [
                    psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-At", "-c",
                    "SELECT 'U|' || id || '|' || username || '|' || roles::text || '|' || active::text FROM app_user ORDER BY id",
                    "-c",
                    "SELECT 'S|' || id || '|' || user_id || '|' || coalesce(revoked_at::text, '') FROM app_session ORDER BY id",
                    "-c",
                    "SELECT 'A|' || seq::text || '|' || action || '|' || actor || '|' || row_hash FROM audit_log ORDER BY seq",
                ],
                env=env,
                capture_output=True,
                text=True,
            )
            assert sorgu.returncode == 0, sorgu.stderr[-300:]
            return sorgu.stdout

        for ad, sql in senaryo:
            _sureci_kapat(runtime, 8741)
            _psql(psql, port, "mdorm_owner", "mdorm_dev", sql)
            onceki_hesap = _hesap_metni()
            (runtime / "install-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
            _prova(prova, yedek, paket)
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
            metin = "\n".join(
                satir
                for satir in (done.stdout + "\n" + done.stderr).splitlines()
                if satir.strip() and "NOTICE" not in satir and "authlib" not in satir and "DeprecationWarning" not in satir and not satir.startswith("  ")
            )
            assert done.returncode == 2, ad + "\n" + metin[-1800:]
            assert "Geri alma ESIT" in done.stdout
            sahip = subprocess.run(
                [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_dev", "-At", "-c", "SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname = 'mdorm_guard'"],
                env=env,
                capture_output=True,
                text=True,
            )
            assert sahip.stdout.strip() == "mdorm_bootstrap", ad
            dblink = subprocess.run(
                [psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "mdorm_dev", "-At", "-c", "SELECT count(*) FROM pg_extension WHERE extname = 'dblink'"],
                env=env,
                capture_output=True,
                text=True,
            )
            assert dblink.stdout.strip() == "0", ad
            assert _hesap_metni() == onceki_hesap, ad
            assert "mdorm_saglik_geri" not in _hesap_metni()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.load_verify_locations(crt)
        sock = socket.create_connection((DINLEME, 8741), timeout=5, source_address=(DINLEME, 0))
        tls = ctx.wrap_socket(sock, server_hostname=DINLEME)
        sertifika = tls.getpeercert(binary_form=True)
        tls.sendall(f"GET /v1/health HTTP/1.1\r\nHost: {DINLEME}\r\nConnection: close\r\n\r\n".encode())
        parca = b""
        while True:
            blok = tls.recv(4096)
            if not blok:
                break
            parca += blok
        tls.close()
        govde = parca.partition(b"\r\n\r\n")[2].decode("utf-8", "replace")
        assert "hazir" in govde and "surum" not in govde
        import hashlib
        pin = hashlib.sha256(sertifika).hexdigest()
        pem = crt.read_text(encoding="ascii")
        ham = "".join(satir for satir in pem.splitlines() if "CERTIFICATE" not in satir)
        import base64
        assert hashlib.sha256(base64.b64decode(ham)).hexdigest() == pin
    finally:
        _sureci_kapat(runtime, 8741)
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def test_sertifika_geri_cagri_kaydi():
    metin = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "$oncekiGuven = [System.Net.ServicePointManager]::ServerCertificateValidationCallback" in metin
    assert "[System.Net.ServicePointManager]::ServerCertificateValidationCallback = $oncekiGuven" in metin
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    assert yukselt.index("mdorm.saglik_geri") < yukselt.index("Sync-MdrmKaplamaKok")
    assert yukselt.index("dongu_metni") < yukselt.index("Yedek-Veritabani.ps1")
    assert yukselt.index("dongu_metni") < yukselt.index("Write-MdrmProvaEnvanter")
    assert yukselt.index("dongu_metni") < yukselt.index("yerinde-onceki-acl.json")
    assert "eski_oturum" not in yukselt
    assert not (ROOT / "mdorm" / "eski_oturum.py").exists()
