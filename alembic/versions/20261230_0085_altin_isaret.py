"""Altın kayıt (veri) işareti: doğrulanmış ve eksiksiz kart önerisi + Ana Veri Birimi onayı (30 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0085_altin_isaret"
down_revision = "0084_kyb_sicil"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0085_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0085_down.sql")))
