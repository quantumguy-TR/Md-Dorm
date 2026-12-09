"""Taslak ana veri resmi listede onaylı görünmez ve bağ kabul etmez."""

from tests.test_milestone import bearer


def test_malzeme_ve_lokasyon_listesi_taslagi_onayli_saymaz(client):
    writer = bearer(client, "POZ-MDM-UZMAN-01")
    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "MALZ1", "packaging_code": "PK1", "title": "Liste ürünü", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=writer,
    )
    assert sku.status_code == 201, sku.text
    hidden = client.get("/v1/anaveri/malzeme", headers=writer)
    assert hidden.status_code == 200
    assert all(row["code"] != "MALZ1" for row in hidden.json()["kayitlar"])
    client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    shown = client.get("/v1/anaveri/malzeme", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert any(row["code"] == "MALZ1" and row["status"] == "ONAYLI" for row in shown.json()["kayitlar"])

    place = client.post(
        "/v1/locations",
        json={"code": "LOK-LISTE", "city": "Sentetik", "district": "Sentetik"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert place.status_code == 201 and place.json()["status"] == "TASLAK"
    official = client.get("/v1/locations", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert all(item["code"] != "LOK-LISTE" for item in official.json()["items"])
    queued = client.get("/v1/locations", params={"durum": "TASLAK"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert any(item["code"] == "LOK-LISTE" and item["status"] == "TASLAK" for item in queued.json()["items"])
    client.post(f"/v1/anaveri/lokasyonlar/{place.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    live = client.get("/v1/locations", headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert any(item["code"] == "LOK-LISTE" and item["status"] == "ONAYLI" for item in live.json()["items"])


def test_taslak_ana_veriye_bag_yazilamaz(client):
    writer = bearer(client, "POZ-MDM-UZMAN-01")
    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "BAG1", "packaging_code": "PK2", "title": "Bağ ürünü", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=writer,
    )
    assert sku.status_code == 201, sku.text
    client.post(
        "/v1/catalog-values",
        json={"list_code": "HAZARD_CLASS", "value_code": "ORNEK-BAG", "label": "Örnek bağ"},
        headers=bearer(client, "POZ-MDM-KONTROL-01"),
    )
    hazard = client.post(
        f"/v1/products/{sku.json()['product_id']}/hazards",
        json={"un_number": "UN1203", "hazard_class": "ORNEK-BAG"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert hazard.status_code == 422 and hazard.json()["kod"] == "KAYIT_YOK"
    org = client.post(
        "/v1/org-units",
        json={"title": "Taslak birim", "valid_from": "2026-01-01", "managerial": {}, "legal": {}, "financial": {}, "physical": {}},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert org.status_code == 201, org.text
    logo = client.post(
        f"/v1/org-units/{org.json()['id']}/logo-map",
        json={"firma_no": "702", "workplace": "01"},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert logo.status_code == 422 and logo.json()["kod"] == "KAYIT_YOK"
    bound = client.post(
        "/v1/anaveri/lokasyonlar",
        json={"code": "LOK-BAG", "location_kind": "DIGER", "city": "Sentetik", "district": "Sentetik", "org_unit_id": org.json()["id"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert bound.status_code == 422 and bound.json()["kod"] == "KAYIT_YOK"
    client.post(f"/v1/org-units/{org.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    allowed = client.post(
        "/v1/anaveri/lokasyonlar",
        json={"code": "LOK-BAG-OK", "location_kind": "DIGER", "city": "Sentetik", "district": "Sentetik", "org_unit_id": org.json()["id"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert allowed.status_code == 201, allowed.text
