"""Doğum izi tetikleyicisinde tablo taraması kaldırıldı (toplu terfi hızı)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0072_dogum_hizi"
down_revision = "0071_aktarim_kod"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0072_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0072_down.sql")))
