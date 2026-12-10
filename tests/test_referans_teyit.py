"""Teyitsiz referans değeri listede görünür ama kesin değer sayılmaz (0064, 09.12.2026 kararı)."""

from tests.test_milestone import bearer

KONTROL = "POZ-MDM-KONTROL-01"
UZMAN = "POZ-MDM-UZMAN-01"
SOZLESME = {"code": "S-TEYIT-1", "party_a": "yok", "party_b": "yok", "type_code": "TEYIT-TUR", "valid_from": "2026-01-01"}


def _deger(client, **ek):
    return client.post(
        "/v1/catalog-values",
        json={"list_code": "SOZLESME_TURU", "value_code": "TEYIT-TUR", "label": "Teyit bekleyen tür", **ek},
        headers=bearer(client, KONTROL),
    )


def _liste(client):
    yanit = client.get("/v1/refdata/SOZLESME_TURU", headers=bearer(client, KONTROL))
    assert yanit.status_code == 200, yanit.text
    return {satir["value_code"]: satir for satir in yanit.json()["items"]}


def test_teyitsiz_deger_listede_gorunur_ama_kullanilmaz(client):
    eklendi = _deger(client, teyit=False)
    assert eklendi.status_code == 201, eklendi.text
    assert eklendi.json()["teyit"] is False
    assert _liste(client)["TEYIT-TUR"]["teyit"] is False
    red = client.post("/v1/contracts", json=SOZLESME, headers=bearer(client, UZMAN))
    assert red.status_code == 409 and red.json()["kod"] == "KATALOG_TEYITSIZ", red.text


def test_teyit_sonradan_verilir_ve_etiket_degismez(client):
    assert _deger(client, teyit=False).status_code == 201
    onay = client.post(
        "/v1/catalog-values",
        json={"list_code": "SOZLESME_TURU", "value_code": "TEYIT-TUR", "label": "Başka etiket", "teyit": True},
        headers=bearer(client, KONTROL),
    )
    assert onay.status_code == 201, onay.text
    satir = _liste(client)["TEYIT-TUR"]
    assert satir["teyit"] is True and satir["label"] == "Teyit bekleyen tür"
    sonra = client.post("/v1/contracts", json=SOZLESME, headers=bearer(client, UZMAN))
    assert sonra.json().get("kod") not in {"KATALOG_YOK", "KATALOG_TEYITSIZ"}, sonra.text


def test_varsayilan_teyitli_ve_gecersiz_teyit_reddedilir(client):
    assert _deger(client).json()["teyit"] is True
    assert _liste(client)["TEYIT-TUR"]["teyit"] is True
    bozuk = _deger(client, teyit="evet")
    assert bozuk.status_code == 422 and bozuk.json()["kod"] == "KATALOG"
