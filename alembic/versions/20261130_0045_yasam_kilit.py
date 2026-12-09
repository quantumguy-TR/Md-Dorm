"""Yaşam aşağı iner. Doğrudan yazma uygulama rolünden alınır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0045_yasam_kilit"
down_revision = "0044_yasam_esleme"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0045_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0045_down.sql")))
