"""Grup firma listesi yüklemesi (0.1.171): xlsx okuma, grup şirket önerisi + dört göz onay, sicil/şube/yetkili, yalnız ad bağ önerisi."""
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape

import pytest
from sqlalchemy import text

from mdorm import grup_listesi, grup_sirket, kisi_kurum
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.validators import sentetik_tckn, sentetik_vkn
from mdorm.xlsx_oku import Kitap
from tests.test_sicil import KOMUT, _ortak
from tests.test_sicil_kart import NOW, _gercek

VY = Principal("vy.liste", "POZ-VERI-YON-01", "vy.liste", ("VERI_YONETIMI",), (), ())
VY2 = Principal("vy.onay", "POZ-VERI-YON-02", "vy.onay", ("VERI_YONETIMI",), (), ())


def _vkn():
    while True:
        v = sentetik_vkn()
        if v[0] != "0":
            return v


def _hucre(ref, v, tarih_stil):
    if v is None:
        return ""
    if isinstance(v, datetime):
        seri = (v - datetime(1899, 12, 30)).days
        return f'<c r="{ref}" s="{tarih_stil}"><v>{seri}</v></c>'
    if isinstance(v, int):
        return f'<c r="{ref}"><v>{v}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>'


def _xlsx(yol, sayfalar: dict[str, list[list]]):
    harf = "ABCDEFGHIJKLMNOP"
    with zipfile.ZipFile(yol, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        sheets, rels = [], []
        for i, (ad, satirlar) in enumerate(sayfalar.items(), 1):
            sheets.append(f'<sheet name="{escape(ad)}" sheetId="{i}" r:id="rId{i}"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="x" Target="worksheets/sheet{i}.xml"/>')
            rows = "".join(
                f'<row r="{r}">' + "".join(_hucre(f"{harf[j]}{r}", v, 1) for j, v in enumerate(s)) + "</row>"
                for r, s in enumerate(satirlar, 1)
            )
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{rows}</sheetData></worksheet>')
        z.writestr("xl/workbook.xml",
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(sheets) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
        z.writestr("xl/styles.xml",
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cellXfs count="2">'
                   '<xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>')


def _liste(tmp_path, vkn, ikinci_vkn):
    yol = tmp_path / "grup.xlsx"
    _xlsx(yol, {
        "Vergi No": [
            [None, "FİRMA", "VERGİ  NO", "VERGİ DAİRESİ"],
            [None, "ÖRNEK NAKLİYE A.Ş.", int(vkn), "MERAM VERGİ DAİRESİ"],
            [None, "ÖRNEK İKİNCİ A.Ş.", int(ikinci_vkn), "SELÇUK VERGİ DAİRESİ"],
        ],
        "Mersis-Ticaret Sicil": [
            ["SIRA NO", "Unvan", "Kuruluş Tarihi", "Firma Durumu", "MERSİS No", "Ticaret Sicil No / Dosya No",
             "Ticaret Sicili Müdürlüğü", "Firma Adres Bilgisi", "YETKİLİ", "YETKİ ŞEKLİ", "YETKİ SÜRESİ"],
            [1, "ÖRNEK NAKLİYE ANONİM ŞİRKETİ-MERKEZ", datetime(1981, 6, 19), "Aktif", "0" + vkn + "00013", "11641",
             "KONYA TİCARET SİCİLİ MÜDÜRLÜĞÜ", "BEDİR MAH. NO: 1 SELÇUKLU/KONYA", "ALİ ÖRNEK, VELİ ÖRNEK",
             "Herhangi Birisiyle Müştereken Temsile Yetkilidir.", datetime(2027, 2, 19)],
            [2, "ÖRNEK NAKLİYE ANONİM ŞİRKETİ KONYA ŞUBESİ", datetime(2008, 3, 31), "Aktif", int(vkn + "00084"), 34427,
             "KONYA TİCARET SİCİLİ MÜDÜRLÜĞÜ", "HACI YUSUF MAH. NO:77 SELÇUKLU/KONYA", "ALİ ÖRNEK",
             "Münferiden Temsile Yetkilidir.", "Aksi Karar Alınıncaya Kadar"],
            [3, "ÖRNEK NAKLİYE ANONİM ŞİRKETİ BÜSAN ŞUBESİ", datetime(2019, 6, 13), "Aktif", "0" + vkn + "00048", "55700",
             "KONYA TİCARET SİCİLİ MÜDÜRLÜĞÜ", "ANKARA CAD. NO: 216/1 KARATAY/KONYA", "Firmanın yetkilisi bulunmamaktadır.", None, None],
        ],
    })
    return yol


def test_xlsx_oku_tarih_ve_sayi(tmp_path):
    yol = tmp_path / "a.xlsx"
    _xlsx(yol, {"S": [["a", 5, datetime(2027, 2, 19)]]})
    k = Kitap(yol)
    assert k.satirlar("S") == [("a", 5, datetime(2027, 2, 19))]


def test_vkn_bastaki_sifir(tmp_path):
    from mdorm.validators import vkn_kontrol_hanesi

    ilk9 = "05" + sentetik_vkn()[2:9]
    vkn = ilk9 + vkn_kontrol_hanesi(ilk9)
    liste = grup_listesi.oku(_liste(tmp_path, vkn, _vkn()))
    assert liste.firmalar[0].vergi_no == vkn and liste.sorunlar["VKN_BASTAKI_SIFIR"] == 1
    assert liste.firmalar[0].subeler[0]["mersis_no"] == "0" + vkn + "00084"   # iki sıfır yutulmuş MERSİS


def test_oku_mersis_ve_subeler(tmp_path):
    vkn, v2 = _vkn(), _vkn()
    liste = grup_listesi.oku(_liste(tmp_path, vkn, v2))
    assert liste.sicil_satiri == 3
    f = liste.firmalar[0]
    assert f.merkez["mersis_no"] == "0" + vkn + "00013" and len(f.subeler) == 2
    assert f.subeler[0]["mersis_no"].startswith("0")                  # baştaki sıfır geri eklendi
    assert liste.sorunlar["MERSIS_BASTAKI_SIFIR"] == 1
    assert liste.sorunlar["MERKEZ_SATIRI_YOK"] == 1                   # ikinci firmanın sicil satırı yok
    assert f.merkez["yetki_bitis"] == date(2027, 2, 19) and f.merkez["yetkililer"] == ["ALİ ÖRNEK", "VELİ ÖRNEK"]
    assert f.subeler[0]["yetki_bitis"] is None and f.subeler[0]["yetki_suresi"].startswith("Aksi")
    assert f.subeler[1]["yetkililer"] == []
    assert f.merkez["il"] == "KONYA" and f.merkez["ilce"] == "SELÇUKLU"
    assert grup_listesi.tarih_ya_da_metin("18.12.2027 tarihine kadar")[0] == date(2027, 12, 18)


def test_yukle_onay_sicil_ve_bag(client, tmp_path):
    vkn, v2, tckn = _vkn(), _vkn(), sentetik_tckn()
    with client.app.state.session_factory() as session:
        kurum = _ortak(session, tmp_path, vkn)
        kisi = _gercek(session, tmp_path, tckn)          # ALİ ÖRNEK
        liste = grup_listesi.oku(_liste(tmp_path, vkn, v2))
        with pytest.raises(MdormError):
            grup_listesi.yukle(session, KOMUT, liste, NOW)
        s = grup_listesi.yukle(session, VY, liste, NOW, dosya_adi="grup.xlsx")
        session.commit()
        assert s["grup_oneri"] == 2 and s["kart_eslesti"] == 1 and s["kart_yok"] == 1
        assert s["sicil_yazildi"] == 1 and s["sube"] == 2 and s["yetkili"] == 3
        assert s["yetki_bitisi_1_yil_icinde"] == 2
        # tekrar yükleme yeni öneri açmaz
        assert grup_listesi.yukle(session, VY, liste, NOW)["grup_zaten_acik"] == 2
        session.rollback()

        kayit = session.execute(text("SELECT id FROM grup_sirket WHERE vkn_ozet = :o"), {"o": grup_sirket.vkn_ozet(vkn)}).scalar()
        with pytest.raises(MdormError) as e:
            grup_sirket.onayla(session, VY, kayit, NOW)
        assert e.value.kod == "DORT_GOZ"
        session.rollback()
        grup_sirket.onayla(session, VY2, kayit, NOW)
        session.commit()
        assert session.execute(text("SELECT grup_ici FROM party WHERE id = :p"), {"p": kurum}).scalar() is True

        sic = session.execute(text("SELECT kart, kaynak, vergi_dairesi, sube_sayisi FROM party_sicil WHERE party_id = :p"), {"p": kurum}).one()
        assert tuple(sic) == ("GRUP_LISTESI", "ELLE", "MERAM VERGİ DAİRESİ", 2)

        b = kisi_kurum.oner(session, kisi_kurum_principal(), NOW)
        session.commit()
        assert b["ad_eslesmesi"] == 1 and b["oneri"] == 1 and b["kisi_karti_yok"] == 1
        bag = kisi_kurum.baglar(session, kisi, NOW.date())
        assert len(bag) == 1 and bag[0]["eslesme"] == "ELLE" and bag[0]["durum"] == "ONERI"


def kisi_kurum_principal():
    return Principal("avb.liste", "POZ-ANAVERI-01", "avb.liste", ("ANA_VERI_BIRIMI",), (), (), kapsam=(("tum", "tum"),))


def test_grup_sirket_ekrani(client, tmp_path):
    from tests.test_guvenlik_053 import _login
    from tests.test_kapsam_054 import _user

    vkn, v2 = _vkn(), _vkn()
    with client.app.state.session_factory() as session:
        _ortak(session, tmp_path, vkn)
        grup_listesi.yukle(session, VY, grup_listesi.oku(_liste(tmp_path, vkn, v2)), NOW)
        session.commit()
    _user(client, "vy.ekran", "veri_yonetimi")
    oturum = _login(client, "vy.ekran", "parola-kapsam-1")
    r = client.get("/grup-sirket")
    assert r.status_code == 200, r.text
    assert "Onay bekliyor" in r.text and "Bir yıl içinde biten yetkiler" in r.text and "Merkez yetkilisi" in r.text
    assert vkn not in r.text
    kayit = r.text.split('name="kayit_id" value="')[1].split('"')[0]
    k = client.post("/grup-sirket/onay", data={"kayit_id": kayit, "csrf": oturum["csrf"]}, follow_redirects=False)
    assert k.status_code == 303 and "hata" not in k.headers["location"]
    _user(client, "okur.grup", "is_okuma")
    _login(client, "okur.grup", "parola-kapsam-1")
    assert client.get("/grup-sirket").status_code == 403
