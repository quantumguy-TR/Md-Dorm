"""Karar kümesi, rol ayırıcısı ve oturum numarası."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0037_karar_kume"
down_revision = "0036_bilet_dosya"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0037_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0037_down.sql")))
    kaynak = sql_path("0036_up.sql")
    bas = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_istek_ac")
    son = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_rol_var")
    op.execute(text(kaynak[bas:son]))
    op.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION mdorm_rol_var(p_roller text, p_rol text) RETURNS boolean
            LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, public, pg_temp
            AS $$ SELECT EXISTS (
              SELECT 1 FROM unnest(string_to_array(coalesce(p_roller, ''), ',')) AS r WHERE r = p_rol
            ) $$;
            GRANT EXECUTE ON FUNCTION mdorm_istek_ac(text, text) TO mdorm_app;
            """
        )
    )
    govde = sql_path("0035_up.sql")
    bas = govde.index("CREATE OR REPLACE FUNCTION mdorm_altin_oneri")
    son = govde.index("REVOKE ALL ON FUNCTION mdorm_bilet_kur")
    parca = govde[bas:son]
    for ad in ("VERI_SORUMLUSU", "KVKK_SORUMLUSU", "ANA_VERI_BIRIMI"):
        parca = parca.replace(
            f"position('{ad}' in v_roller) = 0",
            f"NOT mdorm_rol_var(v_roller, '{ad}')",
        )
    op.execute(text(parca))
    op.execute(
        text(
            "GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text) TO mdorm_app;"
        )
    )
