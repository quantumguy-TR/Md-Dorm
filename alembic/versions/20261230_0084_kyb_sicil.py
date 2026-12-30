"""fraud.com KYB Radar arama sonucu sicil kaynağı (30 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0084_kyb_sicil"
down_revision = "0083_urun_teknik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0084_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0084_down.sql")))
