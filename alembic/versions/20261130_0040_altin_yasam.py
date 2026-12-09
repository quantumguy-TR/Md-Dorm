"""İlerleyen altın kayıt yaşam durumu."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0040_altin_yasam"
down_revision = "0039_acl_saglik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0040_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0040_down.sql")))
