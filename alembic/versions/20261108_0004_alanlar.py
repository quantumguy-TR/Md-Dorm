"""Ürün, organizasyon, sözleşme kartı ve birleştirme. Katalog boştur."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0004_alanlar"
down_revision = "0003_etki"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0004_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0004_down.sql")))
