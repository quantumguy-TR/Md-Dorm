"""Ürün, organizasyon ve müşteri ambalajı dört göz sütunları."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0017_urun"
down_revision = "0016_yasam"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0017_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0017_down.sql")))
