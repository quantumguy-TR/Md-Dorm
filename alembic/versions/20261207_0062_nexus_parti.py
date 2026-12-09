"""Nexus hazırlığı salt okunur ve maskeli. İniş 0061 tablolarını kaldırır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0062_nexus_parti"
down_revision = "0061_sentetik_ebeveyn"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0062_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0062_down.sql")))
