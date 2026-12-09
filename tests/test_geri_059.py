"""0.1.59 geri alma, paket kökü, sertifika SAN, BT ekranı ve prova JSON."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from cryptography import x509
from psycopg.types.json import Jsonb
from sqlalchemy import text
from ulid import ULID

from mdorm.gerial import PLAIN_DUMP, karsilastir, kurtar_hedef, oku_envanter, yerinde_geri
from mdorm.roots import plan_split_roots, plan_upgrade_roots, plan_upgrade_write
from mdorm.security import Principal
from mdorm.tls import san_kayitlari, yaz_kendinden_imzali
from mdorm.validators import sentetik_vkn
from mdorm.yerinde import yaz_prova_envanter
from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause
from tests.test_milestone import bearer
LAB_PASSWORD = "lab-not-a-production-secret"

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"
PSQL = "psql"
PG_DUMP = "pg_dump"
PG_RESTORE = "pg_restore"
LIVE = r"C:\Operator\MDORM-DEV"
PAKET = r"C:\Operator\MDORM-STAGE\MDORM-0.1.59-dev"


def _chain(path: str) -> list[dict]:
    return [{"path": path, "exists": True, "reparse": False}]


def _upgrade(**over):
    base = {
        "runtime_root": LIVE,
        "pg_root": LIVE,
        "script_root": PAKET,
        "runtime_chain": _chain(LIVE),
        "pg_chain": _chain(LIVE),
        "runtime_has_pgdata": True,
        "runtime_has_pgsql": True,
        "pg_has_pgdata": True,
        "pg_has_pgsql": True,
    }
    base.update(over)
    return base


def test_paket_koku_ve_tek_kurulum_yukseltmesi():
    plan = plan_upgrade_roots(_upgrade())
    assert plan["uygun"] is True and plan["kod"] == "YERINDE"
    assert plan["runtime_root"].casefold() == LIVE.casefold()
    assert plan["pg_root"].casefold() == LIVE.casefold()
    assert plan_split_roots(_upgrade())["kod"] == "KOK"
    yaz = plan_upgrade_write(_upgrade(path=LIVE + r"\backup\db.dump.aes"))
    assert yaz["uygun"] is True
    assert plan_upgrade_write(_upgrade(path=LIVE + r"\pgdata\PG_VERSION"))["kod"] == "YAZMA"
    assert plan_upgrade_write(_upgrade(path=LIVE + r"\pgsql\bin\psql.exe"))["kod"] == "YAZMA"
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "function Resolve-MdrmSplitRoot" in ortak
    assert "function Resolve-MdrmUpgradeSplit" in ortak
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    assert "Resolve-MdrmUpgradeSplit" in yukselt
    assert "YerindePaket" in yukselt
    kur = (WIN / "Kur-TasinabilirPostgreSQL.ps1").read_text(encoding="utf-8")
    atama = kur.index('$envFile = Join-Path $secrets "mdorm-dev.env"')
    govde = kur.index("MDORM_DATABASE_URL_OWNER=")
    assert atama < govde < kur.index('"@ | Set-Content -LiteralPath $envFile')


def test_san_listesi_fqdn_ve_geri_dongu(tmp_path):
    kayit = san_kayitlari("MDORM-SUNUCU", "192.0.2.1", ["mdorm.sirket.local"], ["192.0.2.3"], "MDORM-SUNUCU.sirket.local")
    assert kayit["dns"] == ["MDORM-SUNUCU", "MDORM-SUNUCU.sirket.local", "mdorm.sirket.local"]
    assert kayit["ip"] == ["192.0.2.1", "127.0.0.1", "192.0.2.3"]
    cert = tmp_path / "mdorm.crt"
    key = tmp_path / "mdorm.key"
    yaz_kendinden_imzali(cert, key, "MDORM-SUNUCU", "192.0.2.1", ["ek.dns"], ["192.0.2.8"], "MDORM-SUNUCU.sirket.local")
    loaded = x509.load_pem_x509_certificate(cert.read_bytes())
    san = loaded.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    dns = set(san.get_values_for_type(x509.DNSName))
    ips = {str(item) for item in san.get_values_for_type(x509.IPAddress)}
    assert {"MDORM-SUNUCU", "MDORM-SUNUCU.sirket.local", "ek.dns"} <= dns
    assert {"192.0.2.1", "127.0.0.1", "192.0.2.8"} <= ips
    betik = (WIN / "Sertifika-MDORM.ps1").read_text(encoding="utf-8")
    assert "USERDNSDOMAIN" in betik
    python_san = (ROOT / "mdorm" / "tls.py").read_text(encoding="utf-8")
    assert ' _ip("127.0.0.1")' in python_san
    assert "--fqdn" in betik and "--dns" in betik and "--ip-ek" in betik


def _bos_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _psql(psql: str, port: int, user: str, database: str, sql: str, password: str) -> None:
    env = os.environ.copy()
    env["PGPASSWORD"] = password
    done = subprocess.run(
        [psql, "-h", "127.0.0.1", "-p", str(port), "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-c", sql],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout or "psql")[:400])


def test_geri_al_0003_yedekle_esit(tmp_path):
    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    name = "mdorm_geri_lab60"
    port = _bos_port()
    data = tmp_path / "pgdata"
    dump = tmp_path / "0003.dump"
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
    owner_env = os.environ.copy()
    owner_env["PGPASSWORD"] = LAB_PASSWORD
    owner_env["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:{LAB_PASSWORD}@127.0.0.1:{port}/{name}"
    super_env = os.environ.copy()
    super_env["PGPASSWORD"] = LAB_PASSWORD
    try:
        start = start_postgres(pg_ctl, data, log)
        assert start.returncode == 0, log.read_text(encoding="utf-8", errors="replace")[-400:]
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE", LAB_PASSWORD)
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_app LOGIN PASSWORD 'lab-not-a-production-secret' NOSUPERUSER NOCREATEDB NOCREATEROLE", LAB_PASSWORD)
        _psql(psql, port, "mdorm_bootstrap", "postgres", "CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE", LAB_PASSWORD)
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_app TO mdorm_loader", LAB_PASSWORD)
        _psql(psql, port, "mdorm_bootstrap", "postgres", "GRANT mdorm_loader TO mdorm_owner", LAB_PASSWORD)
        _psql(
            psql,
            port,
            "mdorm_bootstrap",
            "postgres",
            f"CREATE DATABASE {name} OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'",
            LAB_PASSWORD,
        )
        for extension in ("pg_trgm", "unaccent", "btree_gist"):
            _psql(psql, port, "mdorm_bootstrap", name, f"CREATE EXTENSION IF NOT EXISTS {extension}", LAB_PASSWORD)
        python = sys.executable
        subprocess.run([python, "-m", "alembic", "upgrade", "0003"], cwd=ROOT, env=owner_env, check=True)
        before = oku_envanter([], psql, "mdorm_owner", name, owner_env, "127.0.0.1", port)
        assert before["tablo_sayisi"] > 0 and before["satir_sayisi"] > 0
        subprocess.run([pg_dump, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_owner", "-d", name, "-Fc", "-f", str(dump)], env=owner_env, check=True)
        subprocess.run([python, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=owner_env, check=True)
        after = oku_envanter([], psql, "mdorm_owner", name, owner_env, "127.0.0.1", port)
        assert after["tablo_sayisi"] > before["tablo_sayisi"]
        result = yerinde_geri(
            psql=psql,
            pg_restore=pg_restore,
            dump_path=dump,
            database=name,
            host="127.0.0.1",
            port=port,
            super_user="mdorm_bootstrap",
            owner_user="mdorm_owner",
            super_env=super_env,
            owner_env=owner_env,
        )
        assert result["sonuc"] == "ESIT", result
        restored = oku_envanter([], psql, "mdorm_owner", name, owner_env, "127.0.0.1", port)
        assert karsilastir(before, restored)["sonuc"] == "ESIT"
        assert "location" not in restored["tablolar"]
        assert port > 0
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)


def test_bos_envanter_ve_kurtarma_adi(tmp_path):
    path = tmp_path / "bos.json"
    yazilan = yaz_prova_envanter(path, {"lokasyon_sayisi": 0, "lokasyon_kodlari": "", "org_sayisi": 0, "org_kodlari": []})
    assert yazilan["uygun"] is True
    body = json.loads(path.read_text(encoding="utf-8"))
    assert body["bos_kapsam"]["lokasyon_sayisi"] == 0
    assert body["bos_kapsam"]["lokasyon_kodlari"] == []
    assert body["bos_kapsam"]["org_kodlari"] == []
    assert kurtar_hedef(["postgres", "mdorm_old_abc123", "mdorm_swap_def456"])["kaynak"] == "mdorm_old_abc123"
    assert kurtar_hedef(["mdorm_dev", "mdorm_swap_def456"])["kod"] == "DURUR"
    assert PLAIN_DUMP == "yerinde-geri.dump"
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    assert "-Plan" in yukselt or "[switch]$Plan" in yukselt
    assert yukselt.index("Durdur-MDORM.ps1") < yukselt.index("Yabancı süreç sonlandırılmadı")
    geri = (WIN / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8")
    assert "-Kurtar" in geri or "[switch]$Kurtar" in geri
    assert "AnahtarDosyasi" in (WIN / "Yedek-Veritabani.ps1").read_text(encoding="utf-8")


def test_prova_json_bos_kapsami_korur(tmp_path):
    path = tmp_path / "yerinde-prova.json"
    path.write_text(json.dumps({"yedek_sha256": "ab" * 32, "goc": True, "alembic": "0021_lokasyon"}), encoding="utf-8")
    yazilan = yaz_prova_envanter(
        path,
        {"lokasyon_sayisi": 1, "lokasyon_kodlari": "LOK-JSON-1", "org_sayisi": 0, "org_kodlari": ""},
    )
    assert yazilan["uygun"] is True
    body = json.loads(path.read_text(encoding="utf-8"))
    assert body["yedek_sha256"] == "ab" * 32 and body["goc"] is True
    assert body["bos_kapsam"]["lokasyon_kodlari"] == ["LOK-JSON-1"]
    assert body["bos_kapsam"]["org_sayisi"] == 0
    goc = (WIN / "Goc-MDORM.ps1").read_text(encoding="utf-8")
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    assert "Write-MdrmProvaEnvanter" in goc and "ProvaDosyasi" in goc
    assert "Write-MdrmProvaEnvanter" in yukselt and "prova-yaz" in (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")


def _cookie(response) -> str:
    return response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def test_bt_onay_ekrani_yalniz_kendi_gorevini_gorur(client):
    from mdorm.hesap import create_user

    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Gizli Bt Disi Unvan",
                "country": "TR",
                "data_class": "IC",
                "scope_sektor": ["04"],
                "scope_firma": ["702"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 201, opened.text
    submitted = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert submitted.status_code == 200, submitted.text
    place_id = str(ULID())
    with client.app.state.session_factory() as session:
        session.execute(
            text("INSERT INTO location (id, code, city, district, status) VALUES (:id, 'LOK-BT-EKRAN', 'Sentetik', 'Sentetik', 'ONAYLI')"),
            {"id": place_id},
        )
        hesap_id = str(ULID())
        gorev_id = str(ULID())
        session.execute(
            text(
                """
                INSERT INTO change_request (
                  id, entity_type, entity_id, change_type, critical, payload, channel,
                  requested_by, requested_by_position, last_modified_by, status, source, created_at, updated_at
                ) VALUES (
                  :id, 'hesap', NULL, 2, false, :payload, 'UYGULAMA',
                  'baska', 'POZ-MDM-KONTROL-01', 'baska', 'ONAY_BEKLIYOR', 'KULLANICI', now(), now()
                )
                """
            ),
            {"id": hesap_id, "payload": Jsonb({"kod": "HESAP-BT-1"})},
        )
        session.execute(
            text(
                """
                INSERT INTO approval_task (
                  id, subject_type, subject_id, required_role, status, created_at, requested_by
                ) VALUES (
                  :id, 'change_request', :subject, 'BT_YONETICISI', 'BEKLIYOR', now(), 'baska'
                )
                """
            ),
            {"id": gorev_id, "subject": hesap_id},
        )
        session.commit()
        create_user(session, "bt.ekran", "parola-kapsam-1", "bt", must_change=False)
        session.commit()
    assigned = client.post(
        f"/v1/bos-kapsam/lokasyon/{place_id}",
        json={"sektor": "04", "firma": "702"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    assert assigned.status_code == 202, assigned.text
    client.cookies.clear()
    logged = client.post("/v1/giris", json={"username": "bt.ekran", "password": "parola-kapsam-1"})
    assert logged.status_code == 200, logged.text
    client.cookies.set("mdorm_oturum", _cookie(logged))
    page = client.get("/onay")
    assert page.status_code == 200
    assert "LOK-BT-EKRAN" in page.text
    assert "HESAP-BT-1" in page.text
    assert "Gizli Bt Disi Unvan" not in page.text
    assert 'action="/onay/' in page.text
    places = client.get("/v1/locations")
    assert places.status_code == 403
    alanlar = client.get("/alanlar")
    assert "LOK-BT-EKRAN" not in alanlar.text
    assert "Gizli Bt Disi Unvan" not in alanlar.text
    assert Principal("bt", "POZ-BT-01", "bt", ("BT_YONETICISI",), (), ()).can_read_business() is False
