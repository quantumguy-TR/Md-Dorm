"""Sentetik bayrak satırın doğum işlemini ve özetini tutar."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0058_sentetik_dogum"
down_revision = "0057_sentetik_bilet"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0058_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0058_down.sql")))
