"""0.1.127. Kart kilidi, aday bağlama ve kredi eşiği API'den yürür."""

from __future__ import annotations

from sqlalchemy import text

from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_vkn
from tests.test_altin_aday_101 import _baslik, _gonder, _govde
from tests.test_e2e import party_body, write
from tests.test_ilerleme_117 import _yon
from tests.test_ilerleme_121 import _giris
from tests.test_ilerleme_123 import _fatura, _katalog, _taraf, _yasam


def _bearer(client, position: str, key: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def _onayla(client, talep: dict, neden: str) -> dict:
    opened = client.post("/v1/change-requests", json=talep, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert opened.status_code == 201, opened.text
    task = client.post(
        f"/v1/change-requests/{opened.json()['id']}/submit",
        headers=write(client, "POZ-MDM-UZMAN-01"),
    ).json()["gorev"]
    approved = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": neden},
        headers=write(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved.status_code == 200, approved.text
    return approved.json()


def test_sahte_kart_ekleme_ve_fatura_red(client):
    # MDM-F-004 is not this test.
    koyuncu, _ = _taraf(client, "Sentetik Sahte Koyuncu", grup_ici=True)
    hedef, _ = _taraf(client, "Sentetik Sahte Hedef")
    _katalog(client)
    with client.app.state.session_factory() as session:
        try:
            session.execute(
                text(
                    """
                    INSERT INTO contract_card (
                      id, code, party_a, party_b, karsi_taraf_id, aktivasyon_party_id,
                      type_code, status, gate1, gate2, valid_from, version,
                      approved_by, approved_by_position
                    ) VALUES (
                      'soz-sahte-127', 'soz-sahte-127', :koyuncu, :hedef, :koyuncu, :hedef,
                      'SENTETIK', 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', CURRENT_DATE, 1,
                      'u-sahte', 'POZ-SAHTE'
                    )
                    """
                ),
                {"koyuncu": koyuncu, "hedef": hedef},
            )
            raise AssertionError("sahte kart yazildi")
        except Exception as exc:
            assert "kart yazilamaz" in str(getattr(exc, "orig", exc))
        session.rollback()
    acik = client.post(
        "/v1/contracts",
        json={
            "code": "soz-taslak-127",
            "party_a": koyuncu,
            "party_b": hedef,
            "type_code": "SENTETIK",
            "valid_from": "2026-01-01",
        },
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-taslak-127"),
    )
    assert acik.status_code == 201, acik.text
    with client.app.state.session_factory() as session:
        try:
            session.execute(
                text(
                    "UPDATE contract_card SET party_b = :hedef, status = 'YURURLUKTE', approved_by = 'u-sahte' WHERE id = :id"
                ),
                {"hedef": hedef, "id": acik.json()["id"]},
            )
            raise AssertionError("kart alani yazildi")
        except Exception as exc:
            assert "kart yazilamaz" in str(getattr(exc, "orig", exc))
        session.rollback()
    gonder = _gonder(client, _govde(sentetik_vkn(), "soz-sahte-127"))
    assert gonder.status_code == 202, gonder.text
    aday = gonder.json()["aday_id"]
    oneri = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "BAGLA", "mdorm_id": hedef},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-sahte-127"),
    )
    if oneri.status_code == 200:
        bag = client.post(
            f"/api/v1/taraf/altin-aday/{aday}/onay",
            json={"karar": "ONAY"},
            headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-sahte-127"),
        )
        assert bag.status_code in {403, 409}, bag.text
    else:
        assert oneri.status_code in {403, 409}, oneri.text
    assert _yasam(client, hedef) == "aday"
    assert _fatura(client, hedef, "fatura-sahte-127")["uygun"] is False


def test_dogrudan_aday_bagla_red_ve_yeni_durur(client):
    koyuncu, _ = _taraf(client, "Sentetik Bagla Koyuncu", grup_ici=True)
    baska, _ = _taraf(client, "Sentetik Bagla Baska")
    _katalog(client)
    kart_id = "soz-bagla-127"
    gonder = _gonder(client, _govde(sentetik_vkn(), kart_id))
    assert gonder.status_code == 202, gonder.text
    aday = gonder.json()["aday_id"]
    opened = client.post(
        "/v1/contracts",
        json={
            "id": kart_id,
            "code": kart_id,
            "party_a": koyuncu,
            "party_b": aday,
            "type_code": "SENTETIK",
            "valid_from": "2026-01-01",
        },
        headers=_bearer(client, "POZ-MDM-UZMAN-01", "kart-bagla-127"),
    )
    assert opened.status_code == 201, opened.text
    assert client.post(
        f"/v1/contracts/{kart_id}/onayla",
        headers=_bearer(client, "POZ-MDM-KONTROL-01", "kart-bagla-onay"),
    ).status_code == 200
    with client.app.state.session_factory() as session:
        try:
            session.execute(
                text("SELECT mdorm_kart_aday_bagla(:kart, :aday, :party)"),
                {"kart": kart_id, "aday": aday, "party": baska},
            )
            raise AssertionError("aday baglandi")
        except Exception as exc:
            assert "aktivasyon sozlesme" in str(getattr(exc, "orig", exc))
        session.rollback()
    assert client.post(
        f"/api/v1/taraf/altin-aday/{aday}/oneri",
        json={"yontem": "YENI"},
        headers=_baslik(client, pozisyon="POZ-MDM-UZMAN-01", key="oneri-yeni-127"),
    ).status_code == 200
    onay = client.post(
        f"/api/v1/taraf/altin-aday/{aday}/onay",
        json={"karar": "ONAY"},
        headers=_baslik(client, pozisyon="POZ-MDM-KONTROL-01", key="onay-yeni-127"),
    )
    assert onay.status_code == 200, onay.text
    party = onay.json()["mdorm_id"]
    assert _yasam(client, party) == "aktif"
    assert _fatura(client, party, "fatura-yeni-127")["uygun"] is True
    assert _yasam(client, baska) == "aday"


def test_kredi_esigi_api(client):
    # MDM-F-004
    vkn = sentetik_vkn()
    govde = party_body(vkn)
    govde["payload"]["segment"] = "Toptan"
    govde["payload"]["kredi_esik"] = "10.50"
    kayit = _onayla(client, govde, "esik yazildi")
    party = kayit["entity_id"]
    detay = client.get(f"/v1/parties/{party}", headers=write(client, "POZ-MDM-KONTROL-01"))
    assert detay.status_code == 200, detay.text
    assert detay.json()["party"]["segment"] == "Toptan"
    assert detay.json()["party"]["kredi_esik"] in {"10.50", "10.5"}
    guncel = party_body(sentetik_vkn())
    guncel["entity_id"] = party
    guncel["payload"]["title_raw"] = "Sentetik Esik Durur"
    guncel["payload"]["identifiers"] = govde["payload"]["identifiers"]
    _onayla(client, guncel, "esik durur")
    sonra = client.get(f"/v1/parties/{party}", headers=write(client, "POZ-MDM-KONTROL-01"))
    assert sonra.json()["party"]["kredi_esik"] in {"10.50", "10.5"}
    assert sonra.json()["party"]["segment"] == "Toptan"
    bozuk = party_body(sentetik_vkn())
    bozuk["payload"]["kredi_esik"] = "NaN"
    yanit = client.post("/v1/change-requests", json=bozuk, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert yanit.status_code == 422 and yanit.json()["kod"] == "BICIM", yanit.text
    harf = party_body(sentetik_vkn())
    harf["payload"]["kredi_esik"] = "on"
    yanit = client.post("/v1/change-requests", json=harf, headers=write(client, "POZ-MDM-UZMAN-01"))
    assert yanit.status_code == 422 and yanit.json()["kod"] == "BICIM", yanit.text


def test_bilinmeyen_kullanici_kapanisi_404(client):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, "bt.127", "parola-bt-127xx", "bt", must_change=False)
        session.commit()
    baslik, _ = _giris(client, "bt.127", "parola-bt-127xx")
    yanit = client.post(
        "/v1/kullanicilar/yok-kullanici-127/durum",
        json={"active": False},
        headers={**baslik, "Idempotency-Key": "yok-127"},
    )
    assert yanit.status_code == 404 and yanit.json()["kod"] == "KAYIT_YOK", yanit.text
