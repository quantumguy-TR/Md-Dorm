"""Banka, maliyet, marka, lokasyon, lojistik, gümrük ve kalite."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0013_ticaret"
down_revision = "0012_hukuk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0013_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0013_down.sql")))
