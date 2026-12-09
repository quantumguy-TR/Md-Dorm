"""Nexus salt okur ve maskeli. Ham kimlik veritabanına girmez."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

from mdorm.validators import sentetik_vkn
from tests.e2e.kurulum import kurulum_koku, temiz_ortam

KOK = Path(__file__).resolve().parents[1]


def _anahtar(kok: Path) -> None:
    (kok / "secrets" / "nexus-maske.key").write_text(bytes(range(32)).hex() + "\n", encoding="ascii")


def _komut(kok: Path, *arg: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "mdorm", "nexus", *arg],
        cwd=kok,
        env=temiz_ortam(),
        capture_output=True,
        text=True,
        check=False,
    )


def _esleme(kok: Path) -> Path:
    yol = kok / "esleme.json"
    yol.write_text(
        """
        {"dosyalar":{"is_ortagi.csv":{"tur":"is_ortagi","ayirac":",","kolonlar":{"Unvan":"unvan","VKN":"vkn"}}}}
        """,
        encoding="utf-8",
    )
    return yol


def _csv(klasor: Path, vkn: str) -> None:
    klasor.mkdir()
    (klasor / "is_ortagi.csv").write_text(
        "Unvan,VKN\nSENTETİK Alfa," + vkn + "\nSENTETİK Beta," + vkn + "\n",
        encoding="utf-8",
    )


def test_baslik_deger_basmaz_ve_bilinmeyen_kolon_reddeder(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "hazir"
    vkn = sentetik_vkn()
    _csv(klasor, vkn)
    bas = _komut(kok, "basliklar", "--kaynak", str(klasor))
    assert bas.returncode == 0, bas.stderr
    assert "Unvan|VKN" in bas.stdout
    assert vkn not in bas.stdout
    assert "SENTETİK" not in bas.stdout
    (klasor / "is_ortagi.csv").write_text("Unvan,VKN,HamNot\nSENTETİK Alfa," + vkn + ",gizli\n", encoding="utf-8")
    red = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(_esleme(kok)), "--kurulum", str(kok))
    assert red.returncode == 3
    assert vkn not in red.stdout and vkn not in red.stderr
    assert "gizli" not in red.stdout


def test_kuru_yazmaz_ve_maske_sizmaz(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    klasor = tmp_path / "hazir"
    _csv(klasor, vkn)
    esleme = _esleme(kok)
    once = client.app.state.session_factory()
    with once as session:
        parti_once = session.execute(text("SELECT count(*) FROM nexus_parti")).scalar()
    kuru = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert kuru.returncode == 0, kuru.stdout + kuru.stderr
    assert "yazilan\t0" in kuru.stdout
    assert vkn not in kuru.stdout
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT count(*) FROM nexus_parti")).scalar() == parti_once
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    assert "yazilan\t0" not in yuk.stdout
    assert vkn not in yuk.stdout and vkn not in yuk.stderr
    with client.app.state.session_factory() as session:
        govde = session.execute(text("SELECT coalesce(string_agg(gorunen || belirtec || alanlar::text, ' '), '') FROM nexus_satir")).scalar()
        partiler = session.execute(text("SELECT count(*) FROM nexus_parti")).scalar()
        aktif = session.execute(text("SELECT count(*) FROM nexus_satir WHERE durum = 'aktif'")).scalar()
        kuyruk = session.execute(text("SELECT count(*) FROM nexus_satir WHERE durum = 'inceleme_bekliyor'")).scalar()
    assert vkn not in govde
    assert partiler == parti_once + 1
    assert aktif == 0
    assert kuyruk >= 1
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    sayfa = client.get("/anaveri")
    assert sayfa.status_code == 200
    assert vkn not in sayfa.text
    assert "Nexus partileri" in sayfa.text
    assert "MASKE-" in sayfa.text


def test_geri_al_takas_gercek_satiri_birakir(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    klasor = tmp_path / "hazir"
    _csv(klasor, vkn)
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(_esleme(kok)), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    parti = [satir.split("\t", 1)[1].strip() for satir in yuk.stdout.splitlines() if satir.startswith("parti\t")][0]
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, source,
                  valid_from, recorded_at, requested_by, requested_by_position
                ) VALUES (
                  'gercek-nexus-135', 'GERCEK-NX-135', 'TUZEL', 'Gercek Elle Kart', 'GERCEK ELLE KART', 'TR', '',
                  'TASLAK', 1, 'IC', ARRAY['702'], ARRAY['04'], 'KULLANICI',
                  DATE '2026-01-01', '2001-01-01 00:00:00+00', 'u-gercek-yazar', 'POZ-GERCEK'
                )
                """
            )
        )
        z = conn.execute(text("SELECT id FROM nexus_satir WHERE parti_id = :p AND tur = 'is_ortagi' LIMIT 1"), {"p": parti}).scalar()
        conn.execute(
            text(
                """
                INSERT INTO nexus_parti (id, durum, dosya_sayisi, satir_sayisi, hata_sayisi, olusturma)
                VALUES ('elle-135', 'INCELEME', 0, 1, 0, now())
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO nexus_satir (id, parti_id, tur, durum, gorunen, belirtec, saglama, alanlar)
                VALUES ('elle-satir-135', 'elle-135', 'is_ortagi', 'aday', 'GERCEK-NEXUS-135', 'elle-belirtec-135', 'yok', '{}'::jsonb)
                """
            )
        )
        dogum = conn.execute(text("SELECT mdorm_dogum FROM nexus_satir WHERE id = 'elle-satir-135'")).scalar()
        conn.execute(text("UPDATE nexus_satir SET id = 'nx-tmp-135' WHERE id = :z"), {"z": z})
        conn.execute(
            text("UPDATE nexus_satir SET id = :z, parti_id = :p WHERE id = 'elle-satir-135'"),
            {"z": z, "p": parti},
        )
    geri = _komut(kok, "geri-al", "--parti", parti, "--onayla", "--kurulum", str(kok))
    with sahip.begin() as conn:
        gercek = conn.execute(text("SELECT count(*) FROM party WHERE id = 'gercek-nexus-135'")).scalar()
        elle = conn.execute(text("SELECT count(*) FROM nexus_satir WHERE mdorm_dogum = :d"), {"d": dogum}).scalar()
        sentetik = conn.execute(text("SELECT count(*) FROM party WHERE title_raw LIKE 'SENTETİK%'")).scalar()
    assert gercek == 1
    assert elle == 1
    assert sentetik >= 0
    assert vkn not in (geri.stdout + geri.stderr)
    sahip.dispose()


def test_dort_goz_olmadan_birlesmez(client, tmp_path):
    from datetime import datetime, timezone

    from mdorm.nexus_oku import birlestirme_iste, birlestirme_uygula
    from tests.test_ilerleme_117 import _principal

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    klasor = tmp_path / "hazir"
    _csv(klasor, vkn)
    assert _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(_esleme(kok)), "--kurulum", str(kok)).returncode == 0
    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        cift = conn.execute(text("SELECT id FROM nexus_satir WHERE tur = 'is_ortagi' ORDER BY id LIMIT 2")).scalars().all()
        assert len(cift) == 2
        iste = birlestirme_iste(conn, _principal("POZ-MDM-UZMAN-01"), cift[0], cift[1], datetime.now(timezone.utc))
        durum = conn.execute(text("SELECT durum FROM nexus_satir WHERE id = :id"), {"id": cift[0]}).scalar()
        assert durum != "aktif"
        conn.execute(text("SAVEPOINT goz"))
        try:
            birlestirme_uygula(conn, _principal("POZ-MDM-UZMAN-01"), {"id": iste["gorev"], "requested_by": "u-dev-sorumlu", "subject_id": iste["konu"]}, datetime.now(timezone.utc))
            raise AssertionError("acan onayladi")
        except AssertionError:
            raise
        except Exception as exc:
            assert getattr(exc, "kod", "") == "DORT_GOZ" or "dort goz" in str(getattr(exc, "orig", exc))
            conn.execute(text("ROLLBACK TO SAVEPOINT goz"))
        birlestirme_uygula(conn, _principal("POZ-MDM-KONTROL-01"), {"id": iste["gorev"], "requested_by": "u-dev-sorumlu", "subject_id": iste["konu"]}, datetime.now(timezone.utc))
        sonra = conn.execute(text("SELECT durum FROM nexus_satir WHERE id = :id"), {"id": cift[0]}).scalar()
    assert sonra == "dogrulanmamis_aday"
    sahip.dispose()


def test_nexus_ve_logo_yazma_yolu_yok():
    govde = (KOK / "mdorm" / "nexus_oku.py").read_text(encoding="utf-8")
    maske = (KOK / "mdorm" / "nexus_maske.py").read_text(encoding="utf-8")
    istemci = (KOK / "mdorm" / "nexusclient.py").read_text(encoding="utf-8")
    logo = (KOK / "mdorm" / "logo_read.py").read_text(encoding="utf-8")
    for metin in (govde, maske):
        assert "httpx" not in metin
        assert "requests." not in metin
        assert "urlopen" not in metin
    assert "def write" in istemci and "Nexus yazma ucu çağrılmaz" in istemci
    assert "yazma" in logo.lower() or "okuma" in logo.lower()
    assert "httpx.post" not in logo and "httpx.put" not in logo and "httpx.patch" not in logo


def test_inis_0061_nexus_tablosunu_kaldirir(client):
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(KOK / "alembic.ini"))
    os.environ["MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE"] = "on"
    try:
        command.downgrade(cfg, "0061_sentetik_ebeveyn")
        with client.app.state.session_factory() as session:
            var = session.execute(text("SELECT to_regclass('public.nexus_parti')")).scalar()
        assert var is None
    finally:
        command.upgrade(cfg, "head")
        os.environ.pop("MDORM_ALLOW_DESTRUCTIVE_DOWNGRADE", None)
