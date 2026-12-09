"""Veri Yönetimi kuyruğu ve doğrulama isteği."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0042_steward_dogrulama"
down_revision = "0041_istisna_sirket"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0042_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0042_down.sql")))
