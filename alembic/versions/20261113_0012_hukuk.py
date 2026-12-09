"""Sözleşme merkezli hukuk ve finansal enstrümanlar."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0012_hukuk"
down_revision = "0011_limitsiz"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0012_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0012_down.sql")))
