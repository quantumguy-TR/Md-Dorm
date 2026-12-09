"""Karar kimliği oturumdadır. Öneri sonucu ve eksik kimlik fonksiyonun içindedir."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0035_karar_oturum"
down_revision = "0034_karar_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0035_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0035_down.sql")))
    kaynak = sql_path("0034_up.sql")
    bas = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_altin_oneri(")
    op.execute(text(kaynak[bas:]))
