"""Erişim zinciri sırası ve saklama onayı."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0008_zincir"
down_revision = "0007_ornek"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0008_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0008_down.sql")))
