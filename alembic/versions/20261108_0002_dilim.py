"""Sentetik DEV dikey dilimi: altın kayıt, onay, kural, referans.

MDM-F-001 MDM-F-017 MDM-F-020 MDM-F-021 MDM-F-031 MDM-F-035
Madde metinlerinin tamamı 40a olmadan kabul edilmiş sayılmaz.
"""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0002_dilim"
down_revision = "0001_wp00"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0002_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0002_down.sql")))
