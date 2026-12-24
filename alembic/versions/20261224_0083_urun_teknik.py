"""Ürün teknik bilgisi: kimyasal kimlik, taşıma tehlikesi, spesifikasyon, belge bağı (24 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0083_urun_teknik"
down_revision = "0082_maliyet_tasarim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0083_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0083_down.sql")))
