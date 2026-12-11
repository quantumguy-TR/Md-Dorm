"""0.1.120 kimlik, sözleşme kanıtı ve okuma rolleri. Sentetik kullanıcı. Düz numara yoktur."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.test_altin_aday_101 import _baslik
from tests.test_ilerleme_117 import _aday, _principal, _yon


def _cerez(yanit) -> str:
    return yanit.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def _giris(client, username: str, password: str) -> tuple[dict, dict]:
    client.cookies.clear()
    yanit = client.post("/v1/giris", json={"username": username, "password": password})
    assert yanit.status_code == 200, yanit.text
    cerez = _cerez(yanit)
    client.cookies.set("mdorm_oturum", cerez)
    return {"X-CSRF-Token": yanit.json()["csrf"], "Idempotency-Key": username + "-istek"}, {"mdorm_oturum": cerez}


def test_yerel_ve_oidc_dort_goz_app_user_eklemez(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.120", "parola-bt-120xx", "bt", must_change=False)
        kasa = create_user(session, "kvkk.kasa.120", "parola-kasa-120x", "kvkk", must_change=False)
        session.commit()
    bt_h, bt_c = _giris(client, "bt.120", "parola-bt-120xx")
    kasa_h, kasa_c = _giris(client, "kvkk.kasa.120", "parola-kasa-120x")
    ilk = {}
    for ad, rol in (("steward.120a", "veri_yonetimi"), ("steward.120b", "veri_yonetimi"), ("kvkk.120a", "kvkk"), ("kvkk.120b", "kvkk")):
        client.cookies.set("mdorm_oturum", bt_c["mdorm_oturum"])
        ekle = client.post(
            "/v1/kullanicilar",
            json={"username": ad, "rol": rol, "teslim_alan": kasa, "kapsam": [{"sektor": "tum", "firma": "tum"}]},
            headers={**bt_h, "Idempotency-Key": "bt-120-" + ad},
        )
        assert ekle.status_code == 201, ekle.text
        assert "bilet" not in ekle.json()
        client.cookies.set("mdorm_oturum", kasa_c["mdorm_oturum"])
        al = client.post(
            f"/v1/kullanicilar/zarf/{ekle.json()['zarf_id']}/al",
            headers={**kasa_h, "Idempotency-Key": "al-120-" + ad},
        )
        assert al.status_code == 200, al.text
        ilk[ad] = al.json()["gecici"]
    bir_h, bir_c = _giris(client, "steward.120a", ilk["steward.120a"])
    degis = client.post("/v1/hesap/sifre", json={"password": "parola-steward-a"}, headers=bir_h, cookies=bir_c)
    assert degis.status_code == 200, degis.text
    bir_h, bir_c = _giris(client, "steward.120a", "parola-steward-a")
    bugun = datetime.now(timezone.utc).date().isoformat()
    govde = {
        "sirket_kodu": "702",
        "islem_turu": "odeme",
        "kanal": "servis",
        "tutar_esik": "80",
        "para_birimi": "TRY",
        "gecerli_bas": bugun,
        "gecerli_son": bugun,
    }
    oneri = client.post("/api/v1/taraf/istisna", json=govde, headers=bir_h, cookies=bir_c)
    assert oneri.status_code == 200, oneri.text
    iki_h, iki_c = _giris(client, "steward.120b", ilk["steward.120b"])
    client.post("/v1/hesap/sifre", json={"password": "parola-steward-b"}, headers=iki_h, cookies=iki_c)
    iki_h, iki_c = _giris(client, "steward.120b", "parola-steward-b")
    onay = client.post(
        f"/api/v1/taraf/istisna/{oneri.json()['kural_id']}/onay",
        json={"surum": 1},
        headers=iki_h,
        cookies=iki_c,
    )
    assert onay.status_code == 200 and onay.json()["durum"] == "YAYINDA"
    k1_h, k1_c = _giris(client, "kvkk.120a", ilk["kvkk.120a"])
    client.post("/v1/hesap/sifre", json={"password": "parola-kvkk-aaa"}, headers=k1_h, cookies=k1_c)
    k1_h, k1_c = _giris(client, "kvkk.120a", "parola-kvkk-aaa")
    dayanak = client.post(
        "/api/v1/taraf/izleme/dayanak",
        json={"metin": "Yerel sentetik yasal dayanak"},
        headers=k1_h,
        cookies=k1_c,
    )
    assert dayanak.status_code == 200, dayanak.text
    k2_h, k2_c = _giris(client, "kvkk.120b", ilk["kvkk.120b"])
    client.post("/v1/hesap/sifre", json={"password": "parola-kvkk-bbb"}, headers=k2_h, cookies=k2_c)
    k2_h, k2_c = _giris(client, "kvkk.120b", "parola-kvkk-bbb")
    yayin = client.post(
        f"/api/v1/taraf/izleme/dayanak/{dayanak.json()['dayanak_id']}/onay",
        headers=k2_h,
        cookies=k2_c,
    )
    assert yayin.status_code == 200 and yayin.json()["durum"] == "YAYINDA"
    with client.app.state.session_factory() as session:
        yerel = session.execute(text("SELECT count(*) FROM app_user WHERE username LIKE 'steward.120%' OR username LIKE 'kvkk.120%'")).scalar()
    assert yerel == 4


def test_uygulama_rolu_sahte_aktivasyon_ve_kimlik_yazamaz(client):
    party = _aday(client, key="sahte-aday")
    with client.app.state.session_factory() as session:
        session.execute(text("SET lock_timeout = '8s'"))
        session.execute(text("SET statement_timeout = '20s'"))
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    INSERT INTO app_user (id, username, password_hash, roles, position_code, active, must_change_password, created_at)
                    VALUES ('sahte-120', 'sahte.120', 'yok', ARRAY['VERI_YONETIMI'], 'POZ', true, false, now())
                    """
                )
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    INSERT INTO izleme_kvkk_dayanak (id, metin, gecerli, kaydeden, kayit, oneren, durum)
                    VALUES ('d-120', 'metin metin', false, 'sahte', now(), 'sahte', 'ONAY_BEKLIYOR')
                    """
                )
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(text("UPDATE party SET approved_by = 'sahte-onay' WHERE id = :id"), {"id": party})
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(text("SELECT mdorm_sozlesme_bagla(:p, 'soz-sahte', 'org-1', 'aday-sahte', now())"), {"p": party})
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    SELECT mdorm_yasam_gec(:p, 'aktif', 'sahte', 'POZ', 'neden', 'clm_altin_onay', 'k', now())
                    """
                ),
                {"p": party},
            )
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(text("SELECT mdorm_istisna_yayinla('yok', 1, 'sahte')"))
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(text("SELECT mdorm_dayanak_yayinla('yok', 'sahte')"))
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    """
                    SELECT mdorm_yasam_iz('p', 'yok', 'aday', 'a', 'p', 'n', 'k', now())
                    """
                )
            )
        session.rollback()
        # W-145-6: ürün TEMP yetkisi istemez. Kurulum yalnız CONNECT verdiyse gölge tablo hiç kurulamaz;
        # saldırı yolu kapalıdır ve bu da geçerli sonuçtur. TEMP varsa gölge tablonun okunmadığı sınanır.
        try:
            with session.begin_nested():
                session.execute(text("CREATE TEMP TABLE app_user (id text PRIMARY KEY) ON COMMIT DROP"))
        except DBAPIError as exc:
            assert getattr(exc.orig, "sqlstate", None) == "42501", exc
            session.rollback()
            return
        from mdorm.altin_aday import _istek

        _istek(session, _principal())
        session.execute(text("SELECT mdorm_kimlik_isle()"))
        assert session.execute(text("SELECT count(*) FROM pg_temp.app_user")).scalar() == 0
        kayit = session.execute(
            text("SELECT id FROM public.app_user WHERE kimlik_konu = 'u-dev-steward'")
        ).scalar()
        assert kayit and kayit.startswith("oidc:")
        session.rollback()


def test_hukuk_ve_clm_finans_alansiz_okur_karar_engel(client):
    party = _aday(client, key="okuma-aday")
    yaz = client.post(
        f"/api/v1/taraf/{party}/sirket-kodu",
        json={"sirket_kodu": "702", "vade_gun": 15, "kredi_limit": "9", "para_birimi": "TRY", "erp_hesap": "ERP-GIZLI"},
        headers=_yon(client, key="sirket-120"),
    )
    assert yaz.status_code == 200, yaz.text
    for poz in ("POZ-HUKUK-702", "POZ-SVC-CLM-702"):
        yasam = client.get(f"/api/v1/taraf/{party}/yasam", headers=_baslik(client, pozisyon=poz, key=poz + "-yasam"))
        assert yasam.status_code == 200 and yasam.json()["durum"] == "aday", yasam.text
        kapi = client.post(
            f"/api/v1/taraf/{party}/islem-kapi",
            json={"islem": "fatura", "kanal": "perakende", "tutar": "3", "para_birimi": "TRY", "sirket_kodu": "702"},
            headers=_baslik(client, pozisyon=poz, key=poz + "-kapi"),
        )
        assert kapi.status_code == 200 and kapi.json()["uygun"] is False and kapi.json()["kod"] == "DURUM"
        liste = client.get(f"/api/v1/taraf/{party}/sirket-kodu", headers=_baslik(client, pozisyon=poz, key=poz + "-sirket"))
        assert liste.status_code == 200, liste.text
        kayit = liste.json()["kayitlar"][0]
        assert kayit["vade_gun"] is None and kayit["kredi_limit"] is None and kayit["erp_hesap"] is None and kayit["iban"] is None
    karar = client.post(
        "/v1/decide",
        json={
            "decision_key": "ALTIN_KAPI",
            "transaction": {"system": "sentetik", "type": "fatura", "ref": "SENTETIK-120", "at": "2026-11-30T10:00:00+00:00"},
            "context": {},
            "facts": {"altin_party_id": party, "altin_islem": "fatura"},
        },
        headers=_baslik(client, pozisyon="POZ-SVC-NEXUS", key="nexus-karar"),
    )
    assert karar.status_code == 200, karar.text
    assert karar.json()["outcome"] == "KESIN_ENGEL"


def test_fonksiyon_sahibi_ve_arama_yolu(client):
    with client.app.state.session_factory() as session:
        satir = session.execute(
            text(
                """
                SELECT pg_get_userbyid(proowner) AS sahip, proconfig
                FROM pg_proc
                WHERE proname = 'mdorm_yasam_gec'
                """
            )
        ).one()
    assert satir.sahip == "mdorm_owner"
    assert satir.proconfig and any("search_path=pg_catalog, public, pg_temp" in item for item in satir.proconfig)
