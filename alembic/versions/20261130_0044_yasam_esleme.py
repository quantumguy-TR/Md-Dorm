"""Yaşam eşlemesi, kapı tetikleri ve teslim izi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0044_yasam_esleme"
down_revision = "0043_olay_izleme"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0044_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0044_down.sql")))
