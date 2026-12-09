"""Apivom kanıt tabloları. official_proof kilitli kalır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0022_apivom"
down_revision = "0021_lokasyon"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0022_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0022_down.sql")))
