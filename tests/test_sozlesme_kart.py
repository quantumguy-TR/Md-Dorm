"""Sözleşme kartı koleksiyonu. Dört göz. Sentetik taraf."""

from sqlalchemy import text
from ulid import ULID

from mdorm.party import utcnow
from mdorm.security import fixture_by_position


def headers(client, position: str, key: str | None = None) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key or str(ULID())}


def _party(session, party_id: str, vkn: str | None = None) -> None:
    raw = fixture_by_position("POZ-MDM-UZMAN-01")
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
              data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
              requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :id, 'TUZEL', 'Sentetik Sözleşme Tarafı', 'sentetik sozlesme tarafi', 'TR', false, 'sentetik', 'AKTIF', 1,
              'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
    )
    if vkn:
        session.execute(
            text("INSERT INTO party_identifier (party_id, id_type, id_value, country, active) VALUES (:id, 'VKN', :vkn, 'TR', true)"),
            {"id": party_id, "vkn": vkn},
        )


def test_sozlesme_koleksiyonu_dort_goz(client):
    from mdorm.validators import sentetik_vkn
    from tests.test_ilerleme_117 import _yon

    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        _party(session, "soz-taraf-a", vkn)
        _party(session, "soz-taraf-b")
        session.commit()
    oner = client.post(
        "/api/v1/taraf/grup-sirket",
        json={"vkn": vkn, "gerekce": "sentetik grup sirketi"},
        headers=_yon(client, key="grup-soz"),
    )
    assert oner.status_code == 200, oner.text
    yayin = client.post(
        f"/api/v1/taraf/grup-sirket/{oner.json()['id']}/onay",
        headers=_yon(client, pozisyon="POZ-VERI-YON-02", key="grup-soz-onay"),
    )
    assert yayin.status_code == 200, yayin.text
    created = client.post(
        "/v1/sozlesmeler",
        json={
            "code": "SOZ-SENTETIK-1",
            "party_a": "soz-taraf-a",
            "party_b": "soz-taraf-b",
            "type_code": "HIZMET",
            "valid_from": "2026-01-01",
        },
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert created.status_code == 201, created.text
    contract_id = created.json()["id"]
    assert created.json()["status"] == "TASLAK"
    missing = client.post(
        "/v1/sozlesmeler",
        json={"code": "SOZ-YOK", "party_a": "yok", "party_b": "soz-taraf-b", "type_code": "HIZMET", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert missing.status_code == 422
    own = client.post(f"/v1/sozlesmeler/{contract_id}/onayla", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert own.status_code == 403 and own.json()["kod"] == "DORT_GOZ"
    approved = client.post(f"/v1/sozlesmeler/{contract_id}/onayla", headers=headers(client, "POZ-MDM-KONTROL-01"))
    assert approved.status_code == 200 and approved.json()["status"] == "KAPI1_BEKLIYOR"
    other = client.post(
        "/v1/sozlesmeler",
        json={
            "code": "SOZ-SENTETIK-2",
            "party_a": "soz-taraf-a",
            "party_b": "soz-taraf-b",
            "type_code": "KIRA",
            "valid_from": "2026-02-01",
        },
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert other.status_code == 201
    listed = client.get(
        "/v1/sozlesmeler",
        params={"durum": "KAPI1_BEKLIYOR", "tur": "HIZMET", "taraf": "soz-taraf-a", "q": "SENTETIK-1"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert listed.status_code == 200
    assert listed.json()["toplam"] == 1
    assert listed.json()["kayitlar"][0]["id"] == contract_id
    one = client.get(f"/v1/sozlesmeler/{contract_id}", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert one.status_code == 200 and one.json()["code"] == "SOZ-SENTETIK-1"
    absent = client.get("/v1/sozlesmeler/yok-kart", headers=headers(client, "POZ-MDM-UZMAN-01"))
    assert absent.status_code == 404
    with client.app.state.session_factory() as session:
        versions = session.execute(
            text("SELECT count(*) FROM entity_version WHERE entity_type = 'contract_card' AND entity_id = :id"),
            {"id": contract_id},
        ).scalar()
    assert versions == 2
