"""Mükerrer eşleme eşikleri (0077, 14.12.2026 kararı)."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from mdorm import esleme_esik


def test_guncel_esikler(client):
    with client.app.state.session_factory() as session:
        esik = esleme_esik.guncel(session)
    assert esik["TUZEL"]["otomatik"] == 0.85 and esik["TUZEL"]["inceleme"] == 0.60
    assert esik["GERCEK"]["yalniz_kimlik"] and esik["GERCEK"]["otomatik"] is None


def test_siniflandir():
    tuzel = {"yalniz_kimlik": False, "otomatik": 0.85, "inceleme": 0.60}
    assert esleme_esik.siniflandir(tuzel, 0.90) == "OTOMATIK_ONERI"
    assert esleme_esik.siniflandir(tuzel, 0.85) == "OTOMATIK_ONERI"
    assert esleme_esik.siniflandir(tuzel, 0.70) == "INCELEME"
    assert esleme_esik.siniflandir(tuzel, 0.59) == "ESLESME_YOK"
    assert esleme_esik.siniflandir({"yalniz_kimlik": True}, 0.99) == "KIMLIK_GEREKIR"


def test_karar_ve_gercek_kisi(client):
    with client.app.state.session_factory() as session:
        ayni = esleme_esik.karar(session, "TUZEL", "Örnek Nakliye A.Ş.", "ÖRNEK NAKLİYE A.Ş.")
        assert ayni["karar"] == "OTOMATIK_ONERI" and ayni["benzerlik"] == 1.0
        uzak = esleme_esik.karar(session, "TUZEL", "Örnek Nakliye A.Ş.", "Başka Tekstil Ltd.")
        assert uzak["karar"] == "ESLESME_YOK"
        kisi = esleme_esik.karar(session, "GERCEK", "Ali Veli", "ALİ VELİ")
        assert kisi["karar"] == "KIMLIK_GEREKIR" and kisi["benzerlik"] is None


def test_esik_tablosu_degismez(client):
    with client.app.state.session_factory() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("UPDATE esleme_esik SET otomatik = 0.5 WHERE tur = 'TUZEL'"))
        session.rollback()
        with pytest.raises(DBAPIError):
            session.execute(
                text(
                    "INSERT INTO esleme_esik (id, tur, olcu, otomatik, inceleme, yalniz_kimlik, karar_kaynagi, zaman, kaydeden) "
                    "VALUES ('x', 'TUZEL', 'PG_TRGM_SIMILARITY', 0.5, 0.6, false, 'deneme kaynagi', now(), 'test')"
                )
            )
        session.rollback()


def test_api_uclari(client):
    from tests.test_milestone import bearer

    h = bearer(client, "POZ-MDM-UZMAN-01")
    esik = client.get("/v1/matches", headers=h)
    assert esik.status_code == 200, esik.text
    assert esik.json()["esikler"]["TUZEL"]["otomatik"] == 0.85
    karar = client.post("/v1/matches/decide", json={"left": "Örnek Nakliye A.Ş.", "right": "ÖRNEK NAKLİYE A.Ş."}, headers=h)
    assert karar.status_code == 200, karar.text
    assert karar.json()["karar"] == "OTOMATIK_ONERI"
    kisi = client.post("/v1/matches/decide", json={"tur": "GERCEK", "left": "Ali Veli", "right": "Ali Veli"}, headers=h)
    assert kisi.json()["karar"] == "KIMLIK_GEREKIR"
    uydurma = client.post("/v1/matches/decide", json={"left": "a", "right": "b", "auto": 0.5, "review": 0.4}, headers=h)
    assert uydurma.status_code == 422 and uydurma.json()["kod"] == "ESIK"
