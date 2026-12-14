"""Maliyet tasarımı kataloğu: canlı maliyet katmanları, sapma, maliyet ana verisi, R-MAL (14 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0082_maliyet_tasarim"
down_revision = "0081_kisi_kurum_bag"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0082_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0082_down.sql")))
