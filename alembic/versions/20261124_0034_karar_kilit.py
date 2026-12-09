"""Karar yazımı yalnız tanımlı fonksiyondadır. Kuyruk doluysa geri alma durur."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0034_karar_kilit"
down_revision = "0033_altin_aday"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0034_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0034_down.sql")))
