"""Dalga 2 ticaret ana verisi. Marka adları katalog referansıdır."""

from pathlib import Path

from sqlalchemy import text
from ulid import ULID

from mdorm.party import utcnow
from mdorm.security import fixture_by_position

ROOT = Path(__file__).resolve().parents[1]
BRANDS = ("Tuvtürk", "Shell", "Total", "BYD", "Jaecco", "FIAT", "Jeep", "Alfa Romeo", "Opel", "Citroen", "DS", "Peugeot")


def headers(client, position: str, key: str | None = None) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key or str(ULID())}


def test_marka_katalogu_excel_adlarini_tasir():
    sql = (ROOT / "alembic" / "sql" / "0013_up.sql").read_text(encoding="utf-8")
    for name in BRANDS:
        assert name in sql


def test_marka_api_katalog_adlarini_doner(client):
    listed = client.get("/v1/anaveri/markalar", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert listed.status_code == 200
    names = {row["name"] for row in listed.json()["kayitlar"]}
    assert set(BRANDS) <= names


def test_ticaret_kayitlari_ve_fiyat_dongusu(client):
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
                  'tic-taraf', 'tic-taraf', 'TUZEL', 'Sentetik Lojistik', 'sentetik lojistik', 'TR', false, 'sentetik', 'AKTIF', 1,
                  'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
                  :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
                )
                """
            ),
            {"now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
        )
        session.commit()
    writer = headers(client, "POZ-MDM-UZMAN-01")
    bank = client.post("/v1/anaveri/bankalar", json={"code": "BANKA-SENTETIK", "name": "Sentetik Banka", "valid_from": "2026-01-01"}, headers=writer)
    assert bank.status_code == 201, bank.text
    client.post(f"/v1/anaveri/bankalar/{bank.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    channel = client.post(
        "/v1/anaveri/tahsilat-kanallari",
        json={"bank_id": bank.json()["id"], "party_id": "tic-taraf", "kind": "ONLINE", "name": "Sentetik online tahsilat", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert channel.status_code == 201
    pos = client.post(
        "/v1/anaveri/tahsilat-kanallari",
        json={"kind": "POS", "name": "Sentetik POS", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert pos.status_code == 201
    dbs = client.post(
        "/v1/anaveri/tahsilat-kanallari",
        json={"kind": "DBS", "name": "Sentetik DBS", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert dbs.status_code == 201
    cash = client.post(
        "/v1/anaveri/nakit",
        json={"party_id": "tic-taraf", "reference_code": "NAKIT-SENTETIK", "currency": "TRY", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert cash.status_code == 201
    cost = client.post(
        "/v1/anaveri/canli-maliyet",
        json={"party_id": "tic-taraf", "title": "Sentetik canlı maliyet", "amount": "10.00", "currency": "TRY", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert cost.status_code == 201
    root = client.post(
        "/v1/anaveri/fiyatlama-agaci",
        json={"code": "FIYAT-KOK", "title": "Sentetik kök", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert root.status_code == 201
    client.post(f"/v1/anaveri/fiyatlama-agaci/{root.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    child = client.post(
        "/v1/anaveri/fiyatlama-agaci",
        json={"parent_id": root.json()["id"], "code": "FIYAT-DAL", "title": "Sentetik dal", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert child.status_code == 201
    with client.app.state.session_factory() as session:
        session.execute(text("UPDATE price_node SET parent_id = :child WHERE id = :root"), {"child": child.json()["id"], "root": root.json()["id"]})
        session.commit()
    loop = client.post(
        "/v1/anaveri/fiyatlama-agaci",
        json={"parent_id": root.json()["id"], "code": "FIYAT-DONGU", "title": "Döngü", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert loop.status_code == 422
    place = client.post(
        "/v1/anaveri/lokasyonlar",
        json={"code": "LOK-GES-1", "location_kind": "GES", "city": "Sentetik", "district": "Sentetik", "party_id": "tic-taraf"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert place.status_code == 201 and place.json()["location_kind"] == "GES"
    fuel = client.post(
        "/v1/anaveri/lokasyonlar",
        json={"code": "LOK-AK-1", "location_kind": "AKARYAKIT"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert fuel.status_code == 201
    role = client.post(
        "/v1/anaveri/taraf-rolleri",
        json={"party_id": "tic-taraf", "role_type": "BAYI"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert role.status_code == 201
    oem = client.post("/v1/anaveri/taraf-rolleri", json={"party_id": "tic-taraf", "role_type": "OEM"}, headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert oem.status_code == 201
    broker = client.post(
        "/v1/anaveri/taraf-rolleri",
        json={"party_id": "tic-taraf", "role_type": "GUMRUK_MUSAVIRI"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert broker.status_code == 201
    cargo = client.post(
        "/v1/anaveri/lojistik",
        json={"party_id": "tic-taraf", "kind": "KARGO", "title": "Sentetik kargo", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert cargo.status_code == 201
    customs = client.post(
        "/v1/anaveri/gumruk",
        json={"direction": "ITHALAT", "broker_party_id": "tic-taraf", "gtip_code": "0000.00", "material_code": "SENTETIK-MAL", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert customs.status_code == 201
    export = client.post(
        "/v1/anaveri/gumruk",
        json={"direction": "IHRACAT", "broker_party_id": "tic-taraf", "gtip_code": "0000.01", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert export.status_code == 201
    client.post(f"/v1/anaveri/lokasyonlar/{place.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    quality = client.post(
        "/v1/anaveri/kalite-standartlari",
        json={"party_id": "tic-taraf", "location_id": place.json()["id"], "standard_code": "ISO-SENTETIK", "expires_on": "2027-01-01", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert quality.status_code == 201, quality.text
    brands = client.get("/v1/anaveri/markalar", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert brands.status_code == 200
    assert set(BRANDS) <= {row["name"] for row in brands.json()["kayitlar"]}


def test_lokasyon_ve_rol_yazan_onaylayamaz(client):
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
                  'rol-taraf', 'rol-taraf', 'TUZEL', 'Sentetik Rol', 'sentetik rol', 'TR', false, 'sentetik', 'AKTIF', 1,
                  'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
                  :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
                )
                """
            ),
            {"now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
        )
        session.commit()
    writer = headers(client, "POZ-MDM-UZMAN-01")
    place = client.post(
        "/v1/anaveri/lokasyonlar",
        json={"code": "LOK-DORT-1", "location_kind": "GES", "city": "Sentetik", "district": "Sentetik", "party_id": "rol-taraf"},
        headers=writer,
    )
    assert place.status_code == 201, place.text
    assert place.json()["status"] == "TASLAK"
    own = client.post(f"/v1/anaveri/lokasyonlar/{place.json()['id']}/onayla", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert own.status_code == 403 and own.json()["kod"] == "DORT_GOZ"
    approved = client.post(f"/v1/anaveri/lokasyonlar/{place.json()['id']}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    assert approved.status_code == 200 and approved.json()["status"] == "ONAYLI"
    role = client.post(
        "/v1/anaveri/taraf-rolleri",
        json={"party_id": "rol-taraf", "role_type": "BAYI"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert role.status_code == 201 and role.json()["status"] == "TASLAK"
    own_role = client.post(f"/v1/anaveri/taraf-rolleri/{role.json()['id']}/onayla", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert own_role.status_code == 403 and own_role.json()["kod"] == "DORT_GOZ"
    approved_role = client.post(
        f"/v1/anaveri/taraf-rolleri/{role.json()['id']}/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved_role.status_code == 200 and approved_role.json()["status"] == "ONAYLI"
    listed = client.get("/v1/anaveri/lokasyonlar", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert listed.status_code == 200
    assert any(row["id"] == place.json()["id"] and row["status"] == "ONAYLI" for row in listed.json()["kayitlar"])
    roles = client.get("/v1/anaveri/taraf-rolleri", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert roles.status_code == 200
    assert any(row["id"] == role.json()["id"] and row["role_type"] == "BAYI" for row in roles.json()["kayitlar"])
    with client.app.state.session_factory() as session:
        versions = session.execute(
            text("SELECT count(*) FROM entity_version WHERE entity_type = 'location' AND entity_id = :id"),
            {"id": place.json()["id"]},
        ).scalar()
        role_versions = session.execute(
            text("SELECT count(*) FROM entity_version WHERE entity_type = 'party_role' AND entity_id = :id"),
            {"id": role.json()["id"]},
        ).scalar()
    assert versions == 2 and role_versions == 2
