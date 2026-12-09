"""Yerel kullanıcı, oturum ve giriş denetimi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0018_hesap"
down_revision = "0017_urun"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0018_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0018_down.sql")))
