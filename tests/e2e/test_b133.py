"""0.1.134 kimlik takası. Kabul tutanağı değildir."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from mdorm.config import komut_gizli_kur, komut_gizli_sil
from mdorm.grants import bilet_kur_sahip, bilet_oku
from tests.e2e.kurulum import komut, kurulum_koku
from tests.env_gate import require_migrate_database

KOK = Path(__file__).resolve().parents[2]


def test_b133_1_katalog_degeri_takas_edilemez(client, tmp_path):
    """SOZLESME_TURU/SENTETIK anahtarı uygulama yazamaz; yazılsa da gerçek satır durur."""
    from mdorm.sentetik_yukle import temizle

    kok = kurulum_koku(tmp_path)
    yuk = komut(kok, "yukle")
    assert yuk.returncode == 0, yuk.stdout[-400:] + yuk.stderr[-300:]
    with client.app.state.session_factory() as session:
        session.execute(
            text(
                """
                INSERT INTO configurable_value (list_code, value_code, label)
                VALUES ('SOZLESME_TURU', 'GERCEK-TUR-X', 'Gercek Tur 133')
                """
            )
        )
        session.commit()
        dogum = session.execute(
            text(
                """
                SELECT mdorm_dogum FROM configurable_value
                 WHERE list_code = 'SOZLESME_TURU' AND value_code = 'GERCEK-TUR-X'
                """
            )
        ).scalar()
        etiket = session.execute(
            text(
                """
                SELECT label FROM configurable_value
                 WHERE list_code = 'SOZLESME_TURU' AND value_code = 'SENTETIK'
                """
            )
        ).scalar()
        reddedildi = False
        try:
            session.execute(
                text(
                    """
                    UPDATE configurable_value SET value_code = 'TASINAN-X'
                     WHERE list_code = 'SOZLESME_TURU' AND value_code = 'SENTETIK'
                    """
                )
            )
            session.execute(
                text(
                    """
                    UPDATE configurable_value
                       SET value_code = 'SENTETIK', label = :etiket
                     WHERE list_code = 'SOZLESME_TURU' AND value_code = 'GERCEK-TUR-X'
                    """
                ),
                {"etiket": etiket},
            )
            session.commit()
        except Exception as exc:
            reddedildi = True
            assert "kimlik yazilamaz" in str(getattr(exc, "orig", exc))
            session.rollback()
        assert reddedildi
    assert dogum
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE configurable_value SET value_code = 'TASINAN-X'
                 WHERE list_code = 'SOZLESME_TURU' AND value_code = 'SENTETIK'
                """
            )
        )
        conn.execute(
            text(
                """
                UPDATE configurable_value
                   SET value_code = 'SENTETIK', label = :etiket
                 WHERE list_code = 'SOZLESME_TURU' AND value_code = 'GERCEK-TUR-X'
                """
            ),
            {"etiket": etiket},
        )
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
        kalan = conn.execute(
            text("SELECT count(*) FROM configurable_value WHERE mdorm_dogum = :d"),
            {"d": dogum},
        ).scalar()
    assert kalan == 1
    sahip.dispose()


def _bom_gercek(conn, sira: str, header: str) -> str:
    conn.execute(
        text(
            """
            INSERT INTO bom_line (
              id, header_id, component_code, quantity, status, version, valid_from,
              recorded_at, requested_by, requested_by_position
            ) VALUES (
              :id, :header, :bilesen, 1, 'ONAYLI', 1, DATE '2026-01-01',
              '2001-01-01 00:00:00+00', 'u-gercek-yazar', 'POZ-GERCEK'
            )
            """
        ),
        {"id": f"bom-gercek-133-{sira}", "header": header, "bilesen": f"GERCEK-BILESEN-{sira}"},
    )
    return conn.execute(
        text("SELECT mdorm_dogum FROM bom_line WHERE id = :id"),
        {"id": f"bom-gercek-133-{sira}"},
    ).scalar()


def _bom_takas(conn, sentetik_id: str, gercek_id: str, bilesen: str) -> None:
    conn.execute(
        text("UPDATE bom_line SET id = :tmp, component_code = :tmp WHERE id = :z"),
        {"tmp": "bom-tmp-133-" + gercek_id[-1], "z": sentetik_id},
    )
    conn.execute(
        text("UPDATE bom_line SET id = :z, component_code = :bilesen WHERE id = :r"),
        {"z": sentetik_id, "bilesen": bilesen, "r": gercek_id},
    )


def test_b133_2_ebeveyn_bayrak_cocugu_silmez(client, tmp_path):
    """Bayrağı tutmayan çocuk, ebeveyn sentetik olsa da temizlikte durur."""
    from mdorm.sentetik_yukle import temizle, yukleyici_oturum

    kok = kurulum_koku(tmp_path)
    yuk = komut(kok, "yukle")
    assert yuk.returncode == 0, yuk.stdout[-400:] + yuk.stderr[-300:]
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        satirlar = conn.execute(
            text(
                """
                SELECT l.id, l.header_id, l.component_code
                  FROM bom_line l
                  JOIN sentetik_kayit k ON k.tablo = 'bom_line' AND k.kimlik = l.id
                 WHERE EXISTS (
                   SELECT 1 FROM sentetik_kayit h
                    WHERE h.tablo = 'bom_header' AND h.kimlik = l.header_id
                 )
                 ORDER BY l.id
                 LIMIT 2
                """
            )
        ).all()
        assert len(satirlar) == 2
        with client.app.state.session_factory() as session:
            reddedildi = False
            try:
                session.execute(
                    text("UPDATE bom_line SET id = 'bom-app-133' WHERE id = :z"),
                    {"z": satirlar[0].id},
                )
                session.commit()
            except Exception as exc:
                reddedildi = True
                assert "kimlik yazilamaz" in str(getattr(exc, "orig", exc))
                session.rollback()
            assert reddedildi
        dogum_sahip = _bom_gercek(conn, "o", satirlar[0].header_id)
        dogum_yukleyici = _bom_gercek(conn, "y", satirlar[1].header_id)
        _bom_takas(conn, satirlar[0].id, "bom-gercek-133-o", satirlar[0].component_code)
    yukleyici = yukleyici_oturum()
    try:
        yukleyici.execute(text("SET ROLE mdorm_loader"))
        _bom_takas(yukleyici, satirlar[1].id, "bom-gercek-133-y", satirlar[1].component_code)
        yukleyici.commit()
    finally:
        yukleyici.close()
    with sahip.begin() as conn:
        temizle(conn, onayla=True)
        kalan = conn.execute(
            text(
                """
                SELECT count(*) FROM bom_line
                 WHERE mdorm_dogum IN (:a, :b)
                   AND requested_by = 'u-gercek-yazar'
                   AND recorded_at = '2001-01-01 00:00:00+00'
                """
            ),
            {"a": dogum_sahip, "b": dogum_yukleyici},
        ).scalar()
    assert kalan == 2
    sahip.dispose()


def _sema(url: str) -> str:
    parca = urlsplit(url.replace("postgresql+psycopg", "postgresql", 1))
    ortam = os.environ.copy()
    ortam["PGPASSWORD"] = unquote(parca.password or "")
    proc = subprocess.run(
        [
            "pg_dump",
            "-h",
            parca.hostname or "127.0.0.1",
            "-p",
            str(parca.port or 5432),
            "-U",
            parca.username or "",
            "-d",
            parca.path.lstrip("/"),
            "--schema-only",
            "--no-comments",
        ],
        env=ortam,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr[-500:]
    satirlar = [
        satir
        for satir in proc.stdout.splitlines()
        if not satir.startswith("\\restrict") and not satir.startswith("\\unrestrict") and not satir.startswith("--")
    ]
    return "\n".join(satirlar).strip() + "\n"


def _yetki(url: str) -> None:
    grant = (KOK / "deploy" / "sql" / "02_grant_app.sql").read_text(encoding="utf-8")
    begin = grant.index("-- MDORM_GRANT_BODY_BEGIN")
    end = grant.index("-- MDORM_GRANT_BODY_END")
    body = grant[begin:end].split("\n", 1)[1]
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DO $mdorm_inis_yetki$\nDECLARE\n  rel regclass;\nBEGIN\n" + body + "\nEND\n$mdorm_inis_yetki$;"))
    engine.dispose()


def test_b133_3_inis_0059_sema_ve_temizlik(client):
    """0061 inişi 0059 şemasıyla aynıdır ve o revizyonda yükleme çalışır."""
    from mdorm.config import get_settings
    from mdorm.sentetik_yukle import temizle, yukle, yukleyici_oturum

    migrate = require_migrate_database()
    onceki = os.environ.get("MDORM_DATABASE_URL_OWNER")
    os.environ["MDORM_DATABASE_URL_OWNER"] = migrate
    os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
    get_settings.cache_clear()
    cfg = Config(str(KOK / "alembic.ini"))
    try:
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "0059_sentetik_yukleyici")
        temiz = _sema(migrate)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "0059_sentetik_yukleyici")
        inen = _sema(migrate)
        assert temiz == inen
        _yetki(migrate)
        bilet = bilet_oku(os.environ["MDORM_KARAR_BILET_DOSYA"])
        komut_gizli_kur(bilet=bilet)
        bilet_kur_sahip(migrate, bilet)
        oturum = yukleyici_oturum()
        try:
            yukle(oturum)
            oturum.commit()
            sonuc = temizle(oturum, onayla=True)
            oturum.commit()
        finally:
            oturum.close()
        assert sonuc["atlanan"] == []
        engine = create_engine(migrate)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT public.mdorm_sentetik_bayrak_tutar('party', 'yok')")).scalar() is False
        engine.dispose()
    finally:
        command.upgrade(cfg, "head")
        komut_gizli_sil()
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
        if onceki:
            os.environ["MDORM_DATABASE_URL_OWNER"] = onceki
        get_settings.cache_clear()
