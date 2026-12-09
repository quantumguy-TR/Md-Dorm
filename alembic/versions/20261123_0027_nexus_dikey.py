"""Nexus dikey listesi. grup boşalır. 09 muhasebe notu."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0027_nexus_dikey"
down_revision = "0026_butce_satir"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0027_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0027_down.sql")))
