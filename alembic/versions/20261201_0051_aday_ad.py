"""YENI adayı kartta adlandırılır. Grup içi liste VKN özetindedir."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0051_aday_ad"
down_revision = "0050_kart_ad"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0051_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0051_down.sql")))
