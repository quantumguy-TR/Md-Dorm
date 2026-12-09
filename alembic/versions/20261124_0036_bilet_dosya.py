"""Bilet kurulumu ve imza. Talep eden değişmez."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0036_bilet_dosya"
down_revision = "0035_karar_oturum"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0036_up.sql")))
    kaynak = sql_path("0035_up.sql")
    bas = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_altin_oneri")
    son = kaynak.index("REVOKE ALL ON FUNCTION mdorm_bilet_kur")
    govde = kaynak[bas:son]
    for ad in ("VERI_SORUMLUSU", "KVKK_SORUMLUSU", "ANA_VERI_BIRIMI"):
        govde = govde.replace(
            f"position('{ad}' in v_roller) = 0",
            f"NOT mdorm_rol_var(v_roller, '{ad}')",
        )
    op.execute(text(govde))


def downgrade() -> None:
    op.execute(text(sql_path("0036_down.sql")))
    kaynak = sql_path("0035_up.sql")
    bas = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_istek_ac")
    son = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_actor")
    op.execute(text(kaynak[bas:son]))
    op.execute(
        text(
            "GRANT EXECUTE ON FUNCTION mdorm_istek_ac(text, text, text, text) TO mdorm_app;"
        )
    )
