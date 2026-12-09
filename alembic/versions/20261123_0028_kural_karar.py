"""Açık Nexus kural önerisinde karar kimliği tektir."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0028_kural_karar"
down_revision = "0027_nexus_dikey"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0028_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0028_down.sql")))
