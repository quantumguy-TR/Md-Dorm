"""Katalog anahtarı ve ebeveyn bayrağı. İniş 0059 şemasına döner."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0061_sentetik_ebeveyn"
down_revision = "0060_sentetik_kimlik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0061_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0061_down.sql")))
    op.execute(text(sql_path("0061_geri.sql")))
