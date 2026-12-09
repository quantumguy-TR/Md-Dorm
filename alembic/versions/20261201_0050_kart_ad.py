"""Aktivasyon tarafı kartta adı geçmek zorundadır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0050_kart_ad"
down_revision = "0049_kart_taraf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0050_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0050_down.sql")))
