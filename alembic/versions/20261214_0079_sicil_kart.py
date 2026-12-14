"""TOBB Şirket Kartı 01-04 alanları (14 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0079_sicil_kart"
down_revision = "0078_recete_teyit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0079_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0079_down.sql")))
