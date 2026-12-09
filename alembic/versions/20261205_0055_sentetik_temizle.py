"""Sentetik satır silme bayrağı. İşaretsiz satır silinemez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0055_sentetik_temizle"
down_revision = "0054_taslak_kapi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0055_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0055_down.sql")))
