"""Alembic göçü geri alınır ve yeniden kurulur. MDM-N-010 göç geri alınabilirliği bu pakette ölçülür; madde metni 40a'da yoktur."""

import os
from pathlib import Path

from alembic import command
from alembic.config import Config

from tests.env_gate import require_migrate_database


def test_gorm_geri_alinir():
    require_migrate_database()
    root = Path(__file__).resolve().parents[1]
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
    os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"]
    config = Config(str(root / "alembic.ini"))
    try:
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        command.upgrade(config, "head")
    finally:
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous


def test_dolu_erisim_gocu_ozeti_korur_ve_tetik_acik():
    """0008 sıra doldurur. Eski row_hash değişmez. Tetikler göç sonunda açıktır."""
    require_migrate_database()
    from sqlalchemy import create_engine, text

    root = Path(__file__).resolve().parents[1]
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
    os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"]
    config = Config(str(root / "alembic.ini"))
    engine = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    stamp = os.urandom(4).hex()
    access_hash = "a" * 64
    certificate_hash = "b" * 64
    access_id = "tarihsel-erisim-" + stamp
    certificate_id = "tarihsel-tutanak-" + stamp
    try:
        command.upgrade(config, "head")
        command.downgrade(config, "0007_ornek")
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO access_audit (
                      id, actor, position_code, object_ref, masked, detail, prev_hash, row_hash, created_at
                    ) VALUES (
                      :id, 'u', 'POZ', 'party:eski', false, '{}'::jsonb, NULL, :digest, '2020-01-01T00:00:00Z'
                    )
                    """
                ),
                {"digest": access_hash, "id": access_id},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO destruction_certificate (
                      id, entity_type, entity_id, method, fields, prev_hash, row_hash, actor, created_at
                    ) VALUES (
                      :id, 'party', 'eski', 'TAKMA_AD', ARRAY['title_raw'], NULL, :digest, 'u', '2020-01-01T00:00:00Z'
                    )
                    """
                ),
                {"digest": certificate_hash, "id": certificate_id},
            )
        command.upgrade(config, "head")
        with engine.begin() as conn:
            access = conn.execute(text("SELECT seq, row_hash FROM access_audit WHERE id = :id"), {"id": access_id}).one()
            certificate = conn.execute(text("SELECT seq, row_hash FROM destruction_certificate WHERE id = :id"), {"id": certificate_id}).one()
            assert str(access.row_hash).strip() == access_hash
            assert str(certificate.row_hash).strip() == certificate_hash
            assert int(access.seq) == 1
            assert int(certificate.seq) == 1
            enabled = conn.execute(
                text(
                    """
                    SELECT tgname, tgenabled FROM pg_trigger
                    WHERE tgname IN (
                      'access_audit_no_update', 'certificate_no_update',
                      'access_audit_chain', 'destruction_certificate_chain'
                    )
                    ORDER BY tgname
                    """
                )
            ).all()
            assert {row.tgname for row in enabled} == {
                "access_audit_no_update",
                "certificate_no_update",
                "access_audit_chain",
                "destruction_certificate_chain",
            }
            assert {row.tgenabled for row in enabled} == {"O"}
        from sqlalchemy.exc import DBAPIError

        import pytest

        with pytest.raises(DBAPIError, match="salt ekleme"):
            with engine.begin() as conn:
                conn.execute(text("UPDATE access_audit SET actor = 'boz' WHERE id = :id"), {"id": access_id})
    finally:
        command.upgrade(config, "head")
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous


def test_0024_inis_0022_tetigini_birakir():
    require_migrate_database()
    import pytest
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import DBAPIError

    root = Path(__file__).resolve().parents[1]
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
    os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"]
    config = Config(str(root / "alembic.ini"))
    engine = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    try:
        command.upgrade(config, "head")
        with engine.connect() as conn:
            before = set(conn.execute(text("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'apivom_%' AND NOT tgisinternal")).scalars())
        command.downgrade(config, "0023_clm_dogrulama")
        with engine.connect() as conn:
            after = set(conn.execute(text("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'apivom_%' AND NOT tgisinternal")).scalars())
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        assert version == "0023_clm_dogrulama"
        hold = {name for name in before if name.startswith("apivom_budget_hold_")}
        assert hold == {"apivom_budget_hold_no_delete", "apivom_budget_hold_no_truncate"}
        assert after == before - hold and len(after) >= 20
        with pytest.raises(DBAPIError, match="salt ekleme"):
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO apivom_evidence (
                          id, card, provider, route, purpose, observed_at, response_sha256,
                          cached, charged, cost_usd, synthetic, official_proof, masked_body
                        ) VALUES (
                          'k-0024', 'KART01', 'APIVOM_ATLAS_MERSIS', '/', 'ONBOARDING', now(), repeat('a', 64),
                          false, false, 0, true, false, '{}'::jsonb
                        )
                        """
                    )
                )
                conn.execute(text("UPDATE apivom_evidence SET route = 'boz' WHERE id = 'k-0024'"))
    finally:
        command.upgrade(config, "head")
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous


def test_yikici_goc_party_dusurmez():
    require_migrate_database()
    import pytest
    from sqlalchemy import create_engine, text

    root = Path(__file__).resolve().parents[1]
    previous = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
    os.environ["MDORM_DATABASE_URL_OWNER"] = os.environ["MDORM_MIGRATE_DATABASE_URL_OWNER"]
    config = Config(str(root / "alembic.ini"))
    try:
        command.upgrade(config, "head")
        with pytest.raises(Exception):
            command.downgrade(config, "0001_wp00")
        engine = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
        with engine.connect() as conn:
            assert conn.execute(text("SELECT to_regclass('public.party')")).scalar() == "party"
    finally:
        os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
        command.upgrade(config, "head")
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if previous:
            os.environ["MDORM_DATABASE_URL_OWNER"] = previous
