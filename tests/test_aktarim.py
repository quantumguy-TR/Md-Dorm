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
