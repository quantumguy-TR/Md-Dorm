"""Parti damgası doğum kimliğindedir. Birleştirme aktörü biletten okunur."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0063_nexus_damga"
down_revision = "0062_nexus_parti"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0063_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0063_down.sql")))
