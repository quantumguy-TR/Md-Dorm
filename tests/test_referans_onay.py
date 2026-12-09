"""Taslak banka, fiyat ebeveyni ve başlık onaysız satır onayı."""

from tests.test_anaveri_ticaret import headers


def test_taslak_banka_ve_fiyat_ebeveyni_baglanamaz(client):
    bank = client.post(
        "/v1/anaveri/bankalar",
        json={"code": "BANKA-TASLAK", "name": "Taslak banka", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert bank.status_code == 201, bank.text
    channel = client.post(
        "/v1/anaveri/tahsilat-kanallari",
        json={"bank_id": bank.json()["id"], "kind": "ONLINE", "name": "Taslak kanal", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert channel.status_code == 422 and channel.json()["kod"] == "KAYIT_YOK"
    client.post(f"/v1/anaveri/bankalar/{bank.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    opened = client.post(
        "/v1/anaveri/tahsilat-kanallari",
        json={"bank_id": bank.json()["id"], "kind": "ONLINE", "name": "Onaylı kanal", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 201, opened.text

    root = client.post(
        "/v1/anaveri/fiyatlama-agaci",
        json={"code": "FIYAT-TASLAK", "title": "Taslak kök", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert root.status_code == 201, root.text
    child = client.post(
        "/v1/anaveri/fiyatlama-agaci",
        json={"parent_id": root.json()["id"], "code": "FIYAT-COCUK", "title": "Çocuk", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert child.status_code == 422 and child.json()["kod"] == "KAYIT_YOK"
    client.post(f"/v1/anaveri/fiyatlama-agaci/{root.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    linked = client.post(
        "/v1/anaveri/fiyatlama-agaci",
        json={"parent_id": root.json()["id"], "code": "FIYAT-COCUK", "title": "Çocuk", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert linked.status_code == 201, linked.text


def test_taslak_baslikta_satir_onaylanamaz(client):
    writer = headers(client, "POZ-MDM-UZMAN-01")
    tree = client.post(
        "/v1/anaveri/urun-agaci",
        json={"product_code": "BASLIK-A", "version_no": 1, "title": "Taslak ağaç", "valid_from": "2026-01-01"},
        headers=writer,
    )
    assert tree.status_code == 201, tree.text
    line = client.post(
        "/v1/anaveri/urun-agaci-satirlari",
        json={"header_id": tree.json()["id"], "component_code": "PARCA", "quantity": "1", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert line.status_code == 201, line.text
    denied = client.post(
        f"/v1/anaveri/urun-agaci-satirlari/{line.json()['id']}/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert denied.status_code == 422 and denied.json()["kod"] == "REFERANS_ONAYSIZ"
    client.post(f"/v1/anaveri/urun-agaci/{tree.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    approved = client.post(
        f"/v1/anaveri/urun-agaci-satirlari/{line.json()['id']}/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved.status_code == 200 and approved.json()["status"] == "ONAYLI", approved.text

    route = client.post(
        "/v1/anaveri/rota",
        json={"code": "ROTA-TASLAK", "version_no": 1, "title": "Taslak rota", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert route.status_code == 201, route.text
    step = client.post(
        "/v1/anaveri/rota-adimlari",
        json={"header_id": route.json()["id"], "seq": 1, "name": "Adım", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert step.status_code == 201, step.text
    blocked = client.post(
        f"/v1/anaveri/rota-adimlari/{step.json()['id']}/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert blocked.status_code == 422 and blocked.json()["kod"] == "REFERANS_ONAYSIZ"
    client.post(f"/v1/anaveri/rota/{route.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    moved = client.post(
        f"/v1/anaveri/rota-adimlari/{step.json()['id']}/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert moved.status_code == 200 and moved.json()["status"] == "ONAYLI", moved.text
