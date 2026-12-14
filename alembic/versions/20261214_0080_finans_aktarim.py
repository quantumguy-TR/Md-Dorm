"""Finans ana verisi için ara tablo veri setleri (14 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0080_finans_aktarim"
down_revision = "0079_sicil_kart"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0080_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0080_down.sql")))
