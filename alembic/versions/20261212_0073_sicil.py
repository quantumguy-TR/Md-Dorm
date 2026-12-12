"""Tüzel kişi ticaret sicili kaydı ve yetkilileri."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0073_sicil"
down_revision = "0072_dogum_hizi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0073_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0073_down.sql")))
