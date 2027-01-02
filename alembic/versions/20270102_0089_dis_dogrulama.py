"""Yabancı iş ortağı doğrulaması: ülke sicilleri ve KDV servisleri (2 Ocak 2027)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0089_dis_dogrulama"
down_revision = "0088_tur_duzeltme"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0089_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0089_down.sql")))
