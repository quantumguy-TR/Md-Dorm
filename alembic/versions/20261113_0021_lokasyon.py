"""Lokasyon ve organizasyon kapsamı."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0021_lokasyon"
down_revision = "0020_kapsam"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0021_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0021_down.sql")))
