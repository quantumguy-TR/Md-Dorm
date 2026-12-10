"""Nexus kalite sorunu durumu ve parti anahtar sürümü."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0065_nexus_kalite_anahtar"
down_revision = "0064_referans_teyit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0065_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0065_down.sql")))
