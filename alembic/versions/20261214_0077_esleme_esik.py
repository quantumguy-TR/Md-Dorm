"""Mükerrer eşleme eşikleri (14 Aralık 2026 kararı)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0077_esleme_esik"
down_revision = "0076_uretim_terfi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0077_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0077_down.sql")))
