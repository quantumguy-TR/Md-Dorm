"""Apivom tetik ve yetki düzeltmesi. 0.1.78 başı 0023 olan veritabanı da korunur."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0024_apivom_yetki"
down_revision = "0023_clm_dogrulama"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0024_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0024_down.sql")))
