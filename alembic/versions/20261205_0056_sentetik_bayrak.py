"""Sentetik kayıt bayrağı ve kapı 2 hukuk durumu."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0056_sentetik_bayrak"
down_revision = "0055_sentetik_temizle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0056_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0056_down.sql")))
