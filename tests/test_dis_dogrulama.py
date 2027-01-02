"""0.1.187: yabancı iş ortağı doğrulaması (ülke sicilleri + KDV servisleri). Canlı istek atılmaz; yanıtlar kaynakların
belgelenmiş yapısıyla sahte taşımadan gelir."""
from datetime import datetime, timezone

from sqlalchemy import text

from mdorm import dis_dogrulama as dd
from tests.test_sicil import KOMUT, _ortak
from mdorm.validators import sentetik_vkn

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)


def _y(status=200, body=None, metin=""):
    return {"status": status, "body": body, "text": metin, "retry_after": None}


class Sahte:
    """url öneki → yanıt ya da yanıt listesi (sırayla)."""

    def __init__(self, yollar):
        self.yollar, self.cagri = yollar, []

    def istek(self, yontem, url, **kw):
        self.cagri.append((yontem, url, kw))
        for onek, y in self.yollar.items():
            if url.startswith(onek):
                if isinstance(y, list):
                    return y.pop(0) if len(y) > 1 else y[0]
                return y(url, kw) if callable(y) else y
        return _y(404)


def _ayar(**kw):
    return dd.Ayar(etkin=True, aralik_sn=0, **kw)


_uyu = lambda s: None  # noqa: E731


UID_YANIT = """<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>
<GetByUIDResponse xmlns="http://www.uid.admin.ch/xmlns/uid-wse"><GetByUIDResult>
<organisationType xmlns="http://www.uid.admin.ch/xmlns/uid-wse-shared/2">
 <organisation xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><organisationIdentification>
  <organisationName xmlns="http://www.ech.ch/xmlns/eCH-0097/5">Örnek Salz AG</organisationName>
  <legalForm xmlns="http://www.ech.ch/xmlns/eCH-0097/5">0106</legalForm></organisationIdentification>
  <address><street xmlns="http://www.ech.ch/xmlns/eCH-0010/6">Bahnhofstrasse</street>
  <houseNumber xmlns="http://www.ech.ch/xmlns/eCH-0010/6">1</houseNumber>
  <swissZipCode xmlns="http://www.ech.ch/xmlns/eCH-0010/6">8001</swissZipCode>
  <town xmlns="http://www.ech.ch/xmlns/eCH-0010/6">Zürich</town></address></organisation>
 <uidregInformation xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><uidregStatusEnterpriseDetail>3</uidregStatusEnterpriseDetail></uidregInformation>
 <vatRegisterInformation xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><vatStatus>2</vatStatus></vatRegisterInformation>
</organisationType></GetByUIDResult></GetByUIDResponse></s:Body></s:Envelope>"""


def test_ulke_ve_plan():
    assert dd.ulke_kodu("LİTVANYA") == "LT" and dd.ulke_kodu("İtalya") == "IT" and dd.ulke_kodu("el") == "GR"
    assert dd.ulke_kodu("Belçika") == "BE" and dd.ulke_kodu("Bilinmeyen") == ""
    assert dd.sorgu_plani("FRANSA", "FR 40 303265045") == [("VIES", "40303265045"), ("FR_RNE", "303265045")]
    assert dd.sorgu_plani("GR", "EL094014201") == [("VIES", "094014201")]
    assert dd.sorgu_plani("CH", "CHE-116.281.710 MWST") == [("CH_UID", "116281710")]
    assert dd.sorgu_plani("NO", "NO923609016MVA") == [("NO_BRREG", "923609016")]
    assert dd.sorgu_plani("FI", "FI01120389") == [("VIES", "01120389"), ("FI_PRH", "0112038-9")]
    assert dd.sorgu_plani("CZ", "CZ00006947") == [("VIES", "00006947"), ("CZ_ARES", "00006947")]
    assert dd.sorgu_plani("PL", "PL5260250995") == [("VIES", "5260250995"), ("PL_WL", "5260250995")]
    assert dd.sorgu_plani("RO", "RO 14399840") == [("VIES", "14399840"), ("ANAF", "14399840")]
    assert dd.sorgu_plani("GB", "GB870521927") == [("GB_HMRC", "870521927")]
    assert dd.sorgu_plani("GB", "SC123456") == [("GB_CH", "SC123456")]
    assert dd.sorgu_plani("US", "5493001KJTIIGC8Y1R12") == [("GLEIF", "5493001KJTIIGC8Y1R12")]
    assert dd.sorgu_plani("RU", "7707083893") == [] and dd.sorgu_plani("", "DE123") == []
    assert dd.lei_gecerli("5493001KJTIIGC8Y1R12") and not dd.lei_gecerli("5493001KJTIIGC8Y1R13")


def test_vies_gecerli_gecersiz_mesgul():
    u = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/"
    t = Sahte({u + "IT/vat/1": _y(body={"isValid": True, "name": "HALO INDUSTRY SPA", "address": "VIA X 1\nUDINE", "userError": "VALID"}),
               u + "LT/vat/2": _y(body={"isValid": False, "name": "---", "address": "---", "userError": "INVALID"}),
               u + "DK/vat/3": [_y(body={"isValid": False, "userError": "MS_UNAVAILABLE"}),
                                _y(body={"isValid": True, "name": "BRENNTAG NORDIC A/S", "address": "-", "userError": "VALID"})],
               u + "EL/vat/4": _y(body={"isValid": False, "userError": "MS_MAX_CONCURRENT_REQ"})})
    a = _ayar(azami_deneme=2)
    s = dd.vies(a, "IT", "1", t, _uyu)
    assert s["sonuc"] == "GECERLI" and s["unvan"] == "HALO INDUSTRY SPA" and s["adres"] == "VIA X 1 UDINE" and s["resmi_no"] == "IT1"
    s = dd.vies(a, "LT", "2", t, _uyu)
    assert s["sonuc"] == "GECERSIZ" and s["unvan"] == ""
    s = dd.vies(a, "DK", "3", t, _uyu)
    assert s["sonuc"] == "GECERLI" and s["adres"] == ""
    assert dd.vies(a, "GR", "4", t, _uyu)["sonuc"] == "SERVIS_YOK"


def test_ulke_sicilleri():
    a = _ayar(azami_deneme=1)
    anaf = Sahte({dd.ANAF_URL: _y(body={"found": [{"date_generale": {"cui": 14399840, "denumire": "DANTE INTERNATIONAL SA",
                                                                      "adresa": "BUCURESTI", "stare_inregistrare": "INREGISTRAT din data 01.01.2002"},
                                                    "inregistrare_scop_Tva": {"scpTVA": True, "perioade_TVA": []},
                                                    "stare_inactiv": {"statusInactivi": False}}], "notFound": []})})
    s = dd.anaf(a, "14399840", anaf, _uyu, bugun="2027-01-02")
    assert s["sonuc"] == "GECERLI" and s["faal"] and "KDV kayıtlı" in s["durum_metni"]
    assert anaf.cagri[0][2]["json_govde"] == [{"cui": 14399840, "data": "2027-01-02"}]
    yok = Sahte({dd.ANAF_URL: _y(body={"found": [], "notFound": [1]})})
    assert dd.anaf(a, "1", yok, _uyu, bugun="2027-01-02")["sonuc"] == "BULUNAMADI"

    fr = Sahte({dd.FR_URL: _y(body={"results": [{"siren": "303265045", "nom_complet": "ORNEK SEL SAS", "etat_administratif": "C",
                                                 "date_fermeture": "2020-01-01", "siege": {"adresse": "1 RUE X 75001 PARIS"}}]})})
    s = dd.fr_rne(a, "303265045", fr, _uyu)
    assert s["sonuc"] == "FAAL_DEGIL" and s["faal"] is False and "2020-01-01" in s["durum_metni"]
    assert dd.fr_rne(a, "999999999", fr, _uyu)["sonuc"] == "BULUNAMADI"

    cz = Sahte({dd.ARES_URL + "/00006947": _y(body={"ico": "00006947", "obchodniJmeno": "Ministerstvo financí", "dic": "CZ00006947",
                                                    "sidlo": {"textovaAdresa": "Letenská 525/15, 11800 Praha 1"},
                                                    "seznamRegistraci": {"stavZdrojeRos": "AKTIVNI", "stavZdrojeVr": "NEEXISTUJICI",
                                                                         "stavZdrojeDph": "AKTIVNI"}})})
    s = dd.cz_ares(a, "00006947", cz, _uyu)
    assert s["sonuc"] == "GECERLI" and "Praha" in s["adres"] and "KDV kayıtlı" in s["durum_metni"]
    assert dd.cz_ares(a, "12345678", cz, _uyu)["sonuc"] == "BULUNAMADI"

    pl = Sahte({dd.PL_URL + "/5260250995": _y(body={"result": {"subject": {"name": "ORNEK SP. Z O.O.", "nip": "5260250995",
                                                                           "statusVat": "Czynny", "workingAddress": "WARSZAWA"}}}),
                dd.PL_URL + "/1111111111": _y(body={"result": {"subject": None}})})
    assert dd.pl_wl(a, "5260250995", pl, _uyu, bugun="2027-01-02")["sonuc"] == "GECERLI"
    assert pl.cagri[0][2]["params"] == {"date": "2027-01-02"}
    assert dd.pl_wl(a, "1111111111", pl, _uyu, bugun="2027-01-02")["sonuc"] == "BULUNAMADI"

    fi = Sahte({dd.PRH_URL: _y(body={"totalResults": 1, "companies": [{
        "businessId": {"value": "0112038-9"}, "names": [{"name": "Nokia Oyj", "version": 1, "endDate": None},
                                                        {"name": "Eski Ad", "version": 2, "endDate": "2000-01-01"}],
        "addresses": [{"type": 1, "street": "Karakaari", "buildingNumber": "7", "postCode": "02610",
                       "postOffices": [{"city": "ESPOO"}]}], "tradeRegisterStatus": "1", "endDate": None}]})})
    s = dd.fi_prh(a, "0112038-9", fi, _uyu)
    assert s["sonuc"] == "GECERLI" and s["unvan"] == "Nokia Oyj" and s["adres"] == "Karakaari 7 02610 ESPOO"

    no = Sahte({dd.BRREG_URL + "/923609016": _y(body={"organisasjonsnummer": "923609016", "navn": "EQUINOR ASA", "konkurs": False,
                                                      "underAvvikling": False, "registrertIMvaregisteret": True,
                                                      "forretningsadresse": {"adresse": ["Forusbeen 50"], "postnummer": "4035", "poststed": "STAVANGER"}}),
                dd.BRREG_URL + "/111111111": _y(body={"organisasjonsnummer": "111111111", "navn": "X AS", "konkurs": True}),
                dd.BRREG_URL + "/222222222": _y(status=404)})
    s = dd.no_brreg(a, "923609016", no, _uyu)
    assert s["sonuc"] == "GECERLI" and "KDV kayıtlı" in s["durum_metni"] and s["adres"] == "Forusbeen 50 4035 STAVANGER"
    s = dd.no_brreg(a, "111111111", no, _uyu)
    assert s["sonuc"] == "FAAL_DEGIL" and "iflas" in s["durum_metni"]
    assert dd.no_brreg(a, "222222222", no, _uyu)["sonuc"] == "BULUNAMADI"

    ch = Sahte({dd.UID_URL: _y(metin=UID_YANIT)})
    s = dd.ch_uid(a, "116281710", ch, _uyu)
    assert s["sonuc"] == "GECERLI" and s["unvan"] == "Örnek Salz AG" and s["adres"] == "Bahnhofstrasse 1 8001 Zürich"
    assert "KDV kayıtlı" in s["durum_metni"] and b"116281710" in ch.cagri[0][2]["icerik"]
    bos = Sahte({dd.UID_URL: _y(metin='<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                                      '<GetByUIDResponse xmlns="http://www.uid.admin.ch/xmlns/uid-wse"/></s:Body></s:Envelope>')})
    assert dd.ch_uid(a, "999999999", bos, _uyu)["sonuc"] == "BULUNAMADI"

    lei = "5493001KJTIIGC8Y1R12"
    gl = Sahte({dd.GLEIF_URL + "/" + lei: _y(body={"data": {"attributes": {
        "entity": {"legalName": {"name": "ORNEK GMBH"}, "status": "ACTIVE", "registeredAs": "HRB 1",
                   "legalAddress": {"addressLines": ["Str. 1"], "postalCode": "10115", "city": "Berlin", "country": "DE"}},
        "registration": {"status": "LAPSED"}}}})})
    s = dd.gleif(a, lei, gl, _uyu)
    assert s["sonuc"] == "GECERLI" and "LAPSED" in s["durum_metni"]


def test_anahtarli_kaynaklar():
    a = _ayar(azami_deneme=1, companies_house="ch-anahtar", hmrc_id="id", hmrc_sir="sir")
    ch = Sahte({dd.CH_URL + "/SC123456": _y(body={"company_number": "SC123456", "company_name": "ORNEK LTD",
                                                  "company_status": "dissolved", "date_of_cessation": "2024-05-01",
                                                  "registered_office_address": {"address_line_1": "1 X ST", "postal_code": "G1 1AA"}})})
    s = dd.gb_ch(a, "SC123456", ch, _uyu)
    assert s["sonuc"] == "FAAL_DEGIL" and ch.cagri[0][2]["auth"] == ("ch-anahtar", "")
    hm = Sahte({"https://api.service.hmrc.gov.uk/oauth/token": _y(body={"access_token": "tok", "expires_in": 14400}),
                "https://api.service.hmrc.gov.uk/organisations/vat/check-vat-number/lookup/870521927":
                    _y(body={"target": {"name": "KENT FOODS LTD", "vatNumber": "870521927",
                                        "address": {"line1": "UNIT 2/1", "postcode": "PA3 2RB", "countryCode": "GB"}},
                             "processingDate": "2027-01-02T10:00:00Z"}),
                "https://api.service.hmrc.gov.uk/organisations/vat/check-vat-number/lookup/694296288": _y(status=404)})
    j = dd._HmrcJeton()
    s = dd.gb_hmrc(a, "870521927", hm, _uyu, j)
    assert s["sonuc"] == "GECERLI" and s["unvan"] == "KENT FOODS LTD" and s["resmi_no"] == "GB870521927"
    assert dd.gb_hmrc(a, "694296288", hm, _uyu, j)["sonuc"] == "GECERSIZ"
    assert sum(1 for c in hm.cagri if c[1].endswith("/oauth/token")) == 1  # jeton yeniden kullanılır
    istek = [c for c in hm.cagri if "lookup" in c[1]][0][2]
    assert istek["headers"]["Accept"] == "application/vnd.hmrc.2.0+json" and istek["headers"]["Authorization"] == "Bearer tok"
    assert not dd.Ayar().hazir("GB_HMRC") and not dd.Ayar().hazir("GB_CH") and dd.Ayar().hazir("VIES")


def test_anahtar_dosyalari(tmp_path):
    ch = tmp_path / "ch.key"
    ch.write_text("abc-ch\n", encoding="utf-8")
    hm = tmp_path / "hmrc.key"
    hm.write_text("client_id=cid\nclient_secret=gizli\n", encoding="utf-8")
    for f in (ch, hm):
        f.chmod(0o600)
    a = dd.ayar_oku({"MDORM_DIS_DOGRULAMA_ENABLED": "1", "MDORM_COMPANIES_HOUSE_ANAHTAR_DOSYASI": str(ch),
                     "MDORM_HMRC_ANAHTAR_DOSYASI": str(hm)})
    assert a.etkin and a.hazir("GB_CH") and a.hazir("GB_HMRC")
    assert "gizli" not in repr(a) and "abc-ch" not in repr(a) and "gizli" not in str(a.acik())
    assert dd.ayar_oku({}).etkin is False


def _liste(tmp_path, satirlar):
    y = tmp_path / "liste.csv"
    y.write_text("firma;kart_kodu;unvan;ulke;numara\n" + "".join(";".join(r) + "\n" for r in satirlar), encoding="utf-8")
    return dd.liste_oku(y)


def test_tara_yazar_tekrar_sormaz_ve_karta_baglar(client, tmp_path):
    u = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/"
    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, vkn)  # kart kodu K1
        firma = session.execute(text("SELECT firma_no FROM aktarim_satir WHERE party_id = :p"), {"p": pid}).scalar()
        liste = _liste(tmp_path, [
            (firma, "K1", "Halo Industry Spa", "İTALYA", "IT02678490307"),
            ("748", "120.07.0703", "AB KAUNO GRUDAI", "LİTVANYA", "LT1234567890"),
            ("748", "120.07.0760", "Brenntag Nordic A/S", "DANİMARKA", "DK12345678"),
            ("748", "120.08.0001", "ORNEK OOO", "RUSYA", "7707083893"),
            ("748", "120.09.0101", "MCCANN CHEMICALS LTD", "İNGİLTERE", "694296288"),
        ])
        assert [s["ulke"] for s in liste] == ["IT", "LT", "DK", "RU", "GB"]
        t = Sahte({u + "IT/": _y(body={"isValid": True, "name": "HALO INDUSTRY SPA", "address": "UDINE"}),
                   u + "LT/": _y(body={"isValid": False, "userError": "INVALID"}),
                   u + "DK/": _y(body={"isValid": False, "userError": "MS_UNAVAILABLE"})})
        kuru = dd.tara(session, KOMUT, NOW, liste, kuru=True, ayar=_ayar(azami_deneme=1), tasima=t)
        assert kuru["plan"] == {"VIES": 3} and kuru["otomatik_kaynak_yok"] == 1 and kuru["anahtar_yok"] == 1 and not t.cagri
        assert dd.tara(session, KOMUT, NOW, liste, ayar=dd.Ayar(etkin=False), tasima=t)["durum"] == "KAPALI"
        sonuc = dd.tara(session, KOMUT, NOW, liste, ayar=_ayar(azami_deneme=1), tasima=t, uyu=_uyu)
        assert sonuc["sonuc"] == {"VIES": {"GECERLI": 1, "GECERSIZ": 1, "SERVIS_YOK": 1}}
        r = session.execute(text("SELECT sonuc, unvan, unvan_benzerlik, party_id, kart_kodu FROM dis_dogrulama WHERE ulke = 'IT'")).one()
        assert r.sonuc == "GECERLI" and r.party_id == pid and r.kart_kodu == "K1" and float(r.unvan_benzerlik) == 100.0
        # Kart değişmez: altın kayıt unvanı aynı, yeni kimlik yazılmadı.
        assert session.execute(text("SELECT count(*) FROM party_identifier WHERE party_id = :p"), {"p": pid}).scalar() == 1
        # Başarılı sorgu 30 gün içinde tekrar sorulmaz; servis cevap vermediyse yeniden sorulur.
        ikinci = dd.tara(session, KOMUT, NOW, liste, kuru=True, ayar=_ayar())
        assert ikinci["yakinda_sorulmus"] == 2 and ikinci["plan"] == {"VIES": 1}
        assert len(dd.yenile_listesi(session)) == 3
        o = dd.ozet(session)
        assert o["kaynak"]["VIES"] == {"GECERLI": 1, "GECERSIZ": 1, "SERVIS_YOK": 1} and o["ulke"]["IT"] == 1
        assert dd.kart_bilgisi(session, pid)[0]["kaynak"] == "VIES"
        assert session.execute(text("SELECT count(*) FROM audit_log WHERE action = 'DIS_DOGRULAMA'")).scalar() == 1


def test_acik_veri_dosyasi(client, tmp_path):
    sicil = tmp_path / "edr.csv"
    sicil.write_text("EDRPOU;NAME;STAN\n00012345;ТОВ ПРИКЛАД;зареєстровано\n00054321;ТОВ ІНШЕ;припинено\n", encoding="utf-8")
    liste = _liste(tmp_path, [("748", "120.08.1", "PRIKLAD LLC", "UKRAYNA", "12345"),
                              ("748", "120.08.2", "INSHE LLC", "UKRAYNA", "54321"),
                              ("748", "120.08.3", "YOK LLC", "UKRAYNA", "77777"),
                              ("748", "120.07.9", "ORNEK GMBH", "ALMANYA", "DE123")])
    with client.app.state.session_factory() as session:
        k = dd.acik_veri(session, KOMUT, NOW, ulke="UA", dosya=sicil, satirlar=liste, no_sutun="EDRPOU", ad_sutun="NAME",
                         durum_sutun="STAN", faal_degerleri=["зареєстровано"], kuru=True)
        assert k == {"durum": "KURU", "ulke": "UA", "dosya_satiri": 2, "aranan": 3, "GECERLI": 1, "FAAL_DEGIL": 1, "BULUNAMADI": 1}
        assert session.execute(text("SELECT count(*) FROM dis_dogrulama")).scalar() == 0
        dd.acik_veri(session, KOMUT, NOW, ulke="UA", dosya=sicil, satirlar=liste, no_sutun="EDRPOU", ad_sutun="NAME",
                     durum_sutun="STAN", faal_degerleri=["зареєстровано"], kaynak_adi="EDR 2027-01-01")
        rows = dict(session.execute(text("SELECT kart_kodu, sonuc FROM dis_dogrulama WHERE kaynak = 'ACIK_VERI'")).all())
        assert rows == {"120.08.1": "GECERLI", "120.08.2": "FAAL_DEGIL", "120.08.3": "BULUNAMADI"}


def test_ekran_ve_kart(client, tmp_path):
    from tests.test_kapsam_054 import _login, _user

    u = "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/"
    vkn = sentetik_vkn()
    with client.app.state.session_factory() as session:
        pid = _ortak(session, tmp_path, vkn)
        firma = session.execute(text("SELECT firma_no FROM aktarim_satir WHERE party_id = :p"), {"p": pid}).scalar()
        liste = _liste(tmp_path, [(firma, "K1", "ÖRNEK NAKLİYE A.Ş.", "IT", "IT02678490307"),
                                  ("748", "120.07.0703", "AB KAUNO GRUDAI", "LT", "LT1234567890")])
        t = Sahte({u + "IT/": _y(body={"isValid": True, "name": "ORNEK NAKLIYE AS", "address": "UDINE"}),
                   u + "LT/": _y(body={"isValid": False, "userError": "INVALID"})})
        dd.tara(session, KOMUT, NOW, liste, ayar=_ayar(azami_deneme=1), tasima=t, uyu=_uyu)
    _user(client, "dd.anaveri", "onaylayici", "tum", "tum")
    _login(client, "dd.anaveri")
    r = client.get("/dis-dogrulama")
    assert r.status_code == 200 and "120.07.0703" in r.text and "Numara geçersiz" in r.text and f"/partiler/{pid}" in r.text
    assert "120.07.0703" not in client.get("/dis-dogrulama?sonuc=GECERLI").text
    assert "120.07.0703" in client.get("/dis-dogrulama?ulke=LT&kaynak=VIES&q=KAUNO").text
    assert client.get("/dis-dogrulama?ulke=<x>&sonuc=<y>&kaynak=z").status_code == 200
    kart = client.get(f"/partiler/{pid}")
    assert "Yabancı sicil ve KDV doğrulaması" in kart.text and "ORNEK NAKLIYE AS" in kart.text
    _user(client, "dd.kapsamli", "onaylayici", "01", "701")
    _login(client, "dd.kapsamli")
    assert client.get("/dis-dogrulama").status_code == 403
