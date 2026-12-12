"""İş ortağı riski: kural bulgusu ve birim kararı."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0075_risk"
down_revision = "0074_aktarim_uretim"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0075_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0075_down.sql")))
