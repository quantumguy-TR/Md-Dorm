"""Sağlık penceresi, PUBLIC EXECUTE ve onay tutarlılığı."""

from alembic import op
from sqlalchemy import text

from mdorm.sqlload import migration_sql as sql_path

revision = "0039_acl_saglik"
down_revision = "0038_karar_tutar"
branch_labels = None
depends_on = None


def _govde(kaynak: str) -> None:
    bas = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_istek_ac")
    son = kaynak.index("CREATE OR REPLACE FUNCTION mdorm_istek_oturum")
    op.execute(text(kaynak[bas:son]))
    op.execute(text("DROP FUNCTION IF EXISTS mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text)"))
    bas = kaynak.index("CREATE FUNCTION mdorm_altin_onay")
    son = kaynak.index("REVOKE ALL ON FUNCTION mdorm_rol_var")
    op.execute(text(kaynak[bas:son]))
    op.execute(
        text(
            """
            REVOKE ALL ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text) FROM PUBLIC;
            GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text) TO mdorm_app;
            """
        )
    )


def upgrade() -> None:
    op.execute(text(sql_path("0039_up.sql")))


def downgrade() -> None:
    op.execute(text(sql_path("0039_down.sql")))
    _govde(sql_path("0037_up.sql"))
