"""Referans değerine teyit sütunu. Teyitsiz değer katalog denetiminde kesin sayılmaz."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0064_referans_teyit"
down_revision = "0063_nexus_damga"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0064_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0064_down.sql")))
