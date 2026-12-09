"""Dalga 1 sözleşme hukuku. Sentetik kayıt. Gerçek TCKN ve kamu sorgusu yok."""

import json

import pytest
from datetime import date
from pathlib import Path

from sqlalchemy import text
from ulid import ULID

from mdorm.master_rules import compute_deadline
from mdorm.party import utcnow
from mdorm.security import fixture_by_position
from mdorm.validators import sentetik_tckn
from sdk.mdorm_client import MdormClient, ServisErisilemedi

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "traceability" / "anaveri-matrisi.json"


def headers(client, position: str, key: str | None = None) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key or str(ULID())}


def _party(session, party_id: str) -> None:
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
              'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
    )


def _contract(session, contract_id: str, party_a: str, party_b: str) -> None:
    from tests.db_sahip import kart_yaz

    kart_yaz(
        session,
        """
        INSERT INTO contract_card (
          id, code, party_a, party_b, type_code, status, gate1, gate2, valid_from, version
        ) VALUES (
          :id, :id, :a, :b, 'HIZMET', 'AKTIF', 'ACIK', 'ACIK', '2026-01-01', 1
        )
        """,
        {"id": contract_id, "a": party_a, "b": party_b},
    )


def _authority(session, authority_id: str, company: str) -> None:
    session.execute(
        text(
            """
            INSERT INTO representation_authority (
              id, company_party_id, valid_from, valid_to, signature_mode, basis_ref, basis_hash,
              source_version, scope_note, amount_limit, currency, contract_type, scope_firma, scope_sektor,
              created_by, created_at, unlimited
            ) VALUES (
              :id, :company, '2026-01-01', '2027-01-01', 'TEK', 'sentetik-sirkuler', :hash,
              '1', 'sentetik', NULL, NULL, 'HIZMET', ARRAY['702'], ARRAY['04'],
              'u-dev-sorumlu', :now, false
            )
            """
        ),
        {"id": authority_id, "company": company, "hash": "a" * 64, "now": utcnow()},
    )


def test_matris_excel_hucrelerini_bos_birakmaz():
    data = json.loads(MATRIX.read_text(encoding="utf-8"))
    cells = [row["hucre"] for row in data["satirlar"]]
    assert len(cells) == len(set(cells)) == 85
    assert data["kabul_iddiasi"] is False
    for row in data["satirlar"]:
        assert row["tablo"] and row["api"] and row["test"]
        assert row["dalga"] in {0, 1, 2, 3}
    wave1 = [row for row in data["satirlar"] if row["dalga"] == 1]
    assert {row["hucre"] for row in wave1} >= {"A9", "A10", "A11", "A12", "M5", "M6", "M7", "M8", "M9", "M11", "M12", "M13", "M14"}


def test_kritik_tarih_son_gunu_hesaplar():
    anchor = date(2026, 12, 31)
    assert compute_deadline("YENILEME", anchor, 30) == date(2026, 12, 1)
    assert compute_deadline("FESIH", anchor, 10) == date(2026, 12, 21)
    assert compute_deadline("IHBAR", anchor, 15) == date(2027, 1, 15)


def test_hukuk_kaydi_onay_ve_clm_okur(client):
    with client.app.state.session_factory() as session:
        _party(session, "taraf-a")
        _party(session, "taraf-b")
        _contract(session, "soz-1", "taraf-a", "taraf-b")
        _authority(session, "yetki-1", "taraf-a")
        session.commit()
    denied = client.get("/v1/anaveri/finans-araclari", headers=headers(client, "POZ-BT-01"))
    assert denied.status_code == 403
    writer = headers(client, "POZ-MDM-UZMAN-01")
    created = client.post(
        "/v1/anaveri/finans-araclari",
        json={"kind": "TEMINAT_MEKTUBU", "party_id": "taraf-a", "contract_id": "soz-1", "reference_code": "TM-SENTETIK-1", "valid_from": "2026-01-01", "currency": "TRY", "amount": "1000.00"},
        headers=writer,
    )
    assert created.status_code == 201, created.text
    instrument = created.json()["id"]
    same = client.post(
        f"/v1/anaveri/finans-araclari/{instrument}/onayla",
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert same.status_code == 403 and same.json()["kod"] == "DORT_GOZ"
    approved = client.post(
        f"/v1/anaveri/finans-araclari/{instrument}/onayla",
        headers=headers(client, "POZ-MDM-KONTROL-01"),
    )
    assert approved.status_code == 200 and approved.json()["status"] == "ONAYLI"
    cheque = client.post(
        "/v1/anaveri/finans-araclari",
        json={"kind": "CEK", "party_id": "taraf-a", "reference_code": "CEK-SENTETIK-1", "valid_from": "2026-02-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert cheque.status_code == 201
    blocked = client.post(
        "/v1/anaveri/teminat-baglari",
        json={"contract_id": "soz-1", "instrument_id": cheque.json()["id"], "valid_from": "2026-02-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert blocked.status_code == 422
    linked = client.post(
        "/v1/anaveri/teminat-baglari",
        json={"contract_id": "soz-1", "instrument_id": instrument, "valid_from": "2026-02-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert linked.status_code == 201, linked.text
    dated = client.post(
        "/v1/anaveri/kritik-tarihler",
        json={"contract_id": "soz-1", "kind": "YENILEME", "anchor_on": "2026-12-31", "notice_days": 30, "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert dated.status_code == 201 and dated.json()["deadline"] == "2026-12-01"
    duty = client.post(
        "/v1/anaveri/yukumlulukler",
        json={"contract_id": "soz-1", "kind": "SLA", "title": "Sentetik hizmet süresi", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert duty.status_code == 201
    template = client.post(
        "/v1/anaveri/sablonlar",
        json={"code": "SBL-SENTETIK", "title": "Sentetik hizmet şablonu", "version_no": 1, "body_text": "Sentetik madde.", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert template.status_code == 201 and len(template.json()["body_sha256"]) == 64
    license_row = client.post(
        "/v1/anaveri/lisanslar",
        json={"party_id": "taraf-a", "kind": "EPDK", "reference_code": "LIS-SENTETIK", "expires_on": "2027-01-01", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert license_row.status_code == 201
    document = client.post(
        "/v1/anaveri/yetki-belgeleri",
        json={"authority_id": "yetki-1", "kind": "IMZA_SIRKULERI", "reference_code": "SRK-SENTETIK", "issued_on": "2026-01-01", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert document.status_code == 201
    verbis = client.post(
        "/v1/anaveri/kvkk-verbis",
        json={"party_id": "taraf-a", "registry_ref": "VERBIS-SENTETIK", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert verbis.status_code == 201
    same_party = client.post(
        "/v1/anaveri/kvkk-sozlesmeler",
        json={"controller_party_id": "taraf-a", "processor_party_id": "taraf-a", "contract_id": "soz-1", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert same_party.status_code == 422
    processor = client.post(
        "/v1/anaveri/kvkk-sozlesmeler",
        json={"controller_party_id": "taraf-a", "processor_party_id": "taraf-b", "contract_id": "soz-1", "verbis_id": verbis.json()["id"], "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert processor.status_code == 201, processor.text
    dispute = client.post(
        "/v1/anaveri/uyusmazliklar",
        json={"party_id": "taraf-b", "contract_id": "soz-1", "kind": "DAVA", "reference_code": "DAVA-SENTETIK", "opened_on": "2026-03-01", "valid_from": "2026-03-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert dispute.status_code == 201
    brand = client.post(
        "/v1/anaveri/fikri-mulkiyet",
        json={"party_id": "taraf-a", "kind": "MARKA", "title": "Sentetik Marka", "registry_ref": "TM-MARKA-1", "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert brand.status_code == 201
    tckn = client.post(
        "/v1/anaveri/finans-araclari",
        json={"kind": "SENET", "party_id": "taraf-a", "reference_code": sentetik_tckn(), "valid_from": "2026-01-01"},
        headers=headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert tckn.status_code == 422
    clm = headers(client, "POZ-SVC-CLM-702")
    duties = client.get("/api/v1/taraf/sozlesmeler/soz-1/yukumlulukler", headers=clm)
    assert duties.status_code == 200 and duties.json()["kayitlar"]
    dates = client.get("/api/v1/taraf/sozlesmeler/soz-1/kritik-tarihler", headers=clm)
    assert dates.status_code == 200 and dates.json()["kayitlar"][0]["deadline"] == "2026-12-01"
    templates = client.get("/api/v1/taraf/sablonlar", headers=clm)
    assert templates.status_code == 200
    schema = client.app.openapi()
    assert "/v1/anaveri/finans-araclari" in schema["paths"]
    assert "/api/v1/taraf/sablonlar" in schema["paths"]
    with client.app.state.session_factory() as session:
        version = session.execute(
            text("SELECT version FROM entity_version WHERE entity_type = 'finance_instrument' AND entity_id = :id ORDER BY version DESC LIMIT 1"),
            {"id": instrument},
        ).scalar()
    assert version == 2


def test_sdk_anaveri_kesintide_uydurmaz():
    client = MdormClient("http://127.0.0.1:9", "yok")
    with pytest.raises(ServisErisilemedi):
        client.anaveri_liste("finans-araclari")
