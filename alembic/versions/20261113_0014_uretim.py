"""Üretim, insan kaynakları, ortak hizmet ve raporlama hiyerarşisi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0014_uretim"
down_revision = "0013_ticaret"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0014_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0014_down.sql")))
