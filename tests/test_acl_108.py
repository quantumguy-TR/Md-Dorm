"""0.1.108: uzantı kümesi, GRANT/REVOKE ve sır ön denetimi."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from mdorm.acl import acl_anlik, acl_geri
from mdorm.dosya_acl import replace_private
from mdorm.grants import bilet_dosyaya, bilet_oku, bilet_uret
from tests.test_geri_085 import LAB_PASSWORD, ROOT, WIN, _bos_port, _psql, _pwsh, _python_shim

SENARYO = (
    "tablo_select",
    "sutun_update",
    "fonksiyon_execute",
    "public_execute_geri",
    "sema_usage",
    "dizi_usage",
    "public_select",
    "grant_option",
    "pgcrypto_yok",
    "tablo_yazma",
)


def test_ascii_disi_bilet_400(client):
    import asyncio

    client.app.state.settings.network_open = True
    gelen = {}

    async def al():
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/v1/health",
            "raw_path": b"/v1/health",
            "query_string": b"",
            "headers": [(b"host", b"test"), (b"x-mdorm-yerel", "é".encode("latin-1") * 32)],
            "client": ("192.0.2.10", 9),
            "server": ("test", 80),
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            gelen.setdefault("mesaj", []).append(message)

        await client.app(scope, receive, send)

    try:
        asyncio.run(al())
        bas = next(item for item in gelen["mesaj"] if item["type"] == "http.response.start")
        assert bas["status"] == 400
        govde = b"".join(item.get("body", b"") for item in gelen["mesaj"] if item["type"] == "http.response.body")
        assert b"BILET" in govde
    finally:
        client.app.state.settings.network_open = False


def test_utf8_olmayan_govde_422(client):
    yanit = client.post("/v1/giris", content=b"\xff\xfe", headers={"Content-Type": "application/json"})
    assert yanit.status_code == 422
    assert yanit.json()["kod"] == "BICIM"
    assert "\xff" not in yanit.text


def test_grant_eksik_kimlikli_yalniz_kod(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.108", "parola-guvenli-1", "bt", must_change=False)
        session.commit()
    giris = client.post("/v1/giris", json={"username": "bt.108", "password": "parola-guvenli-1"})
    assert giris.status_code == 200
    cerez = giris.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]
    client.cookies.clear()
    client.cookies.set("mdorm_oturum", cerez)
    owner = create_engine(client.app.state.settings.database_url_owner)
    with owner.begin() as conn:
        conn.execute(text("REVOKE SELECT ON alan_karti FROM mdorm_app"))
    client.app.state.settings.network_open = True
    try:
        client.cookies.clear()
        kimliksiz = client.get("/v1/health")
        client.cookies.set("mdorm_oturum", cerez)
        kimlikli = client.get("/v1/health")
        assert kimliksiz.status_code == 503 and kimliksiz.content == b""
        assert kimlikli.status_code == 503
        assert kimlikli.json() == {"kod": "GRANT_EKSIK"}
    finally:
        client.app.state.settings.network_open = False
        with owner.begin() as conn:
            conn.execute(text("GRANT SELECT ON alan_karti TO mdorm_app"))


def _ozel_dosya(path: Path, kip: int = 0o600) -> None:
    """NTFS'te kip yazılmaz. Gizlilik ACL ile kurulur."""
    if os.name == "nt":
        if path.is_dir():
            return
        from mdorm.dosya_acl import protect_private

        protect_private(path)
        return
    path.chmod(kip)


def test_yeni_dosya_bastan_0600_ve_ata_dizin(tmp_path: Path):
    kok = tmp_path / "ata"
    kok.mkdir()
    _ozel_dosya(kok, 0o777)
    sir = kok / "sir"
    sir.mkdir()
    _ozel_dosya(sir, 0o700)
    hedef = sir / "karar.bilet"
    gecici = hedef.with_name(hedef.name + ".yeni")
    gecici.write_bytes(b"eski")
    _ozel_dosya(gecici, 0o644)
    bilet = bilet_uret()
    bilet_dosyaya(hedef, bilet)
    assert not gecici.exists()
    if os.name == "nt":
        from mdorm.dosya_acl import access_is_private

        assert access_is_private(hedef)
        assert bilet_oku(hedef) == bilet
        return
    assert stat.S_IMODE(hedef.stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        bilet_oku(hedef)
    kok.chmod(0o700)
    assert bilet_oku(hedef) == bilet


def test_saglik_bilet_kipi(client, tmp_path: Path):
    bilet = bilet_uret()
    yol = tmp_path / "saglik.bilet"
    bilet_dosyaya(yol, bilet)
    if os.name == "nt":
        subprocess.run(["icacls", str(yol), "/grant", "*S-1-1-0:(R)"], check=True, capture_output=True)
    else:
        yol.chmod(0o644)
    client.app.state.settings.saglik_bilet_dosya = str(yol)
    client.app.state.settings.network_open = True
    try:
        yanit = client.get("/v1/health", headers={"X-MDORM-Yerel": bilet})
        assert "surum" not in yanit.json()
    finally:
        client.app.state.settings.network_open = False


def test_super_sifre_yoksa_cikis_1(tmp_path: Path):
    pwsh = _pwsh()
    runtime = tmp_path / "kurulum"
    pg = tmp_path / "pg"
    (pg / "pgdata").mkdir(parents=True)
    (pg / "pgsql" / "bin").mkdir(parents=True)
    (pg / "secrets").mkdir()
    (runtime / "backup").mkdir(parents=True)
    _python_shim(runtime)
    (runtime / "install-manifest.json").write_text(
        '{"urun":"mdorm","ortam":"DEV","surum":"0.1.100.dev0","kok":"%s","port":18741,"veritabani":"mdorm_dev"}\n' % str(runtime),
        encoding="utf-8",
    )
    (pg / "secrets" / "mdorm-dev.env").write_text(
        "\n".join(
            [
                "PGPORT=55432",
                "MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:x@127.0.0.1:55432/mdorm_dev",
                "MDORM_DATABASE_URL_OWNER=postgresql+psycopg://mdorm_owner:x@127.0.0.1:55432/mdorm_dev",
                "MDORM_DB_APP_PASSWORD=app",
                "MDORM_DB_OWNER_PASSWORD=owner",
                "",
            ]
        ),
        encoding="ascii",
    )
    anahtar = tmp_path / "anahtar.bin"
    anahtar.write_bytes(b"k" * 32)
    _ozel_dosya(anahtar)
    yedek = runtime / "backup" / "db-eski.dump.aes"
    yedek.write_bytes(b"eski")
    prova = tmp_path / "prova.json"
    prova.write_text("{}", encoding="ascii")
    once = sorted(p.name for p in (runtime / "backup").iterdir())
    ortak = {
        "PYTHONPATH": str(ROOT),
    }
    yukselt = subprocess.run(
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
        env={**os.environ, **ortak},
    )
    assert yukselt.returncode == 1, (yukselt.stdout + yukselt.stderr)[-500:]
    assert "MDORM_PG_SUPER_PASSWORD" in yukselt.stdout
    assert sorted(p.name for p in (runtime / "backup").iterdir()) == once
    geri = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-File",
            str(WIN / "GeriAl-Yerinde.ps1"),
            "-YerindeGeriAl",
            "-RuntimeRoot",
            str(runtime),
            "-PgRoot",
            str(pg),
            "-WorkspaceRoot",
            str(tmp_path),
            "-BackupFile",
            str(yedek),
            "-OncekiManifest",
            str(runtime / "install-manifest.json"),
            "-OnayMetni",
            "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741",
            "-AnahtarDosyasi",
            str(anahtar),
        ],
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, **ortak},
    )
    assert geri.returncode == 1, (geri.stdout + geri.stderr)[-500:]
    assert "MDORM_PG_SUPER_PASSWORD" in geri.stdout
    assert sorted(p.name for p in (runtime / "backup").iterdir()) == once


def test_on_yetki_senaryosu(tmp_path: Path):
    from urllib.parse import quote

    from mdorm.gerial import yerinde_geri
    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause

    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = _bos_port()
    data = tmp_path / "pg"
    pw = tmp_path / "pw"
    pw.write_text(LAB_PASSWORD, encoding="ascii")
    _ozel_dosya(pw)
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
    url = f"postgresql+psycopg://mdorm_bootstrap:{quoted}@127.0.0.1:{port}/mdorm_dev"
    env = os.environ.copy()
    env["PGPASSWORD"] = LAB_PASSWORD
    try:
        assert start_postgres(pg_ctl, data, tmp_path / "pg.log").returncode == 0
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_owner LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_bootstrap", "postgres", f"CREATE ROLE mdorm_app LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner")
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'")
        for ext in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", f"CREATE EXTENSION IF NOT EXISTS {ext}")
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "CREATE TABLE olcu (id int, deger text)")
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "CREATE SEQUENCE olcu_sira")
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "CREATE FUNCTION olcu_f() RETURNS int LANGUAGE sql AS $$ SELECT 1 $$")
        taban = acl_anlik(url, "mdorm_dev")
        assert "pgcrypto" not in taban["uzanti"]
        komutlar = {
            "tablo_select": "GRANT SELECT ON olcu TO mdorm_app",
            "sutun_update": "GRANT UPDATE (deger) ON olcu TO mdorm_app",
            "fonksiyon_execute": "GRANT EXECUTE ON FUNCTION olcu_f() TO mdorm_app",
            "public_execute_geri": "REVOKE ALL ON FUNCTION olcu_f() FROM PUBLIC",
            "sema_usage": "GRANT USAGE ON SCHEMA public TO mdorm_app",
            "dizi_usage": "GRANT USAGE ON SEQUENCE olcu_sira TO mdorm_app",
            "public_select": "GRANT SELECT ON olcu TO PUBLIC",
            "grant_option": "GRANT SELECT ON olcu TO mdorm_app WITH GRANT OPTION",
            "tablo_yazma": "GRANT INSERT, UPDATE ON olcu TO mdorm_app",
        }
        for ad, sql in komutlar.items():
            _psql(psql, port, "mdorm_owner", "mdorm_dev", sql)
            rapor = acl_geri(url, "mdorm_dev", taban)
            assert rapor["fark"] == 0 and rapor["acl"] == 0 and rapor["bag"] == 0, (ad, rapor)
        _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", f"CREATE ROLE mdorm_okur LOGIN PASSWORD '{LAB_PASSWORD}'")
        _psql(psql, port, "mdorm_owner", "mdorm_dev", "GRANT SELECT ON olcu TO mdorm_app WITH GRANT OPTION")
        _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", "SET ROLE mdorm_app; GRANT SELECT ON olcu TO mdorm_okur")
        rapor = acl_geri(url, "mdorm_dev", taban)
        assert rapor["fark"] == 0 and rapor["ham"] == 0, rapor
        dump = tmp_path / "on.dump"
        dumped = subprocess.run(
            [str(lab_tool(initdb, "pg_dump")), "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", "mdorm_dev", "-Fc", "-f", str(dump)],
            env=env,
            capture_output=True,
            text=True,
        )
        assert dumped.returncode == 0, dumped.stderr[-300:]
        _psql(psql, port, "mdorm_bootstrap", "mdorm_dev", "CREATE EXTENSION pgcrypto")
        assert "pgcrypto" in acl_anlik(url, "mdorm_dev")["uzanti"]
        sonuc = yerinde_geri(
            psql=psql,
            pg_restore=str(lab_tool(initdb, "pg_restore")),
            dump_path=dump,
            database="mdorm_dev",
            host="127.0.0.1",
            port=port,
            super_user="mdorm_bootstrap",
            owner_user="mdorm_owner",
            super_env={**os.environ, "PGPASSWORD": LAB_PASSWORD},
            owner_env={**os.environ, "PGPASSWORD": LAB_PASSWORD},
            uzantilar=list(taban["uzanti"]),
        )
        assert sonuc.get("sonuc") == "ESIT" or sonuc.get("uygun") is True, sonuc
        sonra = acl_anlik(url, "mdorm_dev")
        assert "pgcrypto" not in sonra["uzanti"]
        rapor = acl_geri(url, "mdorm_dev", taban)
        assert rapor["fark"] == 0 and rapor["bag"] == 0, rapor
        assert len(SENARYO) == 10
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock)


def test_dinleme_kancasi_uretimde_kapali(monkeypatch):
    from mdorm.ag import _test_dinleme, plan_ag_ac
    from mdorm.yerinde import ONAY_METNI

    kok = "/tmp/mdorm-dinleme-109"
    manifest = {
        "urun": "mdorm",
        "ortam": "DEV",
        "kok": kok,
        "port": 18741,
        "veritabani": "mdorm_dev",
        "yerinde_yukseltme": True,
        "yerinde_onay": ONAY_METNI,
        "yerinde_prova_sha": "ab" * 32,
    }
    monkeypatch.delenv("MDORM_TEST_DINLEME", raising=False)
    monkeypatch.setenv("MDORM_ENV", "TEST")
    assert _test_dinleme("127.0.0.2") is False
    monkeypatch.setenv("MDORM_TEST_DINLEME", "1")
    monkeypatch.setenv("MDORM_ENV", "")
    assert _test_dinleme("127.0.0.2") is False
    monkeypatch.delenv("MDORM_ENV", raising=False)
    assert _test_dinleme("127.0.0.2") is False
    monkeypatch.setenv("MDORM_ENV", "DEV")
    assert _test_dinleme("127.0.0.2") is False
    monkeypatch.setenv("MDORM_ENV", "PROD")
    assert _test_dinleme("127.0.0.2") is False
    kapali = plan_ag_ac(manifest, "127.0.0.2", ["127.0.0.0/8"], kimlik=True, https=True, program="/tmp/python")
    assert "DINLEME" in kapali["neden"]
    monkeypatch.setenv("MDORM_ENV", "TEST")
    assert _test_dinleme("127.0.0.2") is True
    acik = plan_ag_ac(manifest, "127.0.0.2", ["127.0.0.0/8"], kimlik=True, https=True, program="/tmp/python")
    assert acik["uygun"] is True


def test_uzanti_enjeksiyonu_reddedilir():
    import hashlib

    from mdorm.acl import uzanti_dogrula

    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert 'EXTENSION - ([A-Za-z_]' not in ortak
    gerial = (ROOT / "mdorm" / "gerial.py").read_text(encoding="utf-8")
    assert "EXTENSION\\s+-" not in gerial
    with pytest.raises(ValueError):
        uzanti_dogrula(["dblink"], hashlib.sha256(b"dblink").hexdigest())
    izinli = hashlib.sha256(b"btree_gist\npg_trgm\nunaccent").hexdigest()
    assert uzanti_dogrula(["pg_trgm", "unaccent", "btree_gist"], izinli) == ["btree_gist", "pg_trgm", "unaccent"]


def test_grant_eksik_loopback_ve_bilet(client, tmp_path: Path):
    import asyncio

    owner = create_engine(client.app.state.settings.database_url_owner)
    with owner.begin() as conn:
        conn.execute(text("REVOKE SELECT ON alan_karti FROM mdorm_app"))
    bilet = bilet_uret()
    yol = tmp_path / "saglik.bilet"
    bilet_dosyaya(yol, bilet)
    client.app.state.settings.saglik_bilet_dosya = str(yol)
    client.app.state.settings.network_open = True

    async def _cagir(host: str, basliklar: list[tuple[bytes, bytes]]) -> tuple[int, bytes]:
        gelen: dict = {}
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/v1/health",
            "raw_path": b"/v1/health",
            "query_string": b"",
            "headers": [(b"host", b"test"), *basliklar],
            "client": (host, 9),
            "server": ("test", 80),
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            gelen.setdefault("mesaj", []).append(message)

        await client.app(scope, receive, send)
        bas = next(item for item in gelen["mesaj"] if item["type"] == "http.response.start")
        govde = b"".join(item.get("body", b"") for item in gelen["mesaj"] if item["type"] == "http.response.body")
        return bas["status"], govde

    try:
        uzak = asyncio.run(_cagir("192.0.2.20", []))
        yerel = asyncio.run(_cagir("127.0.0.1", []))
        biletli = asyncio.run(_cagir("192.0.2.20", [(b"x-mdorm-yerel", bilet.encode("ascii"))]))
        assert uzak == (503, b"")
        assert yerel[0] == 503 and json.loads(yerel[1]) == {"kod": "GRANT_EKSIK"}
        assert biletli[0] == 503 and json.loads(biletli[1]) == {"kod": "GRANT_EKSIK"}
    finally:
        client.app.state.settings.network_open = False
        client.app.state.settings.saglik_bilet_dosya = None
        with owner.begin() as conn:
            conn.execute(text("GRANT SELECT ON alan_karti TO mdorm_app"))
