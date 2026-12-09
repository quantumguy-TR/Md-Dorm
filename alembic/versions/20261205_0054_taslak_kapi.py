"""Taslak kart kapı ve aktivasyon taşıyamaz. ACL kopyasının sahibi mdorm_owner olur."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0054_taslak_kapi"
down_revision = "0053_kart_yazi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0054_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0054_down.sql")))
