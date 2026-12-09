"""0.1.98: öznitelik değeri kapsamı, red yolu, kilit ve doğrulama."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text

from mdorm.config import get_settings
from mdorm.main import create_app
from mdorm.party import utcnow
from mdorm.security import fixture_by_position
from fastapi.testclient import TestClient


def _baslik(client, pozisyon: str) -> dict:
    from ulid import ULID

    token = client.app.state.tokens.issue(fixture_by_position(pozisyon), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def _party(session, party_id: str, sektor: str, firma: str) -> None:
    raw = fixture_by_position("POZ-MDM-UZMAN-01")
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
              data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
              requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :id, 'TUZEL', 'Sentetik Taraf', 'sentetik taraf', 'TR', false, 'sentetik', 'AKTIF', 1,
              'IC', ARRAY[:firma], ARRAY[:sektor], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "firma": firma, "sektor": sektor, "now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
    )
    session.commit()


def _yayin(client, ad: str) -> str:
    acik = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": ad, "tip": "tam_sayi", "zorunlu": True},
    )
    assert acik.status_code == 202, acik.text
    yayin = client.post(f"/v1/oznitelikler/{acik.json()['id']}/yayin", headers=_baslik(client, "POZ-MDM-KONTROL-01"), json={})
    assert yayin.status_code == 200, yayin.text
    return acik.json()["id"]


def test_deger_kapsam_varlik_ve_iz(client):
    with client.app.state.session_factory() as session:
        _party(session, "p-098-ici", "04", "702")
        _party(session, "p-098-dis", "01", "701")
    kimlik = _yayin(client, "Sentetik kapsam notu")
    yazildi = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-ici", "deger": 12},
    )
    assert yazildi.status_code == 201, yazildi.text
    dis = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-02"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-ici", "deger": 3},
    )
    assert dis.status_code == 404 and dis.json()["kod"] == "YOK"
    # 0.1.98: görünmeyen kayıt yazması da 404. Çapraz çift ayrı testte 403.
    yok = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "yok-098", "deger": 3},
    )
    assert yok.status_code == 404
    tur = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "hayal", "varlik_id": "p-098-ici", "deger": 3},
    )
    assert tur.status_code == 422 and tur.json()["kod"] == "BICIM"
    okuyan = client.get(
        "/v1/oznitelik-degerleri",
        params={"varlik_turu": "party", "varlik_id": "p-098-ici"},
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
    )
    assert okuyan.status_code == 200 and okuyan.json()["degerler"][0]["deger_metin"] == "12"
    gizli = client.get(
        "/v1/oznitelik-degerleri",
        params={"varlik_turu": "party", "varlik_id": "p-098-ici"},
        headers=_baslik(client, "POZ-MDM-UZMAN-02"),
    )
    assert gizli.status_code == 404
    with client.app.state.session_factory() as session:
        iz = session.execute(
            text("SELECT detail FROM audit_log WHERE action = 'OZNITELIK_DEGER' ORDER BY seq DESC LIMIT 1")
        ).scalar()
    assert iz["eski"] is None and iz["yeni"] == "12"
    tekrar = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-ici", "deger": 20},
    )
    assert tekrar.status_code == 201
    with client.app.state.session_factory() as session:
        iz = session.execute(
            text("SELECT detail FROM audit_log WHERE action = 'OZNITELIK_DEGER' ORDER BY seq DESC LIMIT 1")
        ).scalar()
    assert iz["eski"] == "12" and iz["yeni"] == "20"


def test_red_yolu_adi_yeniden_acar_ve_gorev_durumu(client):
    acik = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-CIFT-01"),
        json={"alan_ad": "Finans", "ad": "Sentetik red notu", "tip": "metin", "zorunlu": False},
    )
    assert acik.status_code == 202, acik.text
    gorev = acik.json()["gorev"]
    kendi = client.post(
        f"/v1/approvals/{gorev}/decision",
        headers=_baslik(client, "POZ-MDM-CIFT-01"),
        json={"decision": "IADE", "reason": "gerekce var"},
    )
    assert kendi.status_code == 403 and kendi.json()["kod"] == "DORT_GOZ"
    red = client.post(
        f"/v1/approvals/{gorev}/decision",
        headers=_baslik(client, "POZ-MDM-KONTROL-01"),
        json={"decision": "IADE", "reason": "belge disi"},
    )
    assert red.status_code == 200 and red.json()["gorev_durumu"] == "REDDEDILDI"
    with client.app.state.session_factory() as session:
        durum = session.execute(text("SELECT status FROM approval_task WHERE id = :id"), {"id": gorev}).scalar()
    assert durum == "REDDEDILDI"
    yeniden = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "Sentetik red notu", "tip": "metin", "zorunlu": False},
    )
    assert yeniden.status_code == 202, yeniden.text


def test_yayin_kilit_ve_deger_guncellemesi_uygulama_rolune_kapali(client):
    url = os.environ["MDORM_TEST_DATABASE_URL"]
    engine = create_engine(url)
    with pytest.raises(Exception):
        with engine.begin() as conn:
            conn.execute(text("UPDATE oznitelik_tanimi SET durum = 'IADE' WHERE kaynak = 'belge'"))
    kimlik = _yayin(client, "Sentetik kilit notu")
    with client.app.state.session_factory() as session:
        _party(session, "p-098-kilit", "04", "702")
    yazildi = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-kilit", "deger": 4},
    )
    assert yazildi.status_code == 201, yazildi.text
    with pytest.raises(Exception):
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE oznitelik_deger SET deger_metin = '9' WHERE id = :id"),
                {"id": yazildi.json()["id"]},
            )
    engine.dispose()


def test_bicim_nul_tip_ve_yasak_anahtar(client):
    nul = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "not\x00", "tip": "metin", "zorunlu": False},
    )
    assert nul.status_code == 422
    uzun = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "a" * 201, "tip": "metin", "zorunlu": False},
    )
    assert uzun.status_code == 422 and uzun.json()["kod"] == "BICIM"
    prm = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "PRM-LIM-01", "tip": "metin", "zorunlu": False},
    )
    assert prm.status_code == 422 and prm.json()["kod"] == "PARAMETRE"
    vkn = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"VKN": "123", "alan_ad": "Finans", "ad": "duz ad", "tip": "metin", "zorunlu": False},
    )
    assert vkn.status_code == 422 and vkn.json()["kod"] == "PARAMETRE"
    kimlik = _yayin(client, "Sentetik bicim notu")
    with client.app.state.session_factory() as session:
        _party(session, "p-098-bicim", "04", "702")
    metin_sayi = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-bicim", "deger": "12"},
    )
    assert metin_sayi.status_code == 422
    dev = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-bicim", "deger": 10**12},
    )
    assert dev.status_code == 422
    tarih = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "Sentetik tarih notu", "tip": "tarih", "zorunlu": True},
    )
    assert tarih.status_code == 202, tarih.text
    client.post(f"/v1/oznitelikler/{tarih.json()['id']}/yayin", headers=_baslik(client, "POZ-MDM-KONTROL-01"), json={})
    bozuk = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": tarih.json()["id"], "varlik_turu": "party", "varlik_id": "p-098-bicim", "deger": "2026-11-23T00:00:00"},
    )
    assert bozuk.status_code == 422
    nul_deger = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": tarih.json()["id"], "varlik_turu": "party", "varlik_id": "p-098-bicim", "deger": "2026-11-23\x00"},
    )
    assert nul_deger.status_code == 422


def test_capraz_cift_yazilamaz_okunur(client):
    with client.app.state.session_factory() as session:
        raw = fixture_by_position("POZ-MDM-UZMAN-01")
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
                  data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
                  requested_by, requested_by_position, approved_by, approved_by_position
                ) VALUES (
                  'p-098-capraz', 'p-098-capraz', 'TUZEL', 'Ortak Taraf', 'ortak taraf', 'TR', false, 'sentetik', 'AKTIF', 1,
                  'IC', ARRAY['701','702'], ARRAY['04','01'], '', 'KULLANICI', '2026-01-01', :now,
                  :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
                )
                """
            ),
            {"now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
        )
        session.commit()
    kimlik = _yayin(client, "Sentetik capraz notu")
    yaz = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party", "varlik_id": "p-098-capraz", "deger": 1},
    )
    assert yaz.status_code == 403 and yaz.json()["kod"] == "KAPSAM"


def test_nul_uc_yer_strict_ad_ve_yasak_kelime(client):
    alan = client.get("/v1/oznitelikler", params={"alan_ad": "Finans\x00"}, headers=_baslik(client, "POZ-MDM-UZMAN-01"))
    assert alan.status_code == 422
    yayin = client.post("/v1/oznitelikler/abc%00/yayin", headers=_baslik(client, "POZ-MDM-KONTROL-01"), json={})
    assert yayin.status_code == 422
    deger = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": "abc\x00", "varlik_turu": "party", "varlik_id": "x", "deger": 1},
    )
    assert deger.status_code == 422
    sayi = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": 12, "tip": "metin", "zorunlu": False},
    )
    assert sayi.status_code == 422 and sayi.json()["kod"] == "BICIM"
    for ad in ("Eşik", "EŞİK", "Ödeme matrisi", "ＰＲＭ", "Grup VKN", "limit_esik"):
        red = client.post(
            "/v1/oznitelikler",
            headers=_baslik(client, "POZ-MDM-UZMAN-01"),
            json={"alan_ad": "Finans", "ad": ad, "tip": "metin", "zorunlu": False},
        )
        assert red.status_code == 422 and red.json()["kod"] == "PARAMETRE", ad


def test_ad_norm_tekil_ve_kirpma_tutarli(client):
    ilk = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "Benzersiz Ad", "tip": "metin", "zorunlu": False},
    )
    assert ilk.status_code == 202, ilk.text
    ikinci = client.post(
        "/v1/oznitelikler",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"alan_ad": "Finans", "ad": "benzersiz ad", "tip": "metin", "zorunlu": False},
    )
    assert ikinci.status_code == 409 and ikinci.json()["kod"] == "MUKERRER"
    with client.app.state.session_factory() as session:
        _party(session, "p-098-kirp", "04", "702")
    kimlik = _yayin(client, "Sentetik kirpma notu")
    yaz = client.post(
        "/v1/oznitelik-degerleri",
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
        json={"oznitelik_id": kimlik, "varlik_turu": "party ", "varlik_id": " p-098-kirp", "deger": 8},
    )
    assert yaz.status_code == 201, yaz.text
    oku = client.get(
        "/v1/oznitelik-degerleri",
        params={"varlik_turu": " party", "varlik_id": "p-098-kirp "},
        headers=_baslik(client, "POZ-MDM-UZMAN-01"),
    )
    assert oku.status_code == 200 and oku.json()["degerler"][0]["deger_metin"] == "8"


def test_yayin_dogrudan_eklenemez(client):
    with pytest.raises(Exception):
        with client.app.state.session_factory() as session:
            session.execute(
                text(
                    """
                    INSERT INTO oznitelik_tanimi (
                      id, alan_karti_id, ad, ad_norm, tip, zorunluluk, dogrulama, kaynak, durum, surum,
                      talep_eden, talep_pozisyon, created_at
                    ) VALUES (
                      'dogrudan-099', 'av2-01', 'Dogrudan', 'dogrudan', 'metin', 'istege_bagli', 'yok',
                      'talep', 'YAYIN', 1, 'biri', 'POZ', CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            session.commit()


def test_karar_ucunda_hiz(clean):
    settings = get_settings().model_copy(update={"clm_rate_per_minute": 1})
    app = create_app(settings)
    with TestClient(app) as client:
        ilk = client.post(
            "/v1/approvals/yok/decision",
            headers=_baslik(client, "POZ-MDM-KONTROL-01"),
            json={"decision": "IADE", "reason": "yok kayit"},
        )
        ikinci = client.post(
            "/v1/approvals/yok/decision",
            headers=_baslik(client, "POZ-MDM-KONTROL-01"),
            json={"decision": "IADE", "reason": "yok kayit"},
        )
    assert ilk.status_code != 429
    assert ikinci.status_code == 429 and ikinci.json()["kod"] == "HIZ"
    app.state.engine.dispose()


def test_yazma_hizi_diger_sinirla_ayni(clean):
    settings = get_settings().model_copy(update={"clm_rate_per_minute": 1})
    app = create_app(settings)
    with TestClient(app) as client:
        ilk = client.post(
            "/v1/oznitelikler",
            headers=_baslik(client, "POZ-MDM-UZMAN-01"),
            json={"alan_ad": "Finans", "ad": "hiz", "tip": "metin", "zorunlu": False},
        )
        ikinci = client.post(
            "/v1/oznitelikler",
            headers=_baslik(client, "POZ-MDM-UZMAN-01"),
            json={"alan_ad": "Finans", "ad": "hiz iki", "tip": "metin", "zorunlu": False},
        )
    assert ilk.status_code == 202, ilk.text
    assert ikinci.status_code == 429 and ikinci.json()["kod"] == "HIZ"
    app.state.engine.dispose()
