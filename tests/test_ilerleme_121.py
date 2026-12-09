"""0.1.121 pasif kimlik, parola zarfı, sözleşme bağı ve olay kilidi."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from tests.test_ilerleme_117 import _aday, _principal, _sozlesme, _yon
from tests.test_ilerleme_120 import _giris


def test_pasif_oidc_ve_yerel_giris_kapali(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.121", "parola-bt-121xx", "bt", must_change=False)
        create_user(session, "yazar.121", "parola-yazar-121", "yazar", must_change=False)
        session.commit()
    ilk = client.get("/api/v1/taraf/yok-121/yasam", headers=_yon(client, key="oidc-ilk"))
    assert ilk.status_code == 404
    with client.app.state.session_factory() as session:
        kayit = session.execute(
            text("SELECT id, active, kimlik_kaynak FROM app_user WHERE kimlik_konu = 'u-dev-steward'")
        ).one()
    assert kayit.id.startswith("oidc:") and kayit.kimlik_kaynak == "oidc" and kayit.active is True
    bt_h, _ = _giris(client, "bt.121", "parola-bt-121xx")
    kapat = client.post(
        f"/v1/kullanicilar/{kayit.id}/durum",
        json={"active": False},
        headers={**bt_h, "Idempotency-Key": "kapat-121"},
    )
    assert kapat.status_code == 200, kapat.text
    tekrar = client.get("/api/v1/taraf/yok-121/yasam", headers=_yon(client, key="oidc-pasif"))
    assert tekrar.status_code == 403 and tekrar.json()["kod"] == "PASIF"
    yine = client.get("/api/v1/taraf/yok-121/yasam", headers=_yon(client, key="oidc-pasif-2"))
    assert yine.status_code == 403 and yine.json()["kod"] == "PASIF"
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT active FROM app_user WHERE id = :id"), {"id": kayit.id}).scalar() is False
        yazar = session.execute(text("SELECT id FROM app_user WHERE username = 'yazar.121'")).scalar()
    client.post(f"/v1/kullanicilar/{yazar}/durum", json={"active": False}, headers={**bt_h, "Idempotency-Key": "yazar-kapat"})
    bir = client.post("/v1/giris", json={"username": "yazar.121", "password": "parola-yazar-121"})
    iki = client.post("/v1/giris", json={"username": "yazar.121", "password": "parola-yazar-121"})
    assert bir.status_code == 401 and iki.status_code == 401


def test_ayricalikli_parola_acan_gorme(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.zarf", "parola-bt-zarfxx", "bt", must_change=False)
        teslim = create_user(session, "kvkk.zarf", "parola-kvkk-zarf", "kvkk", must_change=False)
        session.commit()
    bt_h, _ = _giris(client, "bt.zarf", "parola-bt-zarfxx")
    ekle = client.post(
        "/v1/kullanicilar",
        json={"username": "steward.zarf", "rol": "veri_yonetimi", "teslim_alan": teslim, "kapsam": [{"sektor": "tum", "firma": "tum"}]},
        headers={**bt_h, "Idempotency-Key": "zarf-ac"},
    )
    assert ekle.status_code == 201, ekle.text
    govde = ekle.json()
    assert "bilet" not in govde and "gecici" not in govde and govde["teslim_alan"] == teslim
    kendi = client.post(f"/v1/kullanicilar/zarf/{govde['zarf_id']}/al", headers={**bt_h, "Idempotency-Key": "zarf-bt"})
    assert kendi.status_code == 403 and kendi.json()["kod"] == "GOREV"
    kvkk_h, _ = _giris(client, "kvkk.zarf", "parola-kvkk-zarf")
    al = client.post(f"/v1/kullanicilar/zarf/{govde['zarf_id']}/al", headers={**kvkk_h, "Idempotency-Key": "zarf-al"})
    assert al.status_code == 200 and len(al.json()["gecici"]) >= 12
    ikinci = client.post(f"/v1/kullanicilar/zarf/{govde['zarf_id']}/al", headers={**kvkk_h, "Idempotency-Key": "zarf-yok"})
    assert ikinci.status_code == 403


def test_oidc_ve_yerel_kimlik_ayri(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        yerel = create_user(session, "yerel.121", "parola-yerel-121", "yazar", must_change=False)
        session.commit()
    token = client.app.state.tokens.issue(
        {
            "sub": yerel,
            "position_code": "POZ-KVKK-01",
            "position_title": "Catisma",
            "roles": ["KVKK_SORUMLUSU"],
            "sektor": ["tum"],
            "firma": ["tum"],
        },
        "csrf",
    )
    yanit = client.get("/api/v1/taraf/yok-catisma/yasam", headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "catisma"})
    assert yanit.status_code in {403, 404}
    with client.app.state.session_factory() as session:
        yerel_satir = session.execute(text("SELECT kimlik_kaynak FROM app_user WHERE id = :id"), {"id": yerel}).scalar()
        oidc = session.execute(text("SELECT id, kimlik_kaynak FROM app_user WHERE kimlik_konu = :k"), {"k": yerel}).one()
    assert yerel_satir == "yerel"
    assert oidc.kimlik_kaynak == "oidc" and oidc.id.startswith("oidc:") and oidc.id != yerel


def test_dogrudan_yayin_ve_olay_yok(client):
    with client.app.state.session_factory() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("UPDATE app_user SET active = false WHERE username = 'yok'"))
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    INSERT INTO istisna_kural (
                      id, surum, sirket_kodu, islem_turu, kanal, tutar_esik, para_birimi,
                      gecerli_bas, gecerli_son, durum, oneren, onaylayan, olusturma
                    ) VALUES (
                      'k121', 1, '702', 'fatura', 'perakende', 1, 'TRY', CURRENT_DATE, CURRENT_DATE,
                      'YAYINDA', 'a', 'b', now()
                    )
                    """
                )
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    INSERT INTO altin_yasam_iz (id, party_id, onceki, yeni, aktor, pozisyon, neden, kaynak, zaman)
                    VALUES ('iz121', 'p', 'yok', 'aktif', 'a', 'p', 'n', 'oturum', now())
                    """
                )
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    INSERT INTO olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
                    VALUES ('o121', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:p', '{}', 'BEKLIYOR', 0, now(), now())
                    """
                )
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    SELECT mdorm_olay_koy('o122', 'com.koyuncu.mdorm.taraf.aktiflesti', 'party:p', '{}'::jsonb, now())
                    """
                )
            )
        session.rollback()


def test_baska_taraf_karti_aktivasyonu_red(client):
    party = _aday(client, key="kart-121")
    diger = _aday(client, key="kart-diger")
    with client.app.state.session_factory() as session:
        _sozlesme(session, party, "soz-121", _principal())
        from tests.db_sahip import sahip_yaz

        sahip_yaz(
            "UPDATE contract_card SET party_a = :diger, party_b = :diger WHERE id = 'soz-121'",
            {"diger": diger},
        )
        from mdorm.ilerleme import clm_onay_aktiflestir
        from mdorm.errors import MdormError

        with pytest.raises(MdormError) as yakalanan:
            clm_onay_aktiflestir(session, _principal(), party, "soz-121", datetime.now(timezone.utc))
        assert yakalanan.value.kod == "AKTIVASYON"
        session.rollback()


def test_bilet_uyusmazligi_403(client):
    owner = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with owner.begin() as conn:
        eski = conn.execute(text("SELECT gizli FROM mdorm_bilet WHERE tek")).scalar()
        conn.execute(text("UPDATE mdorm_bilet SET gizli = :g WHERE tek"), {"g": "b" * 32})
    try:
        yanit = client.get("/api/v1/taraf/yok-bilet/yasam", headers=_yon(client, key="bilet-121"))
        assert yanit.status_code == 403 and yanit.json()["kod"] == "BILET"
    finally:
        with owner.begin() as conn:
            conn.execute(text("UPDATE mdorm_bilet SET gizli = :g WHERE tek"), {"g": eski})
        owner.dispose()


def test_iz_kaynagi_oidc(client):
    party = _aday(client, key="kaynak-121")
    with client.app.state.session_factory() as session:
        _sozlesme(session, party, "soz-kaynak", _principal())
        from mdorm.ilerleme import clm_onay_aktiflestir

        clm_onay_aktiflestir(session, _principal(), party, "soz-kaynak", datetime.now(timezone.utc))
        session.commit()
    askida = client.post(
        f"/api/v1/taraf/{party}/yasam",
        json={"durum": "askida", "neden": "iz kaynak"},
        headers=_yon(client, key="kaynak-aski"),
    )
    assert askida.status_code == 200, askida.text
    with client.app.state.session_factory() as session:
        kaynak = session.execute(
            text("SELECT kaynak FROM altin_yasam_iz WHERE party_id = :id AND yeni = 'askida'"),
            {"id": party},
        ).scalar()
        ilk = session.execute(
            text("SELECT kaynak FROM altin_yasam_iz WHERE party_id = :id AND neden = 'ilk yasam satiri'"),
            {"id": party},
        ).scalar()
    assert kaynak == "oidc"
    assert ilk == "sistem"
