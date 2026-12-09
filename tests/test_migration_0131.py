"""0009 kartı 0010 yükseltmesinde durur ve geri alınır."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from ulid import ULID

from tests.env_gate import require_migrate_database


def test_0009_karti_0010_sonrasi_durur():
    require_migrate_database()
    root = Path(__file__).resolve().parents[1]
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"]
    config = Config(str(root / "alembic.ini"))
    engine = create_engine(os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"])
    contract_id = "soz-" + str(ULID())
    try:
        command.upgrade(config, "head")
        command.downgrade(config, "0009_sozlesme_taslak")
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO contract_card (
                      id, code, party_a, party_b, company_party_id, type_code, status, gate1, gate2, valid_from, version
                    ) VALUES (
                      :id, :id, 'eski-taraf', 'eski-taraf', 'eski-taraf', 'SERBEST', 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', '2026-01-01', 1
                    )
                    """
                ),
                {"id": contract_id},
            )
        command.upgrade(config, "head")
        with engine.begin() as conn:
            row = conn.execute(
                text("SELECT status, gate1, type_code FROM contract_card WHERE id = :id"),
                {"id": contract_id},
            ).one()
            assert row.status == "KAPI1_BEKLIYOR" and row.gate1 == "BEKLIYOR" and row.type_code == "SERBEST"
            assert conn.execute(text("SELECT count(*) FROM contract_document")).scalar() == 0
            assert conn.execute(text("SELECT count(*) FROM clm_field_map")).scalar() == 16
        command.downgrade(config, "0009_sozlesme_taslak")
        with engine.begin() as conn:
            row = conn.execute(text("SELECT status FROM contract_card WHERE id = :id"), {"id": contract_id}).one()
            assert row.status == "KAPI1_BEKLIYOR"
            assert conn.execute(text("SELECT to_regclass('public.contract_document')")).scalar() is None
        command.upgrade(config, "head")
    finally:
        command.upgrade(config, "head")
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
