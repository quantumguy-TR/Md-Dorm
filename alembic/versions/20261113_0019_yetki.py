"""Giriş denetimine yetki olayı."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0019_yetki"
down_revision = "0018_hesap"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0019_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0019_down.sql")))
