"""KYB unvan adayı: vergi numarasıyla bulunamayan karta unvanla bulunan, MERSİS ile doğrulanan aday (30 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0087_kyb_aday"
down_revision = "0086_aktarim_party_idx"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0087_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0087_down.sql")))
