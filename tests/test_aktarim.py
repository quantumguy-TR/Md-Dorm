"""Toplu aktarım: yükle, sorunları işaretle, düzelt, terfi ettir (11 Aralık 2026 kararı)."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.validators import sentetik_tckn, sentetik_vkn

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
YUKLEYEN = Principal("yukleyen", "POZ-ANAVERI-01", "yukleyen", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
ONAYCI = Principal("onayci", "POZ-ANAVERI-02", "onayci", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
DAR = Principal("dar", "POZ-ANAVERI-03", "dar", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("04", "702"),))
OKUR = Principal("okur", "POZ-IC-DENETIM-01", "okur", ("IC_DENETIM",), (), ())


def _dosya(tmp_path, satirlar, ad="ortak.csv"):
    yol = tmp_path / ad
    yol.write_text("kart_kodu;firma_no;sektor;unvan;vergi_no\n" + "\n".join(";".join(s) for s in satirlar) + "\n", encoding="utf-8")
    return yol


def _kapsam(session):
    firma = session.execute(text("SELECT firma_no FROM ref_logo_firm ORDER BY 1 LIMIT 2")).scalars().all()
    sektor = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 1")).scalar()
    return firma, sektor


def test_yukle_isaretle_duzelt_terfi(client, tmp_path):
    from mdorm import aktarim

    v1, v2, v3, v4 = sentetik_vkn(), sentetik_vkn(), sentetik_vkn(), sentetik_vkn()
    bozuk = v4[:-1] + str((int(v4[-1]) + 1) % 10)
    kisi = sentetik_tckn()
    with client.app.state.session_factory() as session:
        firma, sektor = _kapsam(session)
        yol = _dosya(tmp_path, [
            ["C1", firma[0], sektor, "ALFA TİCARET A.Ş.", v1],
            ["C1", firma[1], sektor, "ALFA TİCARET A.Ş.", v1],          # aynı ortak, ikinci firma: sorun değil
            ["C2", firma[0], sektor, "BETA LTD", v2],
            ["C3", firma[0], sektor, "BETA LİMİTED ŞİRKETİ FARKLI", v2],  # aynı numara, farklı unvan
            ["C4", firma[0], sektor, "GAMA A.Ş.", bozuk],        # geçersiz numara
            ["C5", firma[0], sektor, "", v3],                           # unvan boş
            ["C6", firma[0], sektor, "AYŞE ÖRNEK", kisi],               # gerçek kişi, 11 hane
            ["C7", firma[0], "", "DELTA A.Ş.", ""],                     # numara ve sektör yok
            ["C8", firma[0], sektor, "AYŞE ÖRNEK", sentetik_tckn()],    # adaş: aynı ad, başka kişi; sorun değil
        ])
        ozet = aktarim.yukle(session, YUKLEYEN, yol, "logo", NOW)
        session.commit()
        parti = ozet["parti"]
        assert ozet["durum"] == {"TEMIZ": 4, "SORUNLU": 5}
        assert ozet["sorun"]["KIMLIK_COK_UNVAN"] == 2
        assert ozet["sorun"]["VKN_GECERSIZ"] == 1 and ozet["sorun"]["UNVAN_BOS"] == 1
        assert ozet["temiz_tekil_ortak"] == 3
        with pytest.raises(MdormError) as tekrar:
            aktarim.yukle(session, YUKLEYEN, yol, "logo", NOW)
        assert tekrar.value.kod == "TEKRAR"
        session.rollback()
        with pytest.raises(MdormError) as okur:
            aktarim.yukle(session, OKUR, _dosya(tmp_path, [["X", firma[0], sektor, "X A.Ş.", v3]], "b.csv"), "logo", NOW)
        assert okur.value.status == 403
        with pytest.raises(MdormError) as dar:
            aktarim.terfi(session, DAR, parti, NOW)
        assert dar.value.status == 403
        # temizlik: farklı unvanlı satırı düzelt, unvanı boş olanı doldur, numarasızı atla
        c3 = session.execute(text("SELECT id FROM aktarim_satir WHERE parti_id = :p AND kaynak_anahtar = 'C3'"), {"p": parti}).scalar()
        c5 = session.execute(text("SELECT id FROM aktarim_satir WHERE parti_id = :p AND kaynak_anahtar = 'C5'"), {"p": parti}).scalar()
        c7 = session.execute(text("SELECT id FROM aktarim_satir WHERE parti_id = :p AND kaynak_anahtar = 'C7'"), {"p": parti}).scalar()
        assert aktarim.duzelt(session, ONAYCI, c3, {"unvan": "BETA LTD"}, NOW)["durum"] == "TEMIZ"
        assert aktarim.duzelt(session, ONAYCI, c5, {"unvan": "EPSİLON A.Ş."}, NOW)["durum"] == "TEMIZ"
        assert aktarim.duzelt(session, ONAYCI, c7, {"atla": True}, NOW)["durum"] == "ATLANDI"
        session.commit()
        assert aktarim.ozet_getir(session, parti)["durum"] == {"TEMIZ": 7, "SORUNLU": 1, "ATLANDI": 1}
        with pytest.raises(MdormError) as dort:
            aktarim.terfi(session, YUKLEYEN, parti, NOW)
        assert dort.value.kod == "DORT_GOZ"
        session.rollback()
        sonuc = aktarim.terfi(session, ONAYCI, parti, NOW)
        session.commit()
        assert sonuc["acilan"] == 5 and sonuc["baglanan"] == 0 and sonuc["kalan_ortak"] == 0
        kodlar = session.execute(text("SELECT code FROM party WHERE scope_note LIKE 'Toplu aktarım%' ORDER BY code")).scalars().all()
        assert len(set(kodlar)) == 5
        assert sonuc["durum"] == {"TERFI": 7, "SORUNLU": 1, "ATLANDI": 1}
        alfa = session.execute(text("SELECT party_id FROM party_identifier WHERE id_type = 'VKN' AND id_value = :v"), {"v": v1}).scalar()
        assert session.execute(text("SELECT count(*) FROM party_company_link WHERE party_id = :p"), {"p": alfa}).scalar() == 2
        kisi_parti = session.execute(text("SELECT party_id FROM party_identifier WHERE id_type = 'TCKN' AND id_value = :v"), {"v": kisi}).scalar()
        assert session.execute(text("SELECT party_type, data_class FROM party WHERE id = :p"), {"p": kisi_parti}).one() == ("GERCEK", "KISISEL")
        iz = session.execute(text("SELECT detail::text FROM audit_log WHERE action LIKE 'AKTARIM_%'")).scalars().all()
        assert len(iz) >= 5 and not any(v in satir for satir in iz for v in (v1, v2, v3, kisi))
        # ikinci dosya: var olan ortak yeni kayıt açmaz, bağlanır
        yol2 = _dosya(tmp_path, [["C9", firma[1], sektor, "BETA LTD", v2]], "ikinci.csv")
        p2 = aktarim.yukle(session, YUKLEYEN, yol2, "logo", NOW)["parti"]
        session.commit()
        s2 = aktarim.terfi(session, ONAYCI, p2, NOW)
        session.commit()
        assert s2["acilan"] == 0 and s2["baglanan"] == 1


def test_ekran_ve_komut(client, tmp_path, monkeypatch):
    from mdorm import aktarim
    from tests.test_guvenlik_053 import _login, _user

    v1 = sentetik_vkn()
    with client.app.state.session_factory() as session:
        firma, sektor = _kapsam(session)
        yol = _dosya(tmp_path, [["E1", firma[0], sektor, "EKRAN A.Ş.", v1], ["E2", firma[0], sektor, "", ""]])
        komut = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
        parti = aktarim.yukle(session, komut, yol, "logo", NOW)["parti"]
        session.commit()
        e2 = session.execute(text("SELECT id FROM aktarim_satir WHERE kaynak_anahtar = 'E2'")).scalar()
    _user(client, "okur.aktarim", "is_okuma")
    okur = _login(client, "okur.aktarim", "parola-guvenli-1")
    assert client.get("/aktarim").status_code == 403
    client.cookies.clear()
    _user(client, "bt.aktarim", "bt")
    _login(client, "bt.aktarim", "parola-guvenli-1")
    assert client.get("/aktarim").status_code == 403  # BT yükler ama satırları görmez
    client.cookies.clear()
    from tests.test_kapsam_054 import _user as _kapsamli

    _kapsamli(client, "dar.aktarim", "onaylayici", "04", "702")
    _login(client, "dar.aktarim", "parola-kapsam-1")
    assert client.get("/aktarim").status_code == 403
    client.cookies.clear()
    _kapsamli(client, "avb.aktarim", "onaylayici", "tum", "tum")
    bt = _login(client, "avb.aktarim", "parola-kapsam-1")
    sayfa = client.get(f"/aktarim?parti={parti}")
    assert sayfa.status_code == 200 and "Unvan ya da ad boş" in sayfa.text and "Satır 3" in sayfa.text
    duz = client.post("/aktarim/duzelt", data={"satir_id": e2, "parti": parti, "csrf": bt["csrf"], "atla": "1"}, follow_redirects=False)
    assert duz.status_code == 303
    terfi = client.post("/aktarim/terfi", data={"parti": parti, "csrf": bt["csrf"]}, follow_redirects=False)
    assert terfi.status_code == 303, terfi.text
    with client.app.state.session_factory() as session:
        assert aktarim.ozet_getir(session, parti)["durum"] == {"TERFI": 1, "ATLANDI": 1}
        assert session.execute(text("SELECT count(*) FROM party_identifier WHERE id_value = :v"), {"v": v1}).scalar() == 1


def test_kod_listeleri(client, tmp_path):
    from mdorm import aktarim
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user as _kapsamli

    komut = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    with client.app.state.session_factory() as session:
        firma, _sektor = _kapsam(session)
        mm = tmp_path / "masraf_merkezi_x.csv"
        mm.write_text(
            "CODE;DEFINITION_;SPECODE;aktif;firma_no\n"
            f"100;GENEL YÖNETİM;;1;{firma[0]}\n"
            f"100;GENEL YÖNETİM;;1;{firma[0]}\n"      # aynı firmada kod tekrarı
            f"200;SATIŞ;;1;{firma[0]}\n"
            f"200;PAZARLAMA;;0;{firma[1]}\n"           # aynı kod, başka firmada farklı ad
            f"300;;;1;{firma[0]}\n"                    # ad boş
            f"400;DEPO;;1;999\n",                      # tanımsız firma
            encoding="utf-8",
        )
        ozet = aktarim.yukle_kod(session, komut, mm, "masraf_merkezi", "nexus", NOW)
        session.commit()
        assert ozet["durum"] == {"SORUNLU": 6}
        assert ozet["sorun"] == {"KOD_TEKRAR": 2, "KOD_COK_AD": 2, "AD_BOS": 1, "FIRMA_YOK": 1}
        ok = tmp_path / "ozel_kod_x.csv"
        ok.write_text(
            "CODETYPE;SPECODETYPE;SPECODE;DEFINITION_;firma_no\n"
            f"1;26;04.0601;KALDIRIM TUZLASI;{firma[0]}\n"
            f"1;26;040602;TUZ İHRACAT;{firma[0]}\n",
            encoding="utf-8",
        )
        o2 = aktarim.yukle_kod(session, komut, ok, "ozel_kod", "nexus", NOW, sektor_yer=True)
        session.commit()
        assert o2["durum"] == {"TEMIZ": 1, "SORUNLU": 1} and o2["sorun"] == {"BICIM_SEKTOR_YER": 1}
        bozuk = session.execute(text("SELECT id FROM aktarim_kod WHERE kod = '040602'")).scalar()
        assert session.execute(text("SELECT tur FROM aktarim_kod WHERE id = :i"), {"i": bozuk}).scalar() == "1/26"
        parti2 = o2["parti"]
    _kapsamli(client, "avb.kod", "onaylayici", "tum", "tum")
    avb = _login(client, "avb.kod", "parola-kapsam-1")
    sayfa = client.get(f"/aktarim/kodlar?parti={parti2}")
    assert sayfa.status_code == 200 and "sektör.yer" in sayfa.text
    duz = client.post("/aktarim/kodlar/duzelt", data={"satir_id": bozuk, "parti": parti2, "csrf": avb["csrf"], "kod": "04.0602", "ad": "TUZ İHRACAT", "firma_no": firma[0]}, follow_redirects=False)
    assert duz.status_code == 303
    with client.app.state.session_factory() as session:
        assert aktarim.kod_ozet(session, parti2)["durum"] == {"TEMIZ": 2}
    ortak = client.get("/aktarim")
    assert ortak.status_code == 200 and "ozel_kod_x.csv" not in ortak.text


def test_baglanan_firma_kapsama_eklenir(client, tmp_path):
    """Var olan iş ortağına başka firmadan bağ eklenince kapsam da genişler; eski terfiler kapsam-onar ile onarılır."""
    from mdorm import aktarim

    komut = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    v1, v2 = sentetik_vkn(), sentetik_vkn()
    with client.app.state.session_factory() as session:
        firma, _ = _kapsam(session)
        sektorler = session.execute(text("SELECT code FROM ref_sector ORDER BY 1 LIMIT 2")).scalars().all()
        a = _dosya(tmp_path, [["A1", firma[0], sektorler[0], "KAPSAM A.Ş.", v1], ["A2", firma[0], sektorler[0], "ONAR A.Ş.", v2]], "a.csv")
        b = _dosya(tmp_path, [["B1", firma[1], sektorler[1], "KAPSAM A.Ş.", v1], ["B2", firma[1], sektorler[1], "ONAR A.Ş.", v2]], "b.csv")
        pa = aktarim.yukle(session, komut, a, "logo", NOW)["parti"]
        pb = aktarim.yukle(session, komut, b, "logo", NOW)["parti"]
        session.commit()
        aktarim.terfi(session, ONAYCI, pa, NOW)
        aktarim.terfi(session, ONAYCI, pb, NOW)
        session.commit()
        kapsam = session.execute(
            text("SELECT p.scope_sektor, p.scope_firma, p.version FROM party p JOIN party_identifier i ON i.party_id = p.id WHERE i.id_value = :v"),
            {"v": v1},
        ).one()
        assert set(zip(kapsam[0], kapsam[1])) == {(sektorler[0], firma[0]), (sektorler[1], firma[1])}
        assert kapsam[2] == 2
        # 0.1.152 öncesi durumu taklit et: ikinci kaydın kapsamını tek çifte indir
        pid = session.execute(text("SELECT party_id FROM party_identifier WHERE id_value = :v"), {"v": v2}).scalar()
        session.execute(text("UPDATE party SET scope_sektor = :s, scope_firma = :f WHERE id = :id"),
                        {"s": [sektorler[0]], "f": [firma[0]], "id": pid})
        session.commit()
        assert aktarim.kapsam_onar(session, komut, NOW) == {"onarilan": 1}
        session.commit()
        assert aktarim.kapsam_onar(session, komut, NOW) == {"onarilan": 0}
        s, f = session.execute(text("SELECT scope_sektor, scope_firma FROM party WHERE id = :id"), {"id": pid}).one()
        assert set(zip(s, f)) == {(sektorler[0], firma[0]), (sektorler[1], firma[1])}


def test_uretim_yukle_denetle_duzelt(client, tmp_path):
    """Üretim ana verisi: malzeme, ürün ağacı ve satırı, rota ve satırı ara tabloya girer, çapraz denetlenir."""
    from mdorm import aktarim, aktarim_uretim
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user as _kapsamli

    komut = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())

    def yaz(ad, metin):
        yol = tmp_path / ad
        yol.write_text(metin, encoding="utf-8")
        return yol

    with client.app.state.session_factory() as session:
        firma, _sektor = _kapsam(session)
        f = firma[0]
        with pytest.raises(MdormError):
            aktarim_uretim.yukle(session, OKUR, yaz("yetkisiz.csv", "kart_kodu;ad\nX;Y\n"), "malzeme", "logo", NOW, firma_no=f)
        with pytest.raises(MdormError):
            aktarim_uretim.yukle(session, komut, yaz("set.csv", "kart_kodu;ad\nX;Y\n"), "masraf_merkezi", "logo", NOW, firma_no=f)
        m = aktarim_uretim.yukle(session, komut, yaz("malzeme_x.csv",
            "firma_no;logicalref;kart_kodu;ad;kart_turu;aktif\n"
            f"{f};1;M-001;HAM TUZ;10;1\n"
            f"{f};2;M-002;RAFİNE TUZ;12;1\n"
            f"{f};3;M-003;RAFİNE TUZ;12;0\n"          # aynı ad, farklı kod
            f"{f};4;M-004;\"TORBA; 25 KG\";10;1\n"    # ad içinde ayraç
            f"{f};5;M-005;;10;1\n"                    # ad boş
            "999;6;M-006;PALET;10;1\n"), "malzeme", "logo", NOW)
        assert m["durum"] == {"TEMIZ": 2, "SORUNLU": 4}
        assert m["sorun"] == {"AD_COK_KOD": 2, "AD_BOS": 1, "FIRMA_YOK": 1}
        assert session.execute(text("SELECT ad FROM aktarim_kod WHERE kod = 'M-004'")).scalar() == "TORBA; 25 KG"
        u = aktarim_uretim.yukle(session, komut, yaz("urun_agaci_x.csv",
            "firma_no;recete_kodu;ad;ana_urun_kodu;revizyon;aktif\n"
            f"{f};R-1;RAFİNE TUZ REÇETESİ;M-002;1;1\n"
            f"{f};R-2;OLMAYAN ÜRÜN;M-900;1;1\n"
            f"{f};R-3;ANA ÜRÜNSÜZ;;1;1\n"), "urun_agaci", "logo", NOW)
        assert u["durum"] == {"TEMIZ": 1, "SORUNLU": 2} and u["sorun"] == {"ANA_URUN_KARTSIZ": 1, "ANA_URUN_BOS": 1}
        s = aktarim_uretim.yukle(session, komut, yaz("urun_agaci_satir_x.csv",
            "firma_no;recete_kodu;revizyon;satir_no;bilesen_kodu;bilesen_adi;miktar;birim\n"
            f"{f};R-1;1;1;M-001;HAM TUZ;1,05;KG\n"
            f"{f};R-1;1;2;M-004;TORBA;0;AD\n"         # miktar sıfır
            f"{f};R-1;1;3;M-777;YOK;2;AD\n"           # kartı yok
            f"{f};R-9;1;1;M-001;HAM TUZ;1;KG\n"), "urun_agaci_satir", "logo", NOW)
        assert s["durum"] == {"TEMIZ": 1, "SORUNLU": 3}
        assert s["sorun"] == {"MIKTAR_GECERSIZ": 1, "BILESEN_KARTSIZ": 1, "UST_YOK": 1}
        r = aktarim_uretim.yukle(session, komut, yaz("rota_x.csv", f"firma_no;rota_kodu;ad;aktif\n{f};RT-1;RAFİNASYON;1\n"), "rota", "logo", NOW)
        rs = aktarim_uretim.yukle(session, komut, yaz("rota_satir_x.csv",
            "firma_no;rota_kodu;sira;operasyon_kodu;operasyon_adi\n"
            f"{f};RT-1;1;OP-10;YIKAMA\n{f};RT-1;2;OP-20;KURUTMA\n{f};RT-1;2;OP-20;KURUTMA\n{f};RT-8;1;OP-10;YIKAMA\n"), "rota_satir", "logo", NOW)
        assert r["durum"] == {"TEMIZ": 1}
        assert rs["durum"] == {"TEMIZ": 1, "SORUNLU": 3} and rs["sorun"] == {"KOD_TEKRAR": 2, "UST_YOK": 1}
        sk = aktarim_uretim.yukle(session, komut, yaz("sabit_kiymet_x.csv", f"firma_no;kart_kodu;ad;kayit_kodu\n{f};SK-1;FORKLİFT;001\n{f};SK-1;FORKLİFT;002\n"), "sabit_kiymet", "logo", NOW)
        assert sk["durum"] == {"TEMIZ": 2}
        with pytest.raises(MdormError):
            aktarim_uretim.yukle(session, komut, tmp_path / "rota_x.csv", "rota", "logo", NOW)
        session.commit()
        assert aktarim_uretim.sayilar(session)["malzeme"] == {"toplam": 6, "temiz": 2}
        assert session.execute(text("SELECT count(*) FROM product WHERE code LIKE 'M-%'")).scalar() == 0
        bos = session.execute(text("SELECT id FROM aktarim_kod WHERE kod = 'M-005'")).scalar()
        kartsiz = session.execute(text("SELECT id FROM aktarim_kod WHERE veri_seti = 'urun_agaci_satir' AND kod = 'M-777'")).scalar()
        parti_m, parti_s = m["parti"], s["parti"]
    _kapsamli(client, "avb.uretim", "onaylayici", "tum", "tum")
    avb = _login(client, "avb.uretim", "parola-kapsam-1")
    alan = client.get("/anaveri/12")
    assert alan.status_code == 200 and "Kaynaktan aktarılan" in alan.text
    sayfa = client.get(f"/aktarim/kodlar?parti={parti_s}")
    assert sayfa.status_code == 200 and "malzeme kartı yok" in sayfa.text and "bağlı olduğu kod R-1" in sayfa.text
    duz = client.post("/aktarim/kodlar/duzelt", data={"satir_id": bos, "parti": parti_m, "csrf": avb["csrf"], "kod": "M-005", "ad": "ETİKET", "firma_no": f}, follow_redirects=False)
    assert duz.status_code == 303
    duz = client.post("/aktarim/kodlar/duzelt", data={"satir_id": kartsiz, "parti": parti_s, "csrf": avb["csrf"], "kod": "M-005", "ad": "ETİKET", "firma_no": f}, follow_redirects=False)
    assert duz.status_code == 303
    with client.app.state.session_factory() as session:
        assert session.execute(text("SELECT durum FROM aktarim_kod WHERE id = :i"), {"i": bos}).scalar() == "TEMIZ"
        satir = session.execute(text("SELECT durum, sorunlar FROM aktarim_kod WHERE id = :i"), {"i": kartsiz}).one()
        assert satir.durum == "TEMIZ" and list(satir.sorunlar) == []


def test_uretim_terfi_tekil_kayit_firma_bagi(client, tmp_path, monkeypatch):
    """13 Aralık 2026: malzeme grup genelinde tekil kayıt + firma bağı; ürün ağacı, rota, sabit kıymet asıl kayda geçer."""
    from mdorm import aktarim_uretim, uretim_terfi
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user as _kapsamli

    komut = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())

    def yukle(session, ad, seti, metin):
        yol = tmp_path / ad
        yol.write_text(metin, encoding="utf-8")
        return aktarim_uretim.yukle(session, komut, yol, seti, "logo", NOW)

    with client.app.state.session_factory() as session:
        firma, _sektor = _kapsam(session)
        f, g = firma[0], firma[1]
        yukle(session, "m_f.csv", "malzeme",
              "firma_no;logicalref;kart_kodu;ad;kart_turu;aktif;son_hareket_tarihi\n"
              f"{f};1;T-HAM;HAM TUZ;10;1;2026-11-01\n"
              f"{f};2;T-RAF;RAFİNE TUZ;12;1;2026-11-01\n"
              f"{f};3;T-RAF2;RAFİNE TUZ;12;0;2020-01-01\n"     # aynı ad farklı kod: geçer, birleştirme adayı, durduruldu
              f"{f};4;T-PAS;PASİF AMA HAREKETLİ;10;0;2026-10-01\n"
              f"{f};5;T-FORK;FORKLİFT KARTI;4;1;\n"             # sabit kıymet kartı: malzeme sayılmaz
              f"{f};6;T-BOS;;10;1;\n")                           # ad boş: kalır
        yukle(session, "m_g.csv", "malzeme",
              "firma_no;logicalref;kart_kodu;ad;kart_turu;aktif;son_hareket_tarihi\n"
              f"{g};7;T-HAM;HAM TUZ;10;1;\n"                     # aynı kod aynı ad: var olan kayda bağlanır
              f"{g};8;T-RAF;BAŞKA BİR ŞEY;10;1;\n"               # aynı kod farklı ad: çakışma, kalır
              f"{g};9;T-PAS;PASİF AMA HAREKETLI;10;1;\n")        # aynı kod, adı az farklı: çakışma, karar bekler
        yukle(session, "ua.csv", "urun_agaci",
              "firma_no;recete_kodu;ad;ana_urun_kodu;revizyon;aktif\n"
              f"{f};R-TAM;RAFİNE REÇETE;T-RAF;1;1\n{f};R-EKSIK;EKSİK REÇETE;T-RAF2;1;1\n{f};R-BOS;GİRDİSİZ;T-RAF;1;1\n")
        yukle(session, "uas.csv", "urun_agaci_satir",
              "firma_no;recete_kodu;revizyon;satir_no;satir_turu;bilesen_kodu;bilesen_adi;miktar\n"
              f"{f};R-TAM;1;1;0;T-HAM;HAM TUZ;1,05\n{f};R-TAM;1;2;4;T-RAF;RAFİNE TUZ;1\n{f};R-TAM;1;3;1;T-HAM;HAM TUZ;1\n"
              f"{f};R-EKSIK;1;1;0;T-BOS;;2\n{f};R-BOS;1;1;4;T-RAF;RAFİNE TUZ;1\n")
        yukle(session, "rt.csv", "rota", f"firma_no;rota_kodu;ad;aktif\n{f};RT-T1;RAFİNASYON;1\n")
        yukle(session, "rts.csv", "rota_satir", f"firma_no;rota_kodu;sira;operasyon_kodu;operasyon_adi\n{f};RT-T1;1;OP-10;YIKAMA\n{f};RT-T1;2;OP-20;KURUTMA\n")
        yukle(session, "sk.csv", "sabit_kiymet",
              "firma_no;kart_kodu;ad;kayit_kodu;kayit_adi;kayit_iptal\n"
              f"{f};255.01;FORKLİFT;001;FORKLİFT 3 TON;0\n{f};255.01;FORKLİFT;002;İPTAL;1\n{f};255.02;KAYITSIZ KART;;;\n")
        session.commit()
        with pytest.raises(MdormError):
            uretim_terfi.terfi(session, DAR, f, NOW)
        komut_avb = Principal("yerel-komut", "POZ-ANAVERI-09", "yerel-komut", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))
        with pytest.raises(MdormError):
            uretim_terfi.terfi(session, komut_avb, f, NOW)      # yükleyen geçiremez
        kuru = uretim_terfi.terfi(session, ONAYCI, f, NOW, kuru=True)
        session.commit()
        assert kuru["yazildi"] is False and kuru["malzeme"]["acilan"] == 4
        assert session.execute(text("SELECT count(*) FROM product WHERE code LIKE 'T-%'")).scalar() == 0
        assert session.execute(text("SELECT count(*) FROM aktarim_kod WHERE durum = 'TERFI'")).scalar() == 0
        s0 = uretim_terfi.terfi(session, ONAYCI, f, NOW, recete=False)     # reçeteler bekletilir
        session.commit()
        assert "urun_agaci" not in s0 and s0["malzeme"]["acilan"] == 4 and s0["rota"]["acilan"] == 1
        assert session.execute(text("SELECT count(*) FROM bom_header WHERE product_code LIKE 'T-%'")).scalar() == 0
        # 14 Aralık sabahındaki durum: tür 1 bileşen sayılmadan geçen reçete eksik kalır, sonra yeni sürümle tamamlanır
        monkeypatch.setattr(uretim_terfi, "BILESEN_TURLERI", frozenset({"0"}))
        monkeypatch.setattr(uretim_terfi, "CIKTI_TURLERI", frozenset({"4"}))
        s1 = uretim_terfi.terfi(session, ONAYCI, f, NOW)
        session.commit()
        monkeypatch.undo()
        s1["malzeme"], s1["rota"], s1["sabit_kiymet"] = s0["malzeme"], s0["rota"], s0["sabit_kiymet"]
        assert s1["malzeme"] == {"acilan": 4, "baglanan": 0, "birlestirme_adayi": 2, "kod_cakismasi": 0, "sabit_kiymet_karti": 1, "sorunlu_kalan": 1, "kalan": 0}
        assert s1["urun_agaci"] == {"acilan": 1, "satir": 1, "ana_urun_gecmedi": 0, "bileseni_eksik": 1, "girdisiz": 1, "sorunlu_kalan": 0, "turu_teyit_bekleyen_satir": 1}
        assert s1["rota"] == {"acilan": 1, "operasyon": 2, "kod_cakismasi": 0, "operasyonsuz": 0, "sorunlu_kalan": 0}
        assert s1["sabit_kiymet"] == {"acilan": 2, "iptal_kayit": 1, "sorunlu_kalan": 0}
        yasam = dict(session.execute(text("SELECT product_code, life_state FROM product_lifecycle WHERE product_code LIKE 'T-%'")).all())
        assert yasam == {"T-HAM": "AKTIF", "T-RAF": "AKTIF", "T-RAF2": "DURDURULDU", "T-PAS": "AKTIF"}
        bom = session.execute(text("SELECT h.product_code, h.version_no, l.component_code, l.quantity FROM bom_header h JOIN bom_line l ON l.header_id = h.id WHERE h.product_code = 'T-RAF'")).one()
        assert (bom.product_code, bom.version_no, bom.component_code, str(bom.quantity)) == ("T-RAF", 1, "T-HAM", "1.0500")
        assert session.execute(text("SELECT count(*) FROM routing_operation o JOIN routing_header h ON h.id = o.header_id WHERE h.code = 'RT-T1'")).scalar() == 2
        assert sorted(session.execute(text("SELECT code FROM fixed_asset WHERE code LIKE :k"), {"k": f"{f}-255.%"}).scalars()) == [f"{f}-255.01/001", f"{f}-255.02"]
        onay = session.execute(text("SELECT status, requested_by, approved_by, scope_firma FROM product WHERE code = 'T-HAM'")).one()
        assert (onay.status, onay.requested_by, onay.approved_by, list(onay.scope_firma)) == ("ONAYLI", "yerel-komut", "onayci", [f])
        tekrar = uretim_terfi.terfi(session, ONAYCI, f, NOW)       # ikinci basış bir şey açmaz
        assert tekrar["malzeme"]["acilan"] == 0 and tekrar["urun_agaci"]["acilan"] == 0 and tekrar["sabit_kiymet"]["acilan"] == 0
        s2 = uretim_terfi.terfi(session, ONAYCI, g, NOW)
        session.commit()
        assert s2["malzeme"]["baglanan"] == 1 and s2["malzeme"]["kod_cakismasi"] == 2 and s2["malzeme"]["acilan"] == 0
        assert session.execute(text("SELECT count(*) FROM product WHERE code = 'T-HAM'")).scalar() == 1
        assert sorted(session.execute(text("SELECT scope_firma FROM product WHERE code = 'T-HAM'")).scalar()) == sorted([f, g])
        assert session.execute(text("SELECT count(*) FROM uretim_firma_bag WHERE tablo = 'product' AND logo_kod = 'T-HAM'")).scalar() == 2
        cakisan = session.execute(text("SELECT durum, sorunlar FROM aktarim_kod WHERE firma_no = :g AND kod = 'T-RAF'"), {"g": g}).one()
        assert cakisan.durum == "SORUNLU" and "KOD_CAKISMA" in cakisan.sorunlar
        gecen = session.execute(text("SELECT id, parti_id FROM aktarim_kod WHERE firma_no = :f AND kod = 'T-HAM' AND veri_seti = 'malzeme'"), {"f": f}).one()
        with pytest.raises(MdormError):
            from mdorm import aktarim
            aktarim.duzelt_kod(session, ONAYCI, gecen.id, {"ad": "DEĞİŞTİ"}, NOW)
        session.rollback()
    _kapsamli(client, "avb.terfi", "onaylayici", "tum", "tum")
    avb = _login(client, "avb.terfi", "parola-kapsam-1")
    sayfa = client.get(f"/aktarim/uretim?say={f}")
    assert sayfa.status_code == 200 and "hiçbir şey yazılmadı" in sayfa.text
    with client.app.state.session_factory() as session:
        satir = {r["firma_no"]: r for r in uretim_terfi.firmalar(session)}
        # f: yalnız sabit kıymet kartı, adı boş kart ve iki sorunlu reçete kaldı; g: kod çakışması karar bekliyor
        assert (satir[f]["gecebilir"], satir[f]["sabit_kiymet_karti"], satir[f]["karar"], satir[f]["recete"], satir[f]["teyit"]) == (0, 1, 2, 2, 1)
        assert (satir[g]["gecebilir"], satir[g]["karar"], satir[g]["cakisma"]) == (0, 2, 2)
        assert satir[f]["son"]["detail"]["malzeme"]["acilan"] == 0
        assert session.execute(text("SELECT teyit_bekleyen_satir FROM uretim_firma_bag WHERE tablo = 'bom_header' AND logo_kod = 'R-TAM'")).scalar() == 1
    sayfa = client.get("/aktarim/uretim")
    assert "Geçecek satır kalmadı" in sayfa.text and "reçete eksik satırla geçti" in sayfa.text and "Son basış" in sayfa.text
    assert 'name="recete"' in sayfa.text
    with client.app.state.session_factory() as session:
        with pytest.raises(MdormError):
            uretim_terfi.recete_tamamla(session, komut_avb, f, NOW)      # yükleyen tamamlayamaz
        kuru = uretim_terfi.recete_tamamla(session, ONAYCI, f, NOW, kuru=True)
        session.commit()
        assert (kuru["acilan"], kuru["satir"], kuru["eklenen_satir"], kuru["yazildi"]) == (1, 2, 1, False)
        assert session.execute(text("SELECT count(*) FROM bom_header WHERE product_code = 'T-RAF'")).scalar() == 1
    assert "reçete tamamlama sayımı" in client.get(f"/aktarim/uretim?tamamla_say={f}").text
    tamam = client.post("/aktarim/uretim/recete-tamamla", data={"firma": f, "csrf": avb["csrf"]}, follow_redirects=False)
    assert tamam.status_code == 303
    with client.app.state.session_factory() as session:
        surumler = session.execute(text(
            "SELECT h.version_no, count(l.id), sum(l.quantity) FROM bom_header h JOIN bom_line l ON l.header_id = h.id WHERE h.product_code = 'T-RAF' GROUP BY 1 ORDER BY 1")).all()
        assert [(v, n, str(q)) for v, n, q in surumler] == [(1, 1, "1.0500"), (2, 2, "2.0500")]
        bag = session.execute(text(
            "SELECT b.teyit_bekleyen_satir, h.version_no FROM uretim_firma_bag b JOIN bom_header h ON h.id = b.hedef_id WHERE b.tablo = 'bom_header' AND b.logo_kod = 'R-TAM'")).one()
        assert tuple(bag) == (0, 2)
        assert uretim_terfi.recete_tamamla(session, ONAYCI, f, NOW)["acilan"] == 0      # ikinci kez bir şey açmaz
        session.rollback()
    bas = client.post("/aktarim/uretim/terfi", data={"firma": f, "csrf": avb["csrf"], "sektor": ""}, follow_redirects=False)
    assert bas.status_code == 303
    kutu = client.post("/aktarim/uretim/terfi", data={"firma": f, "csrf": avb["csrf"], "sektor": "", "recete": "1"}, follow_redirects=False)
    assert kutu.status_code == 303
    alan = client.get("/anaveri/12")
    assert alan.status_code == 200 and "Asıl kayda geçen" in alan.text
    # kod çakışması kararları: aynı malzeme var olan kayda bağlanır, farklı malzeme firma önekli kodla ayrı açılır
    with client.app.state.session_factory() as session:
        liste = uretim_terfi.karar_listesi(session, g)
        assert liste["toplam"] == 2 and [r["kod"] for r in liste["satirlar"]] == ["T-PAS", "T-RAF"]      # benzer ad önce
        idler = {r["kod"]: r["id"] for r in liste["satirlar"]}
        with pytest.raises(MdormError):
            uretim_terfi.karar_ver(session, komut_avb, g, {idler["T-PAS"]: "BAGLA"}, NOW)      # yükleyen karar veremez
        with pytest.raises(MdormError):
            uretim_terfi.karar_ver(session, ONAYCI, g, {idler["T-PAS"]: "SIL"}, NOW)
        session.rollback()
    karar_sayfa = client.get(f"/aktarim/uretim/karar?firma={g}")
    assert karar_sayfa.status_code == 200 and "BAŞKA BİR ŞEY" in karar_sayfa.text and "kod çakışmasına karar ver" in client.get("/aktarim/uretim").text
    uygula = client.post("/aktarim/uretim/karar", data={
        "firma": g, "csrf": avb["csrf"], "sektor": "", f"karar-{idler['T-PAS']}": "BAGLA", f"karar-{idler['T-RAF']}": "AYRI"}, follow_redirects=False)
    assert uygula.status_code == 303
    with client.app.state.session_factory() as session:
        pas = session.execute(text("SELECT title, scope_firma FROM product WHERE code = 'T-PAS'")).one()
        assert pas.title == "PASİF AMA HAREKETLİ" and sorted(pas.scope_firma) == sorted([f, g])      # grup kaydının adı değişmez
        ayri = session.execute(text("SELECT p.title, p.scope_firma, b.logo_kod FROM product p JOIN uretim_firma_bag b ON b.hedef_id = p.id AND b.tablo = 'product' WHERE p.code = :k"), {"k": f"{g}-T-RAF"}).one()
        assert (ayri.title, list(ayri.scope_firma), ayri.logo_kod) == ("BAŞKA BİR ŞEY", [g], "T-RAF")
        assert session.execute(text("SELECT count(*) FROM aktarim_kod WHERE firma_no = :g AND veri_seti = 'malzeme' AND durum = 'TERFI'"), {"g": g}).scalar() == 3
        assert uretim_terfi.karar_listesi(session, g)["toplam"] == 0
        assert uretim_terfi.karar_ver(session, ONAYCI, g, {idler["T-RAF"]: "AYRI"}, NOW) == {"firma": g, "baglanan": 0, "ayri_acilan": 0, "atlanan": 1}
        session.rollback()
