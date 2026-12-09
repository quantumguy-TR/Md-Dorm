"""Kartın karşı tarafı ile aktivasyon tarafı ayrılır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0049_kart_taraf"
down_revision = "0048_zarf_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0049_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0049_down.sql")))
