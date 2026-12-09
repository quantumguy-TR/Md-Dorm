"""Sentetik bayrak bilet ister. Ebeveyn eşlemesi tabloyu da tutar."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0057_sentetik_bilet"
down_revision = "0056_sentetik_bayrak"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0057_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0057_down.sql")))
