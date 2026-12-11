"""Hesap açma denetim izi."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0068_hesap_denetim"
down_revision = "0067_ornek_parametre_onay"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0068_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0068_down.sql")))
