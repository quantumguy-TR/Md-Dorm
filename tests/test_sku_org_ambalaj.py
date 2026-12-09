"""SKU, organizasyon ve müşteri ambalajı dört göz. Taslak okuma ucunda onaylı görünmez."""

from sqlalchemy import text

from tests.test_milestone import _party, bearer


def test_sku_org_ve_ambalaj_yazan_onaylayamaz(client):
    def writer():
        return bearer(client, "POZ-MDM-UZMAN-01")

    def control():
        return bearer(client, "POZ-MDM-KONTROL-01")

    sku = client.post(
        "/v1/products/sku",
        json={"product_code": "DORT01", "packaging_code": "PK9", "title": "Dört göz ürün", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=writer(),
    )
    assert sku.status_code == 201, sku.text
    assert sku.json()["status"] == "TASLAK" and sku.json()["sku"] == "DORT01PK9"
    before = client.get("/v1/products", headers=writer())
    assert all(item["status"] != "ONAYLI" or item["sku"] != "DORT01PK9" for item in before.json()["items"])
    assert all(item["sku"] != "DORT01PK9" for item in before.json()["items"])
    own_sku = client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=writer())
    assert own_sku.status_code == 403 and own_sku.json()["kod"] == "DORT_GOZ", own_sku.text
    approved_sku = client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=control())
    assert approved_sku.status_code == 200 and approved_sku.json()["status"] == "ONAYLI"
    after = client.get("/v1/products", headers=writer())
    shown = next(item for item in after.json()["items"] if item["sku"] == "DORT01PK9")
    assert shown["status"] == "ONAYLI"

    org = client.post(
        "/v1/org-units",
        json={"title": "Dört göz birim", "managerial": {}, "legal": {}, "financial": {}, "physical": {}, "valid_from": "2026-01-01"},
        headers=writer(),
    )
    assert org.status_code == 201, org.text
    assert org.json()["status"] == "TASLAK"
    hidden_org = client.get("/v1/org-units", headers=writer())
    assert all(item["id"] != org.json()["id"] for item in hidden_org.json()["items"])
    own_org = client.post(f"/v1/org-units/{org.json()['id']}/onayla", headers=writer())
    assert own_org.status_code == 403 and own_org.json()["kod"] == "DORT_GOZ"
    approved_org = client.post(f"/v1/org-units/{org.json()['id']}/onayla", headers=control())
    assert approved_org.status_code == 200 and approved_org.json()["status"] == "ONAYLI"
    visible_org = client.get("/v1/org-units", headers=writer())
    assert any(item["id"] == org.json()["id"] and item["status"] == "ONAYLI" for item in visible_org.json()["items"])

    party = _party(client)
    draft_sku = client.post(
        "/v1/products/sku",
        json={"product_code": "DORT02", "packaging_code": "PK8", "title": "Taslak ürün", "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=writer(),
    )
    refused = client.post(
        "/v1/customer-packs",
        json={"party_id": party, "sku_id": draft_sku.json()["sku_id"], "label": "Taslak ambalaj"},
        headers=writer(),
    )
    assert refused.status_code == 422
    pack = client.post(
        "/v1/customer-packs",
        json={"party_id": party, "sku_id": sku.json()["sku_id"], "label": "Onaylı ambalaj"},
        headers=writer(),
    )
    assert pack.status_code == 201, pack.text
    assert pack.json()["status"] == "TASLAK"
    hidden_pack = client.get("/v1/customer-packs", headers=writer())
    assert all(item["id"] != pack.json()["id"] for item in hidden_pack.json()["items"])
    own_pack = client.post(f"/v1/customer-packs/{pack.json()['id']}/onayla", headers=writer())
    assert own_pack.status_code == 403 and own_pack.json()["kod"] == "DORT_GOZ"
    approved_pack = client.post(f"/v1/customer-packs/{pack.json()['id']}/onayla", headers=control())
    assert approved_pack.status_code == 200 and approved_pack.json()["status"] == "ONAYLI"
    visible_pack = client.get("/v1/customer-packs", headers=writer())
    assert any(item["id"] == pack.json()["id"] and item["status"] == "ONAYLI" for item in visible_pack.json()["items"])
    with client.app.state.session_factory() as session:
        versions = session.execute(
            text("SELECT count(*) FROM entity_version WHERE entity_type = 'sku' AND entity_id = :id"),
            {"id": sku.json()["sku_id"]},
        ).scalar()
    assert versions == 2
