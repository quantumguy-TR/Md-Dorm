"""Alan kartı meta-modeli ve 41/41a katalog içe aktarımı."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0029_alan_katalog"
down_revision = "0028_kural_karar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0029_up.sql")))
    from mdorm.katalog import yukle

    yukle(op.get_bind())


def downgrade() -> None:
    op.execute(text(sql_path("0029_down.sql")))
