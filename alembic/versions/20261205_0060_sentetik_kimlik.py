"""Bayrak satırın doğum kimliğine bağlanır. Anahtar takası temizlikte silmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0060_sentetik_kimlik"
down_revision = "0059_sentetik_yukleyici"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0060_up.sql")))
    op.execute(text(sql_path("0060_isaret.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0060_down.sql")))
    op.execute(text(sql_path("0059_up.sql")))
    op.execute(text(sql_path("0060_kolon_dus.sql")))
