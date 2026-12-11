"""Kural rolleri yerel hesaplara verilir."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0069_kural_rolleri"
down_revision = "0068_hesap_denetim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0069_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0069_down.sql")))
