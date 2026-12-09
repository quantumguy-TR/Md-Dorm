"""Pasif kimlik, parola zarfı ve olay yazma kilidi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0047_kimlik_zarf"
down_revision = "0046_kimlik_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0047_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0047_down.sql")))
