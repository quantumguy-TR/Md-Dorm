"""Unvan benzerliği için GiST dizini."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0066_unvan_gist"
down_revision = "0065_nexus_kalite_anahtar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0066_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0066_down.sql")))
