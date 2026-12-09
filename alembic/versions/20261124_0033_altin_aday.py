"""CLM altın aday kuyruğu. Onay satırı yalnız eklenir. Otomatik altın kayıt yoktur."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0033_altin_aday"
down_revision = "0032_surum_tekillik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0033_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0033_down.sql")))
