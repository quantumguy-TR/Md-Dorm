"""aktarim_satir (party_id, durum) indeksi: altın kayıt kuralı hızı (30 Aralık 2026)."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0086_aktarim_party_idx"
down_revision = "0085_altin_isaret"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0086_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0086_down.sql")))
