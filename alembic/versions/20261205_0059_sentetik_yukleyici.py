"""Sentetik işaret yalnız yükleyici rolünde. Çocuk satır kendi damgasını taşır."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0059_sentetik_yukleyici"
down_revision = "0058_sentetik_dogum"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0059_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0059_down.sql")))
    op.execute(text(sql_path("0058_up.sql")))
    op.execute(text("DROP FUNCTION IF EXISTS mdorm_sentetik_kimlik(text, jsonb)"))
