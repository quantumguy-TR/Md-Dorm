"""Parola zarfı zorunlu. Olay kutusu ve kart tek yazılır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0048_zarf_kilit"
down_revision = "0047_kimlik_zarf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0048_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0048_down.sql")))
