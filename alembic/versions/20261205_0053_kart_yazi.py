"""Kart alanları uygulama rolüne kapalıdır. Aday bağlama aynı kuralı uygular."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0053_kart_yazi"
down_revision = "0052_aktivasyon_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0053_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0053_down.sql")))
