"""Toplu aktarım kod listeleri."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0071_aktarim_kod"
down_revision = "0070_aktarim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0071_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0071_down.sql")))
