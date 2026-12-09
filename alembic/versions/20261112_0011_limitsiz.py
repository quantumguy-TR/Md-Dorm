"""Temsil tutarında limitsiz bayrağı. 0010 sonrası, yalnız ekleme."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0011_limitsiz"
down_revision = "0010_sozlesme_belge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0011_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0011_down.sql")))
