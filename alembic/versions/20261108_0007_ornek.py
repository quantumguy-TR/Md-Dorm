"""Sentetik örnek parametre. Üretim PRM değeri yazılmaz."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0007_ornek"
down_revision = "0006_dis"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0007_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0007_down.sql")))
