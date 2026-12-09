"""Yayın tekilliği sürümle uyumludur. Onay kaydı yalnız eklenir."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0032_surum_tekillik"
down_revision = "0031_yazma_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0032_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0032_down.sql")))
