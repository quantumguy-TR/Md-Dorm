"""0.1.27 üzerine sözleşme taslağı. Resmi taşıma yoktur."""

from datetime import datetime, timedelta, timezone

import pytest
import socket
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.clmprep import (
    accept_event,
    add_material,
    add_representation,
    bind_library_clause,
    cancel_representation,
    draft_event_map,
    evaluate_authority,
    intake_clm,
    link_material,
    nexus_propose,
    nexus_view,
    observe_person,
    read_snapshot,
    record_observation,
    seal_snapshot,
)
from mdorm.errors import MdormError
from mdorm.jsonutil import sha256_text
from mdorm.official_port import NETWORK_ATTEMPTS, format_check, verify_company, verify_person
from mdorm.party import utcnow
from mdorm.security import Principal, fixture_by_position
from mdorm.taxonomy import check_party_roles, import_taxonomy, load_taxonomy, review_required_clauses
from mdorm.validators import sentetik_vkn
from ulid import ULID


def principal(position: str) -> Principal:
    raw = fixture_by_position(position)
    return Principal(raw["sub"], raw["position_code"], raw["position_title"], tuple(raw["roles"]), tuple(raw["sektor"]), tuple(raw["firma"]))


def _party(session: Session, party_id: str, party_type: str, firma: str, title: str) -> None:
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
              data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
              requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :code, :type, :title, :title, 'TR', false, 'sentetik', 'AKTIF', 1,
              'IC', ARRAY[:firma], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
              'u-dev-sorumlu', 'POZ-MDM-UZMAN-01', 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "code": party_id, "type": party_type, "title": title, "firma": firma, "now": utcnow()},
    )


def _contract(session: Session, contract_id: str, company: str, other: str, type_code: str = "SERBEST") -> None:
    from tests.db_sahip import kart_yaz

    kart_yaz(
        session,
        """
        INSERT INTO contract_card (
          id, code, party_a, party_b, company_party_id, type_code, status, gate1, gate2, valid_from, version
        ) VALUES (
          :id, :code, :a, :b, :a, :type_code, 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', '2026-01-01', 1
        )
        """,
        {"id": contract_id, "code": contract_id, "a": company, "b": other, "type_code": type_code},
    )


def _authority(session, writer, company, persons, mode, **extra):
    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    body = {
        "company_party_id": company,
        "person_party_ids": persons,
        "signature_mode": mode,
        "basis_ref": "SYN-DAYANAK",
        "basis_hash": sha256_text("sentetik-dayanak"),
        "source_version": "v1",
        "scope_note": "hizmet",
        "amount_limit": 1000,
        "currency": "TRY",
        "contract_type": "HIZMET",
        "valid_from": now - timedelta(days=1),
        "valid_to": now + timedelta(days=10),
    }
    body.update(extra)
    return add_representation(session, writer, body, now), now


def test_kapali_tasima_basari_sayilmaz(monkeypatch):
    def fail_connect(*_args, **_kwargs):
        raise AssertionError("dış ağ açıldı")

    monkeypatch.setattr(socket, "create_connection", fail_connect)
    assert NETWORK_ATTEMPTS == 0
    assert verify_company({})["durum"] == "NOT_CONFIGURED"
    person = verify_person({})
    assert person["temsil_yetkisi"] is False and person["imza_yetkisi"] is False
    assert verify_company({"transport": "ACIK"})["durum"] == "NOT_AUTHORIZED"
    assert verify_person({"kesinti": True})["durum"] == "UNAVAILABLE"
    assert format_check("VKN", sentetik_vkn())["durum"] == "REVIEW"


def test_sentetik_eslesme_resmi_kanit_olmaz(clean):
    with Session(clean) as session:
        result = observe_person(session, {"allow_synthetic": True, "fixture_id": "SYN-KISI-1"}, "kisi-1", utcnow())
        assert result["durum"] == "MATCH" and result["sentetik"] is True and result["resmi_kanit"] is False
        with pytest.raises(MdormError):
            record_observation(session, {**result, "resmi_kanit": True}, "kisi-1", utcnow())
        session.rollback()


def test_yetki_sirket_eslesmesi_ve_kimlik_kaydi(clean):
    writer = principal("POZ-MDM-UZMAN-01")
    other = principal("POZ-MDM-UZMAN-02")
    approver = principal("POZ-MDM-KONTROL-01")
    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    with Session(clean) as session:
        _party(session, "sirket-a", "TUZEL", "702", "Sentetik A")
        _party(session, "sirket-b", "TUZEL", "701", "Sentetik B")
        _party(session, "kisi-1", "GERCEK", "702", "Kişi Bir")
        _party(session, "kisi-2", "GERCEK", "702", "Kişi İki")
        _party(session, "kisi-b", "GERCEK", "701", "Kişi B")
        _contract(session, "sz-1", "sirket-a", "sirket-b")
        _contract(session, "sz-b", "sirket-b", "sirket-a")
        with pytest.raises(MdormError):
            _authority(session, other, "sirket-a", ["kisi-b"], "TEK")
        authority, moment = _authority(session, writer, "sirket-a", ["kisi-1", "kisi-2"], "MUSTEREK")
        legal = {"legal_at": moment, "signer_party_ids": ["kisi-1"], "contract_type": "HIZMET", "amount": 100, "currency": "TRY", "identity_status": "MATCH"}
        assert evaluate_authority(session, authority["id"], legal)["kombinasyon"] == "EKSIK"
        legal["signer_party_ids"] = ["kisi-1", "kisi-1"]
        assert evaluate_authority(session, authority["id"], legal)["kombinasyon"] == "TEKRAR"
        legal["signer_party_ids"] = ["kisi-1", "kisi-2"]
        ready = evaluate_authority(session, authority["id"], legal)
        assert ready["kombinasyon"] == "TAMAM" and ready["uygun"] is False and ready["hukuk_kapisi"] == "ACIK"
        legal["amount"] = 5000
        assert evaluate_authority(session, authority["id"], legal)["kod"] == "LIMIT"
        legal["amount"] = 100
        with pytest.raises(MdormError) as wrong_company:
            seal_snapshot(session, approver, "sz-b", authority["id"], legal, moment)
        assert wrong_company.value.kod == "KAPSAM"
        with pytest.raises(MdormError):
            seal_snapshot(session, writer, "sz-1", authority["id"], legal, moment)
        sealed = seal_snapshot(session, approver, "sz-1", authority["id"], legal, moment)
        assert sealed["identity_status"]["kisi-1"]["durum"] == "NOT_CONFIGURED"
        assert sealed["sozlesme_durumu"] == "KAPI1_BEKLIYOR"
        observe_person(session, {"allow_synthetic": True, "fixture_id": "SYN-KISI-1"}, "kisi-1", moment)
        observe_person(session, {"allow_synthetic": True, "fixture_id": "SYN-KISI-1"}, "kisi-2", moment)
        sealed_again = seal_snapshot(session, approver, "sz-1", authority["id"], {**legal, "identity_status": "MISMATCH"}, moment)
        stored = read_snapshot(session, sealed_again["id"])
        assert stored["body"]["identity_status"]["kisi-1"]["durum"] == "MATCH"
        assert stored["body"]["identity_status"]["kisi-1"]["sentetik"] is True
        assert stored["body"]["identity_status"]["kisi-1"]["resmi_kanit"] is False
        first_hash = read_snapshot(session, sealed["id"])["body_hash"]
        session.execute(text("UPDATE party SET title_raw = 'Değişen' WHERE id = 'sirket-a'"))
        cancel_representation(session, approver, authority["id"], moment)
        assert read_snapshot(session, sealed["id"])["body_hash"] == first_hash
        with pytest.raises(Exception):
            session.execute(text("UPDATE signature_snapshot SET sealed_by = 'baskasi' WHERE id = :id"), {"id": sealed["id"]})
        session.rollback()


def test_malzeme_ve_olay(clean):
    writer = principal("POZ-MDM-UZMAN-01")
    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    with Session(clean) as session:
        _party(session, "sirket-a", "TUZEL", "702", "A")
        _party(session, "sirket-b", "TUZEL", "701", "B")
        _contract(session, "sz-2", "sirket-a", "sirket-b")
        first = add_material(session, writer, {"source_system": "LOGO", "tenant": "702", "code": "MLZ-1", "kind": "MAL", "source_version": "1", "scope_firma": ["702"]}, now)
        second = add_material(session, writer, {"source_system": "ERP", "tenant": "702", "code": "MLZ-1", "kind": "HIZMET", "source_version": "1", "scope_firma": ["702"]}, now)
        passive = add_material(session, writer, {"source_system": "LOGO", "tenant": "702", "code": "MLZ-0", "kind": "MAL", "source_version": "1", "scope_firma": ["702"], "active": False}, now)
        foreign = add_material(session, principal("POZ-MDM-UZMAN-02"), {"source_system": "LOGO", "tenant": "701", "code": "MLZ-9", "kind": "MAL", "source_version": "1", "scope_firma": ["701"]}, now)
        assert first["id"] != second["id"] and first["sku_eslendi"] is False
        link_material(session, writer, "sz-2", first["id"], now)
        with pytest.raises(MdormError):
            link_material(session, writer, "sz-2", passive["id"], now)
        with pytest.raises(MdormError):
            link_material(session, writer, "sz-2", foreign["id"], now)
        first_event = accept_event(session, {"idempotency_key": "e1", "content": {"n": 1}, "subject_ref": "sz-2", "source_sequence": 2, "correlation_id": "c1"}, now)
        replay = accept_event(session, {"idempotency_key": "e1", "content": {"n": 1}, "subject_ref": "sz-2", "source_sequence": 2, "correlation_id": "c1"}, now)
        assert replay["yineleme"] is True and replay["uygulandi"] is False and replay["id"] == first_event["id"]
        with pytest.raises(MdormError):
            accept_event(session, {"idempotency_key": "e1", "content": {"n": 2}, "subject_ref": "sz-2", "correlation_id": "c1"}, now)
        assert accept_event(session, {"idempotency_key": "e2", "content": {"n": 0}, "subject_ref": "sz-2", "source_sequence": 1, "correlation_id": "c1"}, now)["durum"] == "SIRASIZ"
        assert intake_clm({"event_type": "bilinmeyen"})["durum"] == "UNMAPPED"
        assert draft_event_map()["uygulandi"] is False
        view = nexus_view({"id": "sirket-a", "party_type": "TUZEL", "status": "AKTIF", "scope_firma": ["702"], "tckn": "gizli", "identifiers": []})
        assert "tckn" not in view and "identifiers" not in view["gorunen"]
        assert nexus_propose(principal("POZ-SVC-NEXUS"), {"golge": True, "correlation_id": "c1"})["uygulandi"] is False
        with pytest.raises(MdormError):
            nexus_propose(principal("POZ-SVC-NEXUS"), {"eylem": "YAYIN"})
        session.rollback()


def test_taksonomi_sayilari_ve_eksik_madde(clean):
    data = load_taxonomy()
    assert len(data["types"]) == 28
    assert len(data["clauses"]) == 67
    assert len(data["matrix"]) == 786
    assert data["source_sha256"] == "1da6f4ad53e3aa99937740440fbb0a8507a5c8ed6fc2ee26651c2dcb45773fcf"
    type_codes = {item["code"] for item in data["types"]}
    clause_codes = {item["code"] for item in data["clauses"]}
    assert {item["type_code"] for item in data["matrix"]} <= type_codes
    assert {item["clause_code"] for item in data["matrix"]} <= clause_codes
    writer = principal("POZ-MDM-UZMAN-01")
    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    with Session(clean) as session:
        first = import_taxonomy(session)
        second = import_taxonomy(session)
        assert first["tur"] == second["tur"] == 28
        assert first["madde"] == second["madde"] == 67
        assert first["matris"] == second["matris"] == 786
        assert first["katalog"] == 28
        roles = check_party_roles(session, "CT-01", data["types"][0]["party_roles"])
        assert roles["uygun"] is True and roles["hukuki_gorus"] is False
        assert check_party_roles(session, "CT-01", ["Yok"])["uygun"] is False
        _party(session, "sirket-a", "TUZEL", "702", "A")
        _party(session, "sirket-b", "TUZEL", "701", "B")
        _contract(session, "sz-ct", "sirket-a", "sirket-b", "CT-01")
        empty = review_required_clauses(session, "sz-ct")
        assert empty["durum"] == "REVIEW" and empty["karar"] is False and empty["eksik"]
        one = data["matrix"][0]
        if one["type_code"] == "CT-01":
            bind_library_clause(session, writer, "sz-ct", one["clause_code"], "Sentetik hüküm alıntısı", now)
            after = review_required_clauses(session, "sz-ct")
            assert one["clause_code"] not in after["eksik"]
            assert after["karar"] is False
        session.rollback()


def _headers(client, position: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def test_taslak_http_dogrulama_kapali(client):
    closed = client.post(
        "/v1/taslak/sozlesme-entegrasyon/dogrula/sirket",
        json={},
        headers=_headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert closed.status_code == 200
    body = closed.json()
    assert body["taslak"] is True
    assert body["durum"] == "NOT_CONFIGURED"
    assert body["resmi_kanit"] is False
    assert body["ag"] is False
    synthetic = client.post(
        "/v1/taslak/sozlesme-entegrasyon/dogrula/kisi",
        json={"allow_synthetic": True, "fixture_id": "SYN-KISI-1", "subject_ref": "kisi-http"},
        headers=_headers(client, "POZ-MDM-UZMAN-01"),
    )
    assert synthetic.status_code == 200
    seen = synthetic.json()
    assert seen["durum"] == "MATCH" and seen["sentetik"] is True and seen["resmi_kanit"] is False
    assert seen["temsil_yetkisi"] is False


def test_bilinmeyen_tavan_tutarli_sozlesmede_kapanir(clean):
    from sqlalchemy.exc import IntegrityError

    writer = principal("POZ-MDM-UZMAN-01")
    with Session(clean) as session:
        _party(session, "sirket-a", "TUZEL", "702", "A")
        _party(session, "kisi-1", "GERCEK", "702", "Kişi")
        with pytest.raises(MdormError) as refused:
            _authority(session, writer, "sirket-a", ["kisi-1"], "TEK", unlimited=True, amount_limit=1000)
        assert refused.value.kod == "LIMIT"
        unknown, moment = _authority(session, writer, "sirket-a", ["kisi-1"], "TEK", amount_limit=None, unlimited=False)
        legal = {"legal_at": moment, "signer_party_ids": ["kisi-1"], "contract_type": "HIZMET", "amount": 10, "currency": "TRY"}
        closed = evaluate_authority(session, unknown["id"], legal)
        assert closed["uygun"] is False and closed["kombinasyon"] == "BILINMIYOR"
        bare = dict(legal)
        bare.pop("amount")
        assert evaluate_authority(session, unknown["id"], bare)["kombinasyon"] == "TAMAM"
        open_limit, moment = _authority(session, writer, "sirket-a", ["kisi-1"], "TEK", amount_limit=None, unlimited=True, currency=None)
        legal["amount"] = 10**9
        assert evaluate_authority(session, open_limit["id"], legal)["kombinasyon"] == "TAMAM"
        with pytest.raises(IntegrityError):
            session.execute(
                text(
                    """
                    INSERT INTO representation_authority (
                      id, company_party_id, valid_from, valid_to, signature_mode, basis_ref, basis_hash,
                      source_version, scope_note, amount_limit, unlimited, scope_firma, scope_sektor, created_by, created_at
                    ) VALUES (
                      'celiski', 'sirket-a', :start, :end, 'TEK', 'dayanak', :digest,
                      'v1', '', 5, true, ARRAY['702'], ARRAY['04'], 'u', :start
                    )
                    """
                ),
                {"start": moment, "end": moment + timedelta(days=1), "digest": "c" * 64},
            )
        session.rollback()
