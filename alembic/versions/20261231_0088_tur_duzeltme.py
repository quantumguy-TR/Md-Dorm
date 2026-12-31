"""Kart türü düzeltmesi: yalnız TCKN taşıyan "tüzel" kartlar için TÜZEL → GERÇEK önerisi ve onayı (31 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0088_tur_duzeltme"
down_revision = "0087_kyb_aday"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0088_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0088_down.sql")))
