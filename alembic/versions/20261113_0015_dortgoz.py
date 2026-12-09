"""Lokasyon, taraf rolü ve sözleşme kartı dört göz sütunları."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0015_dortgoz"
down_revision = "0014_uretim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0015_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0015_down.sql")))
