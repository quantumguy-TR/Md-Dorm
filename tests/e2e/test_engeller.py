"""Kalıcı engel testleri. Kabul tutanağı değildir."""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text

from mdorm.validators import sentetik_kimlik
from tests.e2e.kurulum import komut, kurulum_koku
from tests.test_e2e import party_body, write
from tests.test_ilerleme_117 import _principal
from tests.test_ilerleme_123 import _katalog, _taraf
from tests.test_ilerleme_128 import _bearer


def test_b127_1_taslak_kapi_ve_onaysiz_kapi2(client):
    from mdorm.altin_aday import _istek

    koyuncu, _ = _taraf(client, "Engel Kapi Koyuncu", grup_ici=True)
    hedef, _ = _taraf(client, "Engel Kapi Hedef")
    _katalog(client)
    with client.app.state.session_factory() as session:
        _istek(session, _principal("POZ-MDM-UZMAN-01"))
        try:
            session.execute(
                text(
                    """
                    INSERT INTO contract_card (
                      id, code, party_a, party_b, karsi_taraf_id, type_code, status,
                      gate1, gate2, valid_from, version, requested_by, requested_by_position
                    ) VALUES (
                      'soz-engel-127', 'soz-engel-127', :k, :h, :k, 'SENTETIK', 'TASLAK',
                      'GECTI', 'GECTI', CURRENT_DATE, 1, :istek, 'POZ-MDM-UZMAN-01'
                    )
                    """
                ),
                {"k": koyuncu, "h": hedef, "istek": _principal("POZ-MDM-UZMAN-01").sub},
            )
            raise AssertionError("sahte kapi yazildi")
        except Exception as exc:
            assert "kart yazilamaz" in str(getattr(exc, "orig", exc))
        session.rollback()
    acik = client.post(
        "/v1/contracts",
        json={"code": "soz-engel-api", "party_a": koyuncu, "party_b": hedef, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "engel-127-ac"),
    )
    assert acik.status_code == 201, acik.text
    kapi = client.post(f"/v1/contracts/{acik.json()['id']}/gates/KAPI2", headers=_bearer(client, "POZ-MDM-KONTROL-01", "engel-127-k2"))
    assert kapi.status_code == 409 and kapi.json()["kod"] == "DORT_GOZ"


def test_b127_2_acl_sahibi_ve_grant_insert_yok():
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.connect() as conn:
        sahip_ad = conn.execute(text("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = 'mdorm_acl_kopya'")).scalar()
        ekle = conn.execute(
            text(
                """
                SELECT privilege_type FROM information_schema.role_table_grants
                WHERE grantee = 'mdorm_app' AND table_name = 'sentetik_kayit'
                """
            )
        ).scalars().all()
    assert sahip_ad == "mdorm_owner"
    assert "INSERT" not in set(ekle)
    metin = (os.path.dirname(__file__) and __import__("pathlib").Path(__file__).resolve().parents[2] / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    assert "GRANT SELECT, INSERT ON sentetik_kayit" not in metin
    sahip.dispose()


def test_b128_1_ve_b129_2_kurulum_komutu(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    kuru = komut(kok, "yukle", "--kuru")
    assert kuru.returncode == 0 and "Finans" in kuru.stdout
    yukle = komut(kok, "yukle")
    assert yukle.returncode == 0, yukle.stderr[-300:]
    temiz = komut(kok, "temizle")
    assert temiz.returncode == 0, temiz.stderr[-300:]


def test_b128_2_maske_ve_erisim(client):
    from mdorm.sentetik_yukle import yukleyici_oturum, yukle

    session = yukleyici_oturum()
    try:
        yukle(session)
        session.commit()
    finally:
        session.close()
    with client.app.state.session_factory() as session:
        kisi = session.execute(text("SELECT id FROM party WHERE title_raw = 'SENTETİK Kişi 01'")).scalar()
    for poz in ("POZ-MDM-UZMAN-01", "POZ-MDM-KONTROL-01"):
        api = client.get(f"/v1/parties/{kisi}", headers=write(client, poz))
        assert api.status_code == 200 and api.json()["maskelendi"] is True
        assert "SENTETIK-TCKN-" not in api.text
        client.post("/giris", data={"position_code": poz})
        sayfa = client.get(f"/anaveri/6/0/{kisi}")
        assert sayfa.status_code == 200
        assert "SENTETIK-TCKN-" not in sayfa.text
        assert "SENTETİK Kişi 01" not in sayfa.text
    kvkk = client.get(f"/v1/parties/{kisi}", headers=write(client, "POZ-KVKK-01"))
    assert kvkk.status_code == 200 and kvkk.json()["maskelendi"] is False
    with client.app.state.session_factory() as session:
        iz = session.execute(text("SELECT count(*) FROM access_audit WHERE object_ref = :r"), {"r": f"party:{kisi}"}).scalar()
    assert iz >= 2


def test_b129_1_uygulama_bayrak_yazamaz(client):
    govde = party_body(sentetik_kimlik("VKN", 92002))
    govde["payload"]["title_raw"] = "Gercek Bayrak Disi"
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "bayrak disi"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    with client.app.state.session_factory() as session:
        pid = session.execute(text("SELECT id FROM party WHERE title_raw = 'Gercek Bayrak Disi'")).scalar()
        reddedildi = False
        try:
            session.execute(text("INSERT INTO sentetik_kayit (tablo, kimlik) VALUES ('party', :id)"), {"id": pid})
        except Exception as exc:
            reddedildi = "permission denied" in str(getattr(exc, "orig", exc))
        session.rollback()
    assert reddedildi
    from mdorm.sentetik_yukle import temizle

    motor = create_engine = __import__("sqlalchemy").create_engine
    sahip = motor(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT count(*) FROM party WHERE id = :id"), {"id": pid}).scalar() == 1
    sahip.dispose()


def test_n1_kredi_uc_deger_422(client):
    for deger in ("1e140000", "1e-140000", "1e-20000"):
        govde = party_body(sentetik_kimlik("VKN", 93000 + abs(hash(deger)) % 1000))
        govde["payload"]["kredi_esik"] = deger
        yanit = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
        assert yanit.status_code == 422 and yanit.json()["kod"] == "BICIM", yanit.text


def test_n2_eski_gecti_hukuku_atlamaz(client):
    koyuncu, _ = _taraf(client, "Engel Eski Koyuncu", grup_ici=True)
    hedef, _ = _taraf(client, "Engel Eski Hedef")
    _katalog(client)
    acik = client.post(
        "/v1/contracts",
        json={"code": "soz-engel-n2", "party_a": koyuncu, "party_b": hedef, "type_code": "SENTETIK", "valid_from": "2026-01-01"},
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "engel-n2-ac"),
    )
    assert acik.status_code == 201, acik.text
    kart = acik.json()["id"]
    motor = __import__("sqlalchemy").create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with motor.begin() as conn:
        conn.execute(text("UPDATE contract_card SET gate1 = 'GECTI' WHERE id = :id"), {"id": kart})
    assert client.post(f"/v1/contracts/{kart}/onayla", headers=_bearer(client, "POZ-MDM-KONTROL-01", "engel-n2-onay")).status_code == 200
    kapi = client.post(f"/v1/contracts/{kart}/gates/KAPI2", headers=_bearer(client, "POZ-MDM-KONTROL-01", "engel-n2-k2"))
    assert kapi.status_code == 409
    motor.dispose()


def test_n3_temizlik_tam_kimlik(client):
    from mdorm.sentetik_yukle import temizle, yukleyici_oturum, yukle

    govde = party_body(sentetik_kimlik("VKN", 92003))
    govde["payload"]["title_raw"] = "SENTETİK ama bayraksiz"
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "bayraksiz ad"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    ).status_code == 200
    session = yukleyici_oturum()
    try:
        yukle(session)
        session.commit()
    finally:
        session.close()
    motor = __import__("sqlalchemy").create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with motor.begin() as conn:
        temizle(conn, onayla=True)
    with client.app.state.session_factory() as session:
        duran = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'SENTETİK ama bayraksiz'")).scalar()
        giden = session.execute(text("SELECT count(*) FROM party WHERE title_raw = 'SENTETİK Grup Şirketi 01'")).scalar()
    assert duran == 1 and giden == 0
    motor.dispose()


def _onayli_parti(client, unvan: str, sira: int) -> str:
    govde = party_body(sentetik_kimlik("VKN", sira))
    govde["payload"]["title_raw"] = unvan
    acik = client.post("/v1/change-requests", json=govde, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert acik.status_code == 201, acik.text
    gonder = client.post(f"/v1/change-requests/{acik.json()['id']}/submit", headers=write(client, "POZ-MDM-UZMAN-01"))
    assert gonder.status_code == 200, gonder.text
    karar = client.post(
        f"/v1/approvals/{gonder.json()['gorev']}/decision",
        json={"decision": "ONAY", "reason": "gercek onay"},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert karar.status_code == 200, karar.text
    with client.app.state.session_factory() as session:
        return session.execute(text("SELECT id FROM party WHERE title_raw = :u"), {"u": unvan}).scalar()


def test_b130_1_onayli_parti_isaretlenemez(client):
    from mdorm.altin_aday import _istek
    from mdorm.sentetik_yukle import temizle

    kimlikler = [_onayli_parti(client, f"Gercek Onayli Sirket {n}", 92110 + n) for n in (1, 2, 3)]
    assert all(kimlikler)
    aktor = _principal("POZ-MDM-UZMAN-01")
    with client.app.state.session_factory() as session:
        _istek(session, aktor)
        for pid in kimlikler:
            guncel = session.execute(
                text("UPDATE party SET title_raw = :ad, requested_by = :aktor WHERE id = :id AND status = 'AKTIF' AND approved_by IS NOT NULL"),
                {"ad": "SENTETİK saldırı", "aktor": aktor.sub, "id": pid},
            )
            assert guncel.rowcount == 1
            session.execute(text("SAVEPOINT saldiri"))
            try:
                session.execute(text("SELECT mdorm_sentetik_isaret('party', :id)"), {"id": pid})
                raise AssertionError("bayrak yazildi")
            except AssertionError:
                raise
            except Exception as exc:
                metin = str(getattr(exc, "orig", exc))
                assert "sentetik onayli" in metin or "permission denied" in metin
            session.execute(text("ROLLBACK TO SAVEPOINT saldiri"))
        session.commit()
    with client.app.state.session_factory() as session:
        _istek(session, aktor)
        for pid in kimlikler:
            session.execute(text("SAVEPOINT saldiri"))
            try:
                session.execute(text("SELECT mdorm_sentetik_isaret('party', :id)"), {"id": pid})
                raise AssertionError("bayrak yazildi")
            except AssertionError:
                raise
            except Exception as exc:
                metin = str(getattr(exc, "orig", exc))
                assert "sentetik onayli" in metin or "permission denied" in metin
            session.execute(text("ROLLBACK TO SAVEPOINT saldiri"))
        bayrak = session.execute(
            text("SELECT count(*) FROM sentetik_kayit WHERE tablo = 'party' AND kimlik = ANY(:ids)"),
            {"ids": kimlikler},
        ).scalar()
        once = {
            "parti": session.execute(text("SELECT count(*) FROM party WHERE id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "kimlik": session.execute(text("SELECT count(*) FROM party_identifier WHERE party_id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "yasam": session.execute(text("SELECT count(*) FROM altin_yasam WHERE party_id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "iz": session.execute(text("SELECT count(*) FROM altin_yasam_iz WHERE party_id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
        }
        session.rollback()
    assert bayrak == 0
    assert once["parti"] == 3 and once["kimlik"] >= 3 and once["yasam"] >= 3
    motor = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with motor.begin() as conn:
        temizle(conn, onayla=True)
    with client.app.state.session_factory() as session:
        sonra = {
            "parti": session.execute(text("SELECT count(*) FROM party WHERE id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "kimlik": session.execute(text("SELECT count(*) FROM party_identifier WHERE party_id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "yasam": session.execute(text("SELECT count(*) FROM altin_yasam WHERE party_id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "iz": session.execute(text("SELECT count(*) FROM altin_yasam_iz WHERE party_id = ANY(:ids)"), {"ids": kimlikler}).scalar(),
            "bayrak": session.execute(
                text("SELECT count(*) FROM sentetik_kayit WHERE tablo = 'party' AND kimlik = ANY(:ids)"),
                {"ids": kimlikler},
            ).scalar(),
        }
    assert sonra["parti"] == once["parti"]
    assert sonra["kimlik"] == once["kimlik"]
    assert sonra["yasam"] == once["yasam"]
    assert sonra["iz"] == once["iz"]
    assert sonra["bayrak"] == 0
    motor.dispose()


def test_katalog_baska_etiket_yuklemez(client):
    from mdorm.errors import MdormError
    from mdorm.sentetik_yukle import yukleyici_oturum, yukle

    motor = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with motor.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO configurable_value (list_code, value_code, label)
                VALUES ('SOZLESME_TURU', 'SENTETIK', 'Baska etiket')
                ON CONFLICT (list_code, value_code) DO UPDATE SET label = EXCLUDED.label
                """
            )
        )
    session = yukleyici_oturum()
    try:
        try:
            yukle(session)
            session.commit()
            raise AssertionError("yuk yazildi")
        except MdormError as exc:
            session.rollback()
            assert "başka etiketle" in exc.mesaj
    finally:
        session.close()
    with motor.connect() as conn:
        etiket = conn.execute(
            text("SELECT label FROM configurable_value WHERE list_code = 'SOZLESME_TURU' AND value_code = 'SENTETIK'")
        ).scalar()
    assert etiket == "Baska etiket"
    motor.dispose()


def test_yukle_temizle_yeniden_yukle(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    ilk = komut(kok, "yukle")
    assert ilk.returncode == 0, ilk.stderr[-400:]
    temiz = komut(kok, "temizle", "--onayla")
    assert temiz.returncode == 0, temiz.stdout[-400:] + temiz.stderr[-400:]
    ikinci = komut(kok, "yukle")
    assert ikinci.returncode == 0, ikinci.stdout[-400:] + ikinci.stderr[-400:]
    assert "yazilan\t0" not in ikinci.stdout
    assert "Traceback" not in ikinci.stderr


def test_b132_1_kimlik_takasi(client, tmp_path):
    """Kimlik takası: uygulama anahtarı yazamaz; yazılsa da gerçek satır temizlikte kalır."""
    from mdorm.sentetik_yukle import temizle

    kok = kurulum_koku(tmp_path)
    yuk = komut(kok, "yukle")
    assert yuk.returncode == 0, yuk.stdout[-400:] + yuk.stderr[-300:]
    with client.app.state.session_factory() as session:
        sentetik = session.execute(
            text(
                """
                SELECT id, code, title FROM training_catalog c
                 WHERE c.code LIKE 'SENTETIK-%'
                   AND NOT EXISTS (SELECT 1 FROM training_record r WHERE r.catalog_id = c.id)
                 ORDER BY c.code
                 LIMIT 1
                """
            )
        ).one()
        session.execute(
            text(
                """
                INSERT INTO training_catalog (
                  id, code, title, status, version, valid_from, recorded_at,
                  requested_by, requested_by_position
                ) VALUES (
                  'egt-gercek-132', 'GERCEK-EGT-132', 'Gercek Egitim', 'ONAYLI', 1, DATE '2026-01-01',
                  '2001-01-01 00:00:00+00', 'u-gercek-yazar', 'POZ-GERCEK'
                )
                """
            )
        )
        session.commit()
        reddedildi = False
        try:
            session.execute(
                text("UPDATE training_catalog SET id = 'egt-tmp-132', code = 'TMP-EGT-132' WHERE id = :z"),
                {"z": sentetik.id},
            )
            session.execute(
                text(
                    """
                    UPDATE training_catalog
                       SET id = :z, code = :kod, title = :ad
                     WHERE id = 'egt-gercek-132'
                    """
                ),
                {"z": sentetik.id, "kod": sentetik.code, "ad": sentetik.title},
            )
            session.commit()
        except Exception as exc:
            reddedildi = True
            metin = str(getattr(exc, "orig", exc))
            assert "kimlik yazilamaz" in metin
            session.rollback()
        assert reddedildi
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(
            text("UPDATE training_catalog SET id = 'egt-tmp-132', code = 'TMP-EGT-132' WHERE id = :z"),
            {"z": sentetik.id},
        )
        conn.execute(
            text(
                """
                UPDATE training_catalog
                   SET id = :z, code = :kod, title = :ad
                 WHERE id = 'egt-gercek-132'
                """
            ),
            {"z": sentetik.id, "kod": sentetik.code, "ad": sentetik.title},
        )
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
        kalan = conn.execute(
            text(
                """
                SELECT count(*) FROM training_catalog
                 WHERE requested_by = 'u-gercek-yazar'
                   AND recorded_at = '2001-01-01 00:00:00+00'
                """
            )
        ).scalar()
    assert kalan == 1
    sahip.dispose()


def test_b131_1_gercek_kimlik_yeniden_baglanmaz(client):
    from mdorm.altin_aday import _istek
    from mdorm.sentetik_yukle import temizle, yukleyici_oturum

    pid = _onayli_parti(client, "Gercek Cocuk Sirket", 92120)
    with client.app.state.session_factory() as session:
        deger = session.execute(
            text("SELECT id_value FROM party_identifier WHERE party_id = :id"),
            {"id": pid},
        ).scalar()
        once = session.execute(text("SELECT count(*) FROM party_identifier WHERE party_id = :id"), {"id": pid}).scalar()
        rol = session.execute(text("SELECT count(*) FROM party_role WHERE party_id = :id"), {"id": pid}).scalar()
    assert once >= 1 and deger
    with client.app.state.session_factory() as session:
        try:
            session.execute(text("UPDATE party_identifier SET party_id = 'baska-parti' WHERE party_id = :id"), {"id": pid})
            raise AssertionError("ebeveyn guncellendi")
        except AssertionError:
            raise
        except Exception as exc:
            assert "ebeveyn yazilamaz" in str(getattr(exc, "orig", exc))
            session.rollback()
    aktor = _principal("POZ-MDM-UZMAN-01")
    sid = "s-b131-cocuk"
    session = yukleyici_oturum()
    try:
        _istek(session, aktor)
        session.execute(text("SET LOCAL ROLE mdorm_loader"))
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, source,
                  valid_from, recorded_at, requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  :id, :kod, 'TUZEL', 'SENTETİK saldırı şirketi', 'SENTETİK SALDIRI ŞİRKETİ', 'TR', '',
                  'AKTIF', 1, 'IC', ARRAY['702'], ARRAY['04'], 'KULLANICI',
                  DATE '2026-01-01', now(), :aktor, 'POZ-MDM-UZMAN-01', :aktor, 'POZ-MDM-UZMAN-01'
                )
                """
            ),
            {"id": sid, "kod": sid, "aktor": aktor.sub},
        )
        session.execute(text("SELECT mdorm_sentetik_isaret('party', :id)"), {"id": sid})
        session.commit()
    finally:
        session.close()
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(text("UPDATE party_identifier SET party_id = :s WHERE party_id = :m"), {"s": sid, "m": pid})
        temizle(conn, onayla=True)
        kalan = conn.execute(text("SELECT count(*) FROM party_identifier WHERE id_value = :d"), {"d": deger}).scalar()
    assert kalan == 1
    assert rol >= 0
    sahip.dispose()


def test_b131_2_cakisan_ekleme_yetkiyi_silmez(client):
    from mdorm.altin_aday import _istek
    from mdorm.sentetik_yukle import temizle

    pid = _onayli_parti(client, "Gercek Yetki Sirket", 92121)
    yetki = "ra-b131-gercek"
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO representation_authority (
                  id, company_party_id, valid_from, signature_mode, basis_ref, basis_hash,
                  source_version, scope_note, scope_firma, scope_sektor, created_by, created_at
                ) VALUES (
                  :id, :party, now(), 'TEK', 'GERCEK-DAYANAK', :ozet,
                  '1', '', ARRAY['702'], ARRAY['04'], 'u-gercek-yazar', now()
                )
                """
            ),
            {"id": yetki, "party": pid, "ozet": "ab" * 32},
        )
        session.commit()
    aktor = _principal("POZ-MDM-UZMAN-01")
    with client.app.state.session_factory() as session:
        _istek(session, aktor)
        session.execute(
            text(
                """
                INSERT INTO representation_authority
                SELECT * FROM representation_authority WHERE id = :id
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {"id": yetki},
        )
        session.execute(
            text("UPDATE representation_authority SET basis_ref = 'SENTETIK-SALDIRI', created_by = :aktor WHERE id = :id"),
            {"id": yetki, "aktor": aktor.sub},
        )
        try:
            session.execute(text("SELECT mdorm_sentetik_isaret('representation_authority', :id)"), {"id": yetki})
            raise AssertionError("yetki isaretlendi")
        except AssertionError:
            raise
        except Exception as exc:
            metin = str(getattr(exc, "orig", exc))
            assert "permission denied" in metin or "sentetik onayli" in metin
            session.rollback()
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
        kalan = conn.execute(text("SELECT count(*) FROM representation_authority WHERE id = :id"), {"id": yetki}).scalar()
    assert kalan == 1
    sahip.dispose()
