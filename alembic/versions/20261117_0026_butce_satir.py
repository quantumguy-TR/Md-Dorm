"""Bütçe ayırması satır satır. Eski satır taze ayırmayı düşürmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0026_butce_satir"
down_revision = "0025_butce_ayirma"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0026_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0026_down.sql")))
