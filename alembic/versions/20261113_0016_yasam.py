"""Yaşam döngüsü geçişi dört göz sütunları."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0016_yasam"
down_revision = "0015_dortgoz"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0016_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0016_down.sql")))
