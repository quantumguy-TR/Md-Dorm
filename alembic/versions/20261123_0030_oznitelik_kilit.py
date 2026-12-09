"""Yayın kilidi, değer güncelleme yetkisi ve alan adı satır sonu."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0030_oznitelik_kilit"
down_revision = "0029_alan_katalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0030_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0030_down.sql")))
