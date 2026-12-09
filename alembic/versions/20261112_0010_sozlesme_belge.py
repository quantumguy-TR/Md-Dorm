"""Sözleşme belgesi ve alan önerisi. 0009 sonrası. Kart düşürülmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0010_sozlesme_belge"
down_revision = "0009_sozlesme_taslak"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0010_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0010_down.sql")))
