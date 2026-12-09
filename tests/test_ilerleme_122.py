"""0.1.122 parola zarfı, olay kilidi ve kartın tek tarafı."""

from __future__ import annotations

import hashlib
import os
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from tests.test_ilerleme_117 import _aday, _principal
from tests.test_ilerleme_120 import _giris


def _bt_ve_kvkk(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.122", "parola-bt-122xx", "bt", must_change=False)
        teslim = create_user(session, "kvkk.122", "parola-kvkk-122", "kvkk", must_change=False)
        session.commit()
    return teslim


def test_ayricalikli_uc_yol_parola_gostermez(client):
    teslim = _bt_ve_kvkk(client)
    bt_h, _ = _giris(client, "bt.122", "parola-bt-122xx")
    govde = client.post(
        "/v1/kullanicilar",
        json={"username": "steward.gizli", "rol": "veri_yonetimi", "password": "parola-govde-122", "teslim_alan": teslim},
        headers={**bt_h, "Idempotency-Key": "govde-122"},
    )
    assert govde.status_code == 422 and govde.json()["kod"] == "GOREV"
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT count(*) FROM app_user WHERE username = 'steward.gizli'")).scalar() == 0
    kotu = client.post(
        "/v1/kullanicilar",
        json={"username": "steward.kotu", "rol": "veri_yonetimi", "teslim_alan": "yok-kisi"},
        headers={**bt_h, "Idempotency-Key": "kotu-122"},
    )
    assert kotu.status_code == 422 and kotu.json()["kod"] == "GOREV"
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT count(*) FROM app_user WHERE username = 'steward.kotu'")).scalar() == 0
    acik = client.post(
        "/v1/kullanicilar",
        json={"username": "steward.acik", "rol": "veri_yonetimi", "teslim_alan": teslim, "kapsam": [{"sektor": "tum", "firma": "tum"}]},
        headers={**bt_h, "Idempotency-Key": "acik-122"},
    )
    assert acik.status_code == 201, acik.text
    assert "bilet" not in acik.json() and "password" not in acik.text
    yazar = client.post(
        "/v1/kullanicilar",
        json={"username": "yazar.122", "rol": "yazar"},
        headers={**bt_h, "Idempotency-Key": "yazar-122"},
    )
    assert yazar.status_code == 201 and "bilet" in yazar.json()
    hedef = yazar.json()["id"]
    rol = client.post(
        f"/v1/kullanicilar/{hedef}/rol",
        json={"rol": "veri_yonetimi"},
        headers={**bt_h, "Idempotency-Key": "rol-yok"},
    )
    assert rol.status_code == 422 and rol.json()["kod"] == "GOREV"
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT roles FROM app_user WHERE id = :id"), {"id": hedef}).scalar() == ["VERI_SORUMLUSU"]
    sifre = client.post(
        f"/v1/kullanicilar/{acik.json()['id']}/sifre-sifirla",
        headers={**bt_h, "Idempotency-Key": "sifre-yok"},
    )
    assert sifre.status_code == 422 and sifre.json()["kod"] == "GOREV"
    sifre = client.post(
        f"/v1/kullanicilar/{acik.json()['id']}/sifre-sifirla",
        params={"teslim_alan": teslim},
        headers={**bt_h, "Idempotency-Key": "sifre-var"},
    )
    assert sifre.status_code == 200, sifre.text
    assert "bilet" not in sifre.json() and "gecici" not in sifre.json()
    bt_oku = client.get(f"/v1/kullanicilar/gecici/{sifre.json().get('zarf_id', 'yok')}", headers=bt_h)
    assert bt_oku.status_code == 404


def test_olay_guncelleme_ve_giris_sayaci(client):
    with client.app.state.session_factory() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("UPDATE olay_kutu SET tip = 'com.koyuncu.mdorm.taraf.aktiflesti' WHERE id = 'yok'"))
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text("SELECT mdorm_olay_koy('o122b', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:p', '{}'::jsonb, now())")
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(text("SELECT mdorm_giris_sayac('yok', 99, now() + interval '9 days')"))
        session.rollback()
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "kilit.122", "parola-kilit-122", "yazar", must_change=False)
        session.commit()
        for _ in range(8):
            session.execute(text("SELECT mdorm_giris_basarisiz((SELECT id FROM app_user WHERE username = 'kilit.122'))"))
        session.commit()
        sayac, kilit = session.execute(
            text("SELECT failed_count, locked_until FROM app_user WHERE username = 'kilit.122'")
        ).one()
    assert sayac == 5
    assert kilit <= datetime.now(timezone.utc) + timedelta(minutes=16)


def test_kart_tek_taraf(client):
    bir = _aday(client, key="kart-a-122")
    iki = _aday(client, key="kart-b-122")
    with client.app.state.session_factory() as session:
        from mdorm.ilerleme import clm_onay_aktiflestir
        from tests.test_ilerleme_117 import _sozlesme

        _sozlesme(session, bir, "soz-tek-122", _principal())
        session.commit()
    owner = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with owner.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE contract_card
                SET party_a = :bir, party_b = :iki, karsi_taraf_id = :bir, aktivasyon_party_id = :iki
                WHERE id = 'soz-tek-122'
                """
            ),
            {"bir": bir, "iki": iki},
        )
        conn.execute(
            text("UPDATE altin_sozlesme SET mdorm_id = :iki WHERE contract_id = 'soz-tek-122'"),
            {"iki": iki},
        )
    with client.app.state.session_factory() as session:
        clm_onay_aktiflestir(session, _principal(), iki, "soz-tek-122", datetime.now(timezone.utc))
        session.commit()
    with owner.begin() as conn:
        conn.execute(
            text("UPDATE altin_sozlesme SET mdorm_id = :bir WHERE contract_id = 'soz-tek-122'"),
            {"bir": bir},
        )
    with client.app.state.session_factory() as session:
        from mdorm.errors import MdormError
        from mdorm.ilerleme import clm_onay_aktiflestir

        with pytest.raises(MdormError) as yakalanan:
            clm_onay_aktiflestir(session, _principal(), bir, "soz-tek-122", datetime.now(timezone.utc))
        assert yakalanan.value.kod == "AKTIVASYON"
        session.rollback()
    owner.dispose()


def test_kart_es_zamanli_tek_taraf(client):
    bir = _aday(client, key="kart-es-a")
    iki = _aday(client, key="kart-es-b")
    sozlesme = "soz-es-122"
    with client.app.state.session_factory() as session:
        from tests.test_ilerleme_117 import _sozlesme

        _sozlesme(session, bir, sozlesme, _principal())
        session.commit()
    owner = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with owner.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE contract_card
                SET party_a = :iki, party_b = :bir, karsi_taraf_id = :iki, aktivasyon_party_id = :bir
                WHERE id = :id
                """
            ),
            {"id": sozlesme, "bir": bir, "iki": iki},
        )
    with client.app.state.session_factory() as session:
        from mdorm.altin_aday import _istek

        now = datetime.now(timezone.utc)
        session.execute(text("UPDATE party SET status = 'AKTIF' WHERE id = :id"), {"id": iki})
        kapsam = session.execute(
            text("SELECT scope_sektor, scope_firma, party_type FROM party WHERE id = :id"),
            {"id": iki},
        ).one()
        oneren = _principal("POZ-MDM-UZMAN-01")
        onayci = _principal("POZ-MDM-KONTROL-01")
        session.execute(
            text(
                """
                INSERT INTO altin_aday (
                  id, kaynak, contract_id, organization_id, tur, unvan_aday,
                  vkn_aday, mersis_aday, tckn_aday, kaynak_turu, teyit_gerekli,
                  cari_eslesme_var, eksik_kimlik, durum, sonuc, scope_sektor, scope_firma,
                  talep_eden, esik, olusturma, guncelleme, idem_anahtar, govde_ozet
                ) VALUES (
                  'aday-es-iki', 'BP-CLM', :sozlesme, 'org-1', :tur, 'Sentetik Kalem',
                  '{}', '{}', '{}', 'OCR', true,
                  false, false, 'BEKLIYOR', 'BEKLIYOR', :sektor, :firma,
                  :talep, NULL, :now, :now, 'es|iki', 'ozet'
                )
                """
            ),
            {
                "sozlesme": sozlesme,
                "tur": kapsam.party_type,
                "sektor": list(kapsam.scope_sektor),
                "firma": list(kapsam.scope_firma),
                "talep": oneren.sub,
                "now": now,
            },
        )
        _istek(session, oneren)
        session.execute(
            text("SELECT mdorm_altin_oneri(:aday, 'BAGLA', :mdorm, :now)"),
            {"aday": "aday-es-iki", "mdorm": iki, "now": now},
        )
        _istek(session, onayci)
        session.execute(
            text("SELECT mdorm_altin_onay(:aday, :now, 'BAGLANDI', :mdorm, 'Sentetik Kalem', 'BAGLA', '', 'ONAY')"),
            {"aday": "aday-es-iki", "now": now, "mdorm": iki},
        )
        _istek(session, onayci)
        session.execute(
            text("SELECT mdorm_sozlesme_bagla(:id, :sozlesme, 'org-1', :aday, :now)"),
            {"id": iki, "sozlesme": sozlesme, "aday": "aday-es-iki", "now": now},
        )
        session.commit()
    bariyer = threading.Barrier(2)
    sonuc = []
    kilit = threading.Lock()

    def calis(party: str) -> None:
        from mdorm.errors import MdormError
        from mdorm.ilerleme import clm_onay_aktiflestir

        bariyer.wait(timeout=10)
        db = client.app.state.session_factory()
        try:
            clm_onay_aktiflestir(db, _principal(), party, sozlesme, datetime.now(timezone.utc))
            db.commit()
            with kilit:
                sonuc.append(party)
        except MdormError as exc:
            db.rollback()
            with kilit:
                sonuc.append(exc.kod)
        finally:
            db.close()

    isler = [threading.Thread(target=calis, args=(party,)) for party in (bir, iki)]
    for isci in isler:
        isci.start()
    for isci in isler:
        isci.join(timeout=30)
    assert len(sonuc) == 2 and sonuc.count("AKTIVASYON") == 1
    with owner.connect() as conn:
        sahip = conn.execute(text("SELECT aktivasyon_party_id FROM contract_card WHERE id = :id"), {"id": sozlesme}).scalar()
    assert sahip == bir
    owner.dispose()


def test_eski_oidc_satiri_yerel_kalmaz(client):
    owner = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with owner.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                  id, username, password_hash, roles, position_code, active, must_change_password,
                  failed_count, created_at, kimlik_kaynak
                ) VALUES (
                  'eski-konu-122', 'eski.122', 'oidc-yerel-giris-yok', ARRAY['VERI_YONETIMI'], 'POZ',
                  true, false, 0, now(), 'yerel'
                )
                """
            )
        )
        conn.execute(text("SELECT mdorm_oidc_eski_duzelt()"))
        satir = conn.execute(
            text("SELECT id, kimlik_kaynak, kimlik_konu FROM app_user WHERE username = 'eski.122'")
        ).one()
    assert satir.kimlik_kaynak == "oidc"
    assert satir.kimlik_konu == "eski-konu-122"
    assert satir.id == "oidc:" + hashlib.md5(b"eski-konu-122").hexdigest()
    owner.dispose()


def test_yerel_oturum_golge_acmaz_ve_pasif_oidc_onaylamaz(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "yerel.122", "parola-yerel-122", "veri_yonetimi", must_change=False)
        session.commit()
        yerel = session.execute(text("SELECT id FROM app_user WHERE username = 'yerel.122'")).scalar()
    _giris(client, "yerel.122", "parola-yerel-122")
    client.get("/v1/kullanicilar", headers={"X-CSRF-Token": "yok"})
    with client.app.state.session_factory() as session:
        golge = session.execute(
            text("SELECT count(*) FROM app_user WHERE kimlik_kaynak = 'oidc' AND kimlik_konu = :id"),
            {"id": yerel},
        ).scalar()
    assert golge == 0
    owner = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with owner.begin() as conn:
        conn.execute(text("UPDATE app_user SET active = false WHERE id = :id"), {"id": yerel})
    owner.dispose()
    client.cookies.clear()
    token = client.app.state.tokens.issue(
        {
            "sub": yerel,
            "position_code": "POZ-VERI-YON-01",
            "position_title": "Pasif",
            "roles": ["VERI_YONETIMI"],
            "sektor": ["tum"],
            "firma": ["tum"],
        },
        "csrf",
    )
    bugun = datetime.now(timezone.utc).date().isoformat()
    oneri = client.post(
        "/api/v1/taraf/istisna",
        json={
            "sirket_kodu": "702",
            "islem_turu": "odeme",
            "kanal": "servis",
            "tutar_esik": "10",
            "para_birimi": "TRY",
            "gecerli_bas": bugun,
            "gecerli_son": bugun,
        },
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "pasif-oneri"},
    )
    assert oneri.status_code == 403 and oneri.json()["kod"] == "PASIF"


def test_superuser_goc_parti_yazar(tmp_path: Path):
    from alembic import command
    from alembic.config import Config

    from tests.pg_lab import initdb_path, lab_skip_message, lab_tool, remove_socket_dir, start_postgres, stop_postgres, unix_socket_clause

    initdb = initdb_path()
    if initdb is None:
        pytest.skip(lab_skip_message())
    port = 0
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    data = tmp_path / "pgdata"
    clause, sock_dir = unix_socket_clause()
    pw = tmp_path / "pw"
    pw.write_text("lab-not-a-production-secret", encoding="ascii")
    pw.chmod(0o600)
    init = subprocess.run(
        [str(initdb), "-D", str(data), "--username=mdorm_bootstrap", f"--pwfile={pw}", "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=tr-TR"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init.returncode == 0, (init.stderr or "")[-300:]
    conf = data / "postgresql.conf"
    conf.write_text(conf.read_text(encoding="utf-8") + f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n{clause}\n", encoding="utf-8")
    (data / "pg_hba.conf").write_text("host all all 127.0.0.1/32 scram-sha-256\n", encoding="ascii")
    pg_ctl = lab_tool(initdb, "pg_ctl")
    psql = str(lab_tool(initdb, "psql"))
    try:
        assert start_postgres(pg_ctl, data, tmp_path / "pg.log").returncode == 0
        env = {**os.environ, "PGPASSWORD": "lab-not-a-production-secret"}
        def sql(komut: str) -> None:
            done = subprocess.run([psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", komut], env=env, capture_output=True, text=True)
            assert done.returncode == 0, (done.stderr or "")[-400:]
        sql("CREATE ROLE mdorm_owner LOGIN PASSWORD 'lab-not-a-production-secret'")
        sql("CREATE ROLE mdorm_app LOGIN PASSWORD 'lab-not-a-production-secret'")
        sql("CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE")
        sql("GRANT mdorm_app TO mdorm_loader")
        sql("GRANT mdorm_loader TO mdorm_owner")
        sql("CREATE DATABASE mdorm_dev OWNER mdorm_bootstrap")
        sql("CREATE DATABASE mdorm_restore_owner OWNER mdorm_owner")
        for ad in ("mdorm_dev", "mdorm_restore_owner"):
            subprocess.run([psql, "-h", "127.0.0.1", "-p", str(port), "-U", "mdorm_bootstrap", "-d", ad, "-c", "CREATE EXTENSION IF NOT EXISTS pgcrypto; CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS unaccent; CREATE EXTENSION IF NOT EXISTS btree_gist;"], env=env, check=True)
        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        eski = os.environ.get("MDORM_DATABASE_URL_OWNER")
        kok = Path(__file__).resolve().parents[1]
        betik = str(kok / "deploy" / "sql" / "02_grant_app.sql")

        def grant(kullanici: str, veritabani: str, kip: str) -> None:
            args = [psql, "-h", "127.0.0.1", "-p", str(port), "-U", kullanici, "-d", veritabani, "-v", "ON_ERROR_STOP=1", "-v", f"mdorm_grant_database={veritabani}"]
            if kip:
                args.extend(["-v", f"mdorm_grant_mode={kip}"])
            args.extend(["-f", betik])
            done = subprocess.run(args, env=env, capture_output=True, text=True)
            assert done.returncode == 0, (done.stderr or "")[-500:]

        os.environ["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_bootstrap:lab-not-a-production-secret@127.0.0.1:{port}/mdorm_dev"
        try:
            command.upgrade(cfg, "head")
            sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
            with sahip.connect() as conn:
                kalan = conn.execute(text("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' AND p.prosecdef AND pg_get_userbyid(p.proowner) <> 'mdorm_owner'")).scalar()
            assert kalan == 0
            command.downgrade(cfg, "0047_kimlik_zarf")
            with sahip.connect() as conn:
                acik = conn.execute(
                    text(
                        """
                        SELECT proacl IS NULL OR EXISTS (
                          SELECT 1 FROM aclexplode(proacl) AS a
                          WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
                        )
                        FROM pg_proc WHERE proname = 'mdorm_giris_sayac'
                        """
                    )
                ).scalar()
            assert acik is False
            command.upgrade(cfg, "head")
            sahip.dispose()
            grant("mdorm_bootstrap", "mdorm_dev", "yerinde")
            grant("mdorm_owner", "mdorm_dev", "yerinde")
            os.environ["MDORM_DATABASE_URL_OWNER"] = f"postgresql+psycopg://mdorm_owner:lab-not-a-production-secret@127.0.0.1:{port}/mdorm_restore_owner"
            command.upgrade(cfg, "head")
            grant("mdorm_owner", "mdorm_restore_owner", "")
        finally:
            if eski is None:
                os.environ.pop("MDORM_DATABASE_URL_OWNER", None)
            else:
                os.environ["MDORM_DATABASE_URL_OWNER"] = eski
        app = create_engine(f"postgresql+psycopg://mdorm_app:lab-not-a-production-secret@127.0.0.1:{port}/mdorm_dev")
        with app.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO party (
                      id, code, party_type, title_raw, title_norm, country, grup_ici_note, status, version, data_class,
                      scope_firma, scope_sektor, source, valid_from, recorded_at, requested_by, requested_by_position
                    ) VALUES (
                      'p-super', 'BP-SUPER', 'TUZEL', 'Super', 'super', 'TR', 'not', 'TASLAK', 1, 'IC',
                      ARRAY['702'], ARRAY['04'], 'KULLANICI', CURRENT_DATE, now(), 'a', 'POZ'
                    )
                    """
                )
            )
            durum = conn.execute(text("SELECT durum FROM altin_yasam WHERE party_id = 'p-super'")).scalar()
        assert durum == "aday"
        app.dispose()
    finally:
        stop_postgres(pg_ctl, data)
        remove_socket_dir(sock_dir)
