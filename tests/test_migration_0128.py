"""0008 verisi 0009 yükseltmesinde korunur ve geri alınır."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from ulid import ULID

from tests.env_gate import require_migrate_database


def test_0008_verisi_0009_sonrasi_durur():
    require_migrate_database()
    root = Path(__file__).resolve().parents[1]
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"]
    config = Config(str(root / "alembic.ini"))
    engine = create_engine(os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"])
    party_id = "eski-" + str(ULID())
    contract_id = "soz-" + str(ULID())
    try:
        command.upgrade(config, "head")
        command.downgrade(config, "0008_zincir")
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO party (
                      id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
                      data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
                      requested_by, requested_by_position
                    ) VALUES (
                      :id, :id, 'TUZEL', 'Eski', 'Eski', 'TR', false, 'not', 'AKTIF', 1,
                      'IC', ARRAY['702'], ARRAY['04'], '', 'KULLANICI', '2026-01-01', now(),
                      'u', 'POZ'
                    )
                    """
                ),
                {"id": party_id},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO contract_card (
                      id, code, party_a, party_b, type_code, status, gate1, gate2, valid_from, version
                    ) VALUES (
                      :id, :id, :party, :party, 'SERBEST', 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', '2026-01-01', 1
                    )
                    """
                ),
                {"id": contract_id, "party": party_id},
            )
        command.upgrade(config, "head")
        with engine.begin() as conn:
            row = conn.execute(
                text("SELECT status, gate1, gate2, company_party_id FROM contract_card WHERE id = :id"),
                {"id": contract_id},
            ).one()
            assert row.status == "KAPI1_BEKLIYOR"
            assert row.gate1 == "BEKLIYOR" and row.gate2 == "BEKLIYOR"
            assert row.company_party_id == party_id
            assert conn.execute(text("SELECT count(*) FROM representation_authority")).scalar() == 0
        command.downgrade(config, "0008_zincir")
        with engine.begin() as conn:
            row = conn.execute(
                text("SELECT status, gate1 FROM contract_card WHERE id = :id"),
                {"id": contract_id},
            ).one()
            assert row.status == "KAPI1_BEKLIYOR" and row.gate1 == "BEKLIYOR"
            missing = conn.execute(text("SELECT to_regclass('public.signature_snapshot')")).scalar()
            assert missing is None
        command.upgrade(config, "head")
    finally:
        command.upgrade(config, "head")
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
