"""Mükerrer eşik ölçümü: yalnız okur, sayı döner."""
from datetime import datetime, timezone

from sqlalchemy import text

from mdorm import esleme_olcum
from mdorm.validators import sentetik_vkn
from tests.test_sicil import KOMUT, ONAYCI

NOW = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)


def test_tablo_onerisi():
    t = esleme_olcum.tablo([0.9, 0.8, 0.95, 0.7], [0.2, 0.3, 0.4, 0.85])
    assert t["dogru_es"] == 4 and len(t["satirlar"]) == 14
    assert t["oneri"]["otomatik_oneri_esigi"] == 0.9
    assert t["oneri"]["inceleme_esigi"] == 0.7


def test_olc_gercek_akis(client, tmp_path):
    from mdorm import aktarim

    v1, v2, v3 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
        sek = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
        y = tmp_path / "o.csv"
        y.write_text(
            "kart_kodu;firma_no;sektor;unvan;vergi_no\n"
            f"K1;{firma};{sek};ÖRNEK NAKLİYE A.Ş.;{v1}\n"
            f"K2;{firma};{sek};ÖRNEK NAKLİYE ANONİM ŞİRKETİ;{v1}\n"
            f"K3;{firma};{sek};ÖRNEK NAKLİYAT A.Ş.;{v2}\n"
            f"K4;{firma};{sek};ÖRNEK NAKLİYECİLİK A.Ş.;{v3}\n",
            encoding="utf-8",
        )
        parti = aktarim.yukle(session, KOMUT, y, "logo", NOW)["parti"]
        session.commit()
        aktarim.terfi(session, ONAYCI, parti, NOW)
        session.commit()
        audit = session.execute(text("SELECT count(*) FROM audit_log")).scalar()
        sonuc = esleme_olcum.olc(session)
        assert sonuc["TUZEL"]["dogru_es"] == 1 and sonuc["TUZEL"]["zor_yanlis_es"] >= 1
        assert "ÖRNEK" not in str(sonuc)
        assert session.execute(text("SELECT count(*) FROM audit_log")).scalar() == audit
