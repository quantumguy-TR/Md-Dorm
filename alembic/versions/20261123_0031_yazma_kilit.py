"""Öznitelik ad tekilliği ve yayın için dört göz tetiği."""

from alembic import op
from sqlalchemy import text

from mdorm.katalog import ad_norm
from mdorm.sqlload import migration_sql as sql_path

revision = "0031_yazma_kilit"
down_revision = "0030_oznitelik_kilit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0031_up.sql").split("CREATE UNIQUE INDEX", 1)[0]))
    bind = op.get_bind()
    rows = bind.execute(text("SELECT id, ad FROM oznitelik_tanimi")).all()
    for row in rows:
        bind.execute(
            text("UPDATE oznitelik_tanimi SET ad_norm = :norm WHERE id = :id"),
            {"id": row.id, "norm": ad_norm(row.ad)},
        )
    op.execute(text("CREATE UNIQUE INDEX" + sql_path("0031_up.sql").split("CREATE UNIQUE INDEX", 1)[1]))


def downgrade() -> None:
    op.execute(text(sql_path("0031_down.sql")))
