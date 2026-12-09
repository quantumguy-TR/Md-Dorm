"""Kural yürürlük etki kaydı. MDM-F-032 geri alma salt eklemeli izle yapılır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0003_etki"
down_revision = "0002_dilim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0003_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0003_down.sql")))
