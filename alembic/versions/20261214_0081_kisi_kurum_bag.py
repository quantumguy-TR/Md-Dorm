"""Tekil kişi kartı ile kurum arasındaki yetkili/ortak bağı (14 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0081_kisi_kurum_bag"
down_revision = "0080_finans_aktarim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0081_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0081_down.sql")))
