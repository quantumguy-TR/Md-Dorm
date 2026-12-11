"""Örnek parametre onayı için sütun yetkisi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0067_ornek_parametre_onay"
down_revision = "0066_unvan_gist"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0067_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0067_down.sql")))
