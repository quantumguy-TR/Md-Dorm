"""0.1.103: sahte karar ve yetki. Sentetik kimlik."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from mdorm.auditlog import verify_audit
from mdorm.validators import sentetik_vkn
from tests.test_altin_aday_101 import _baslik, _govde, _gonder


def test_uygulama_rolu_sahte_karar_veremez(client):
    vkn = sentetik_vkn()
    alindi = _gonder(client, _govde(vkn, "soz-sahte"))
    assert alindi.status_code == 202, alindi.text
    aday = alindi.json()["aday_id"]
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "RED"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="sahte-oneri"),
    ).status_code == 200
    engine = create_engine(client.app.state.settings.database_url)
    def dene(sql, params=None):
        with engine.begin() as conn:
            try:
                conn.execute(text(sql), params or {})
                return True
            except DBAPIError:
                return False
    assert dene(
        "SELECT mdorm_altin_onay(:aday, CURRENT_TIMESTAMP, 'YENI', 'yok-parti', 'Ad', 'YENI', 'TAM')",
        {"aday": aday},
    ) is False
    assert dene(
        "SELECT mdorm_istek_ac('sahte-imza', 'uydurma', 'ANA_VERI_BIRIMI', 'POZ')"
    ) is False
    assert dene(
        "SELECT mdorm_oznitelik_karar_ekle('sahte-oz', 'yok', 'ONAY', CURRENT_TIMESTAMP)"
    ) is False
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="sahte-onay-yeni"),
    )
    assert onay.status_code == 422
    red = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "RED"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="sahte-onay-red"),
    )
    assert red.status_code == 200, red.text
    assert red.json()["sonuc"] == "RED"
    with client.app.state.session_factory() as session:
        rapor = verify_audit(session)
    assert rapor["tamam"] is True
    eksik = _gonder(
        client,
        _govde(sentetik_vkn(), "soz-eksik-103", tur="GERCEK", unvan_aday="Sentetik Eksik", vkn_aday=[], tckn_aday=[]),
    )
    assert eksik.status_code == 202
    assert client.post(
        f"/api/v1/taraf/altin-aday/{eksik.json()['aday_id']}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-KVKK-01", key="eksik-103"),
    ).status_code == 409


def test_denetim_karakteri_422(client):
    for zararli in ("\u202e", "\ufeff", "\u00ad", "\u200b", "\u2028", "\u2029", "\ue000", "\ufffe", "\uffff", "\u034f", "\ufe0f", "\u3164", "\u2800", "\u00a0", "\u3000", "\u115f", "\u1160", "\uffa0", "\u17b4", "\u1680"):
        govde = _govde(sentetik_vkn(), "soz-denetim", unvan_aday=f"Ad{zararli}Gizli")
        yanit = _gonder(client, govde)
        assert yanit.status_code == 422, zararli
        assert zararli not in yanit.text


def test_taninmayan_karar_422(client):
    vkn = sentetik_vkn()
    alindi = _gonder(client, _govde(vkn, "soz-sil"))
    assert alindi.status_code == 202, alindi.text
    aday = alindi.json()["aday_id"]
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="sil-oneri"),
    )
    assert oneri.status_code == 200, oneri.text
    yanit = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "SIL"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="sil-onay"),
    )
    assert yanit.status_code == 422 and yanit.json()["kod"] == "BICIM"
    assert "YENI" not in yanit.text
    for sira, govde in enumerate(({}, {"Karar": "RED"}, {"decision": "RED"}, {"karar ": "RED"}, {"karar": "RED", "fazla": 1})):
        bozuk = client.post(
            f"/api/v1/taraf/altin-aday/{aday}/onay",
            json=govde,
            headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key=f"bozuk-{sira}"),
        )
        assert bozuk.status_code == 422, govde
    kucuk = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "onay"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="kucuk-onay"),
    )
    assert kucuk.status_code == 422
    engine = create_engine(client.app.state.settings.database_url)
    with engine.begin() as conn:
        try:
            conn.execute(text("SELECT mdorm_altin_onay('yok', now(), 'YENI', '', '', 'YENI', '', 'SIL')"))
            mesaj = ""
        except DBAPIError as exc:
            mesaj = str(exc.orig)
    assert "karar gecersiz" in mesaj


def test_saglik_yetki_eksikse_hazir_degil(client):
    owner = create_engine(client.app.state.settings.database_url_owner)
    with owner.begin() as conn:
        conn.execute(text("REVOKE SELECT ON alan_karti FROM mdorm_app"))
    try:
        yanit = client.get("/v1/health")
        assert yanit.status_code == 503 and yanit.json()["durum"] == "yetkisiz"
        assert yanit.json()["kod"] == "GRANT_EKSIK"
    finally:
        with owner.begin() as conn:
            conn.execute(text("GRANT SELECT ON alan_karti TO mdorm_app"))
    assert client.get("/v1/health").status_code == 200
    assert client.get("/v1/health").json()["durum"] == "hazir"
