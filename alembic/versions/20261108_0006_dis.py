"""GTIN, ilgili kişi başvurusu ve sentetik Logo eşlemesi. Değer eklenmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0006_dis"
down_revision = "0005_yasam"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0006_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0006_down.sql")))
