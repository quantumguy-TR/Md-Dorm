"""Ürün ağacı bağında teyit bekleyen satır sayısı (14 Aralık 2026 kararı)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0078_recete_teyit"
down_revision = "0077_esleme_esik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0078_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0078_down.sql")))
