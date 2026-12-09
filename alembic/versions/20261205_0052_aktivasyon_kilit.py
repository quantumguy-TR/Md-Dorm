"""Aktivasyon sütunu uygulama yazısına kapalıdır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0052_aktivasyon_kilit"
down_revision = "0051_aday_ad"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0052_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0052_down.sql")))
