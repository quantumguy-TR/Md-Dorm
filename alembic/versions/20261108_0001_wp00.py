"""WP-00 çekirdek tabloları.

MDM-N-006: denetim ve karar izi hash zinciri.
Gereksinim metni 40a ekte yoktur; bu göç tasarım paketindeki WP-00 tablolarını kurar.
"""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0001_wp00"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0001_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0001_down.sql")))
