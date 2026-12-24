"""Fark kipi (0.1.173): yeni dökümde yalnız yeni ve değişen satırlar yazılır, yapılmış temizlik korunur."""
from datetime import datetime, timezone

from sqlalchemy import text

from mdorm.security import Principal
from mdorm.validators import sentetik_vkn

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
YUKLEYEN = Principal("yukleyen", "POZ-ANAVERI-01", "yukleyen", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
ONAYCI = Principal("onayci", "POZ-ANAVERI-02", "onayci", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))


def _dosya(tmp_path, ad, satirlar):
    yol = tmp_path / ad
    yol.write_text("kart_kodu;firma_no;sektor;unvan;vergi_no\n" + "\n".join(";".join(s) for s in satirlar) + "\n", encoding="utf-8")
    return yol


def test_is_ortagi_fark(client, tmp_path):
    from mdorm import aktarim

    v = [sentetik_vkn() for _ in range(6)]
    with client.app.state.session_factory() as session:
        firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
        sektor = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
        ilk = aktarim.yukle(session, YUKLEYEN, _dosya(tmp_path, "a.csv", [
            ["C1", firma, sektor, "ALFA A.Ş.", v[0]],      # terfi edecek, sonra kaynakta değişecek
            ["C2", firma, sektor, "BETA A.Ş.", v[1]],      # değişmeyecek
            ["C3", firma, sektor, "", v[2]],               # sorunlu, kimse dokunmadan kaynakta düzelecek
            ["C4", firma, sektor, "", v[3]],               # sorunlu, elle düzeltilecek, kaynakta da değişecek
            ["C5", firma, sektor, "ESKİ A.Ş.", v[4]],      # yeni dökümde olmayacak
        ]), "logo", NOW)
        session.commit()
        parti = ilk["parti"]
        satir = dict(session.execute(text("SELECT kaynak_anahtar, id FROM aktarim_satir WHERE parti_id = :p"), {"p": parti}).all())
        aktarim.duzelt(session, ONAYCI, satir["C4"], {"unvan": "DÖRT A.Ş."}, NOW)
        aktarim.terfi(session, ONAYCI, parti, NOW)
        session.commit()
        durum = dict(session.execute(text("SELECT kaynak_anahtar, durum FROM aktarim_satir WHERE parti_id = :p"), {"p": parti}).all())
        assert durum["C1"] == "TERFI" and durum["C3"] == "SORUNLU"

        ikinci = aktarim.yukle(session, YUKLEYEN, _dosya(tmp_path, "b.csv", [
            ["C1", firma, sektor, "ALFA TİCARET A.Ş.", v[0]],
            ["C2", firma, sektor, "BETA A.Ş.", v[1]],
            ["C3", firma, sektor, "ÜÇ A.Ş.", v[2]],
            ["C4", firma, sektor, "DÖRT LTD", v[3]],
            ["C6", firma, sektor, "YENİ A.Ş.", v[5]],
        ]), "logo", NOW, fark=True)
        session.commit()
        assert ikinci["fark"] == {"ayni": 1, "hareket": 0, "degisen": 3, "yeni": 1, "eskiyen": 1, "kaynakta_yok": 1}
        yeni = dict(session.execute(text("SELECT kaynak_anahtar, sorunlar FROM aktarim_satir WHERE parti_id = :p"), {"p": ikinci["parti"]}).all())
        assert set(yeni) == {"C1", "C3", "C4", "C6"}
        assert "KAYNAKTA_DEGISTI" in yeni["C1"] and "KAYNAKTA_DEGISTI" in yeni["C4"]
        assert "KAYNAKTA_DEGISTI" not in yeni["C3"] and "KAYNAKTA_DEGISTI" not in yeni["C6"]
        eski = dict(session.execute(text("SELECT kaynak_anahtar, durum FROM aktarim_satir WHERE parti_id = :p"), {"p": parti}).all())
        assert eski["C1"] == "TERFI" and eski["C3"] == "ATLANDI" and eski["C5"] == durum["C5"]
        assert eski["C4"] == durum["C4"]

        # aynı döküm fark kipinde yeniden: hiçbir satır yazılmaz (dosya özeti farklı olsun diye satır sırası değişik)
        ucuncu = aktarim.yukle(session, YUKLEYEN, _dosya(tmp_path, "c.csv", [
            ["C6", firma, sektor, "YENİ A.Ş.", v[5]],
            ["C2", firma, sektor, "BETA A.Ş.", v[1]],
        ]), "logo", NOW, fark=True)
        session.commit()
        assert ucuncu["fark"]["ayni"] == 2 and ucuncu["fark"]["yeni"] == 0
        assert session.execute(text("SELECT count(*) FROM aktarim_satir WHERE parti_id = :p"), {"p": ucuncu["parti"]}).scalar() == 0


def test_kod_fark(client, tmp_path):
    from mdorm import aktarim

    with client.app.state.session_factory() as session:
        firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
        bas = "code;definition_;firma_no\n"
        a = tmp_path / "mm1.csv"
        a.write_text(bas + f"M1;Merkez;{firma}\nM2;Satış;{firma}\n", encoding="utf-8")
        aktarim.yukle_kod(session, YUKLEYEN, a, "masraf_merkezi", "logo", NOW)
        session.commit()
        b = tmp_path / "mm2.csv"
        b.write_text(bas + f"M1;Merkez;{firma}\nM2;Satış ve Pazarlama;{firma}\nM3;Üretim;{firma}\n", encoding="utf-8")
        sonuc = aktarim.yukle_kod(session, YUKLEYEN, b, "masraf_merkezi", "logo", NOW, fark=True)
        session.commit()
        assert sonuc["fark"] == {"ayni": 1, "hareket": 0, "degisen": 1, "yeni": 1, "eskiyen": 1, "kaynakta_yok": 0}
        assert session.execute(text("SELECT count(*) FROM aktarim_kod WHERE parti_id = :p"), {"p": sonuc["parti"]}).scalar() == 2


def test_hareket_tarihi_yalniz_tazelenir(client, tmp_path):
    from mdorm import aktarim, aktarim_uretim

    with client.app.state.session_factory() as session:
        firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 1")).scalar()
        bas = "kart_kodu;ad;firma_no;son_hareket_tarihi\n"
        a = tmp_path / "m1.csv"
        a.write_text(bas + f"K1;Tuz;{firma};2026-12-01\nK2;Kostik;{firma};2026-11-01\n", encoding="utf-8")
        ilk = aktarim_uretim.yukle(session, YUKLEYEN, a, "malzeme", "logo", NOW)
        session.commit()
        b = tmp_path / "m2.csv"
        b.write_text(bas + f"K1;Tuz;{firma};2026-12-20\nK2;Kostik Soda;{firma};2026-12-20\n", encoding="utf-8")
        sonuc = aktarim_uretim.yukle(session, YUKLEYEN, b, "malzeme", "logo", NOW, fark=True)
        session.commit()
        assert sonuc["fark"]["hareket"] == 1 and sonuc["fark"]["degisen"] == 1
        k1 = session.execute(text("SELECT ham->>'son_hareket_tarihi', durum FROM aktarim_kod WHERE parti_id = :p AND kod = 'K1'"),
                             {"p": ilk["parti"]}).one()
        assert k1[0] == "2026-12-20" and k1[1] == "TEMIZ"
        assert session.execute(text("SELECT count(*) FROM aktarim_kod WHERE parti_id = :p"), {"p": sonuc["parti"]}).scalar() == 1
