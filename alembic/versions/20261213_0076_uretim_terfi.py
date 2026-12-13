"""Üretim ana verisinin asıl kayda geçişi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0076_uretim_terfi"
down_revision = "0075_risk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0076_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0076_down.sql")))
