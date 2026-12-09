"""Bütçe ayrımı. Eski ayırma on dakika sonra düşer."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0025_butce_ayirma"
down_revision = "0024_apivom_yetki"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0025_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0025_down.sql")))
