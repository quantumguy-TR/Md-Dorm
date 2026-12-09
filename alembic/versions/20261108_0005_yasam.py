"""Yaşam döngüsü, KVKK ve yapılandırılan onay zinciri. Süre ve eşik eklenmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0005_yasam"
down_revision = "0004_alanlar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0005_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0005_down.sql")))
