"""Sözleşme entegrasyon taslağı. 0008 sonrası. contract_card düşürülmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0009_sozlesme_taslak"
down_revision = "0008_zincir"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0009_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0009_down.sql")))
