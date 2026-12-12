"""Toplu aktarım üretim ana verisi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0074_aktarim_uretim"
down_revision = "0073_sicil"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0074_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0074_down.sql")))
