"""Veritabanı yetkisi, ICU sıralama ve zincir kurcalama. MDM-N-006 G-07 BRM18-006."""

import os

import pytest
from sqlalchemy import create_engine, text


def test_mdm_n006_collation_ve_yetki(client, clean):
    with clean.connect() as conn:
        match = conn.execute(text("SELECT 'İSTANBUL' = 'istanbul' COLLATE mdorm_tr_ci")).scalar()
        distinct = conn.execute(text("SELECT 'İSTANBUL' = 'ISTANBUL' COLLATE mdorm_tr_ci")).scalar()
        order = conn.execute(
            text(
                """
                SELECT string_agg(n, ' | ' ORDER BY n COLLATE mdorm_tr)
                FROM (VALUES ('Ceyhan'),('Çanakkale'),('Iğdır'),('İstanbul'),('izmir'),('Samsun'),('Şanlıurfa')) v(n)
                """
            )
        ).scalar()
    assert match is True
    assert distinct is False
    assert order == "Ceyhan | Çanakkale | Iğdır | İstanbul | izmir | Samsun | Şanlıurfa"

    app = create_engine(os.environ["MDORM_DATABASE_URL"])
    with pytest.raises(Exception):
        with app.begin() as conn:
            conn.execute(text("DELETE FROM party"))
    with pytest.raises(Exception):
        with app.begin() as conn:
            conn.execute(text("UPDATE audit_log SET action = 'BOZ'"))

    client.post(
        "/v1/controls/payment-window",
        headers={"Authorization": client.get("/v1/health").headers.get("x-correlation-id", ""), "Idempotency-Key": "yok"},
    )
    # Zincire bir satır yazmak için health yetmez. Doğrulama ucu denetim rolüyle boş zinciri de doğrular.
    from mdorm.security import fixture_by_position

    token = client.app.state.tokens.issue(fixture_by_position("POZ-DENETIM-01"), "x")
    verified = client.get("/v1/audit/verify", headers={"Authorization": f"Bearer {token}"})
    assert verified.json()["denetim"]["tamam"] is True


def test_zincir_kurcalama_yakalanir(client, clean):
    from ulid import ULID

    from mdorm.auditlog import verify_audit
    from mdorm.security import fixture_by_position
    from mdorm.validators import sentetik_vkn
    from sqlalchemy.orm import Session

    token = client.app.state.tokens.issue(fixture_by_position("POZ-MDM-UZMAN-01"), "x")
    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Zincir Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())},
    )
    assert opened.status_code == 201, opened.text
    with pytest.raises(Exception):
        with clean.begin() as conn:
            conn.execute(text("UPDATE audit_log SET action = 'BOZ' WHERE seq = 1"))
    conn = clean.connect()
    trans = conn.begin()
    try:
        conn.execute(text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_no_update"))
        conn.execute(text("UPDATE audit_log SET action = 'BOZ' WHERE seq = 1"))
        conn.execute(text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_no_update"))
        report = verify_audit(Session(bind=conn))
        assert report["tamam"] is False
    finally:
        trans.rollback()
        conn.close()
