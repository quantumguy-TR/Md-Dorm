"""Kimlik ürün yolundan yazılır. Onaylayan oturumdan gelir."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0046_kimlik_kilit"
down_revision = "0045_yasam_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0046_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0046_down.sql")))
