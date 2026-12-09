"""ONAY ile RED tutarlılığı ve kullanılmış numara temizliği."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0038_karar_tutar"
down_revision = "0037_karar_kume"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(text(sql_path("0038_up.sql")))
    kaynak = sql_path("0037_up.sql")
    bas = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_istek_ac")
    son = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_istek_oturum")
    op.execute(text(kaynak[bas:son]))
    op.execute(
        text("DROP FUNCTION IF EXISTS mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text)")
    )
    bas = kaynak.index("CREATE FUNCTION mdorm_altin_onay")
    son = kaynak.index("REVOKE ALL ON FUNCTION mdorm_rol_var")
    op.execute(text(kaynak[bas:son]))
    op.execute(
        text(
            "GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text) TO mdorm_app;"
        )
    )


def downgrade() -> None:
    op.execute(text(sql_path("0038_down.sql")))
