"""CLM doğrulama yanıtı. Ham sicil gövdesi bu sütunda durmaz."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0023_clm_dogrulama"
down_revision = "0022_apivom"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0023_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0023_down.sql")))
