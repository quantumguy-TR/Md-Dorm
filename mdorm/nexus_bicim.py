"""Resmi Nexus biçim 1.0 ve 1.1 sütun listesi. Veri içermez.

Döviz, ödeme planı, hesap planı, proje, satış elemanı ve hizmet eşlenir,
model yoksaydır; alan uydurulmaz.
"""

from __future__ import annotations

# 09.12.2026 kararı: hizmet, hesap_plani, doviz, odeme_plani ve proje ara tabloya yazılır.
# satis_elemani yazılmaz (kişi verisi; ana kayıt değil). envanter.csv Nexus raporudur, yazılmaz.
ATAMASIZ = frozenset({"satis_elemani"})
YAZILMAYAN_DOSYA = frozenset({"envanter.csv"})
INCELEME = frozenset({
    "malzeme", "hizmet", "hesap_plani", "masraf_merkezi", "proje", "banka",
    "odeme_plani", "birim_seti", "marka", "doviz",
})
ALANLAR = (
    "malzeme", "hizmet", "hesap_plani", "masraf_merkezi", "proje", "banka", "banka_hesabi",
    "kasa", "odeme_plani", "birim_seti", "ozel_kod", "marka", "sabit_kiymet", "recete",
    "satis_elemani", "isyeri", "bolum", "fabrika", "ambar", "doviz",
)
NEDEN = (
    "ayni_ad_farkli_kimlik", "ayni_ad_kimliksiz_kart", "ayni_kimlik_farkli_unvan",
    "ayni_iban_farkli_taraf", "benzer_unvan", "ayni_kod_farkli_ad", "ayni_ad_farkli_kod",
    "benzer_ad", "ayni_uretici_kodu", "ayni_barkod",
)
PARTY_NEDEN = (
    "ayni_ad_farkli_kimlik", "ayni_ad_kimliksiz_kart", "ayni_kimlik_farkli_unvan",
    "ayni_iban_farkli_taraf", "benzer_unvan",
)
ALAN_NEDEN = ("ayni_kod_farkli_ad", "ayni_ad_farkli_kod", "benzer_ad", "ayni_uretici_kodu", "ayni_barkod")
KALITE = (
    "KIMLIK_DENETIM", "KIMLIK_YOK", "IBAN_DENETIM", "HESAP_YOK", "HESAP_SINIFI_FARKLI",
    "HESAP_PASIF", "BAGLANTISIZ_BAKIYELI",
)
HESAP_DURUM = ("AYNA", "AYNI_SINIF", "FARKLI_SINIF", "HESAP_YOK", "BAGLANTI_YOK", "KOD_YAZILMADI")
ADAY = (
    "aday_anahtari", "kod", "ad", "kayit_sayisi", "firma_sayisi", "firmalar", "kodlar", "hepsi_pasif", "ikincil_kod",
)
INCELEME_KOLON = (
    "neden_kodu", "neden", "deger", "deger_2", "benzerlik", "farkli_sayisi", "kayit_sayisi", "firmalar", "ornekler", "kod_bolum_sayisi",
)
KAYIT = ("aday_anahtari", "firma_no", "logo_logicalref", "kod", "ad", "status", "ikincil_kod")
KAYIT_EK = {
    "malzeme": ("cardtype", "stgrpcode", "specode", "unitsetref", "gtipcode", "vat", "markref"),
    "hizmet": ("cardtype", "specode", "vat"),
    "hesap_plani": ("subaccounts",),
    "masraf_merkezi": ("specode",),
    "proje": ("specode",),
    "banka": ("branch", "branchno", "city"),
    "banka_hesabi": ("cardtype", "currency", "bankref", "iban_gecerli"),
    "kasa": ("branch", "ccurrency"),
    "birim_seti": ("cardtype",),
    "ozel_kod": ("codetype", "specodetype"),
    "sabit_kiymet": ("crdref", "datein", "dateactive", "deprtype", "deprrate", "deprdur", "centerref", "projectref", "branch", "department", "quantity", "specode", "regtypcod"),
    "recete": ("bomtype", "mainprodref", "validrevref", "approved", "specode", "routingref"),
    "isyeri": ("city", "country"),
    "fabrika": ("divisnr",),
    "ambar": ("divisnr", "factnr"),
    "doviz": ("curtype",),
}
PARTY_ADAY = (
    "aday_anahtari", "party_type", "title_raw", "title_norm", "country", "grup_ici", "id_type", "id_value",
    "kimlik_gecerli", "roller", "kart_sayisi", "firma_sayisi", "firmalar", "ana_kart", "status_onerisi",
    "kume_nedeni", "bakiyeli", "son_hareket", "il", "vergi_dairesi", "kimlik_guveni", "tasima_dalgasi",
)
PARTY_ORTAK = ("id_value", "farkli_ad_sayisi", "kart_sayisi", "firma_sayisi", "firmalar", "kimlik_gecerli", "ornek_adlar")
PARTY_LINK = (
    "aday_anahtari", "firma_no", "logo_logicalref", "logo_clcard_code", "title_raw", "status", "ana_kart",
    "gercek_kisi", "grup_ici", "rol", "son_hareket", "hareket", "bakiyeli", "efatura",
)
PARTY_INCELEME = (
    "neden_kodu", "neden", "skor", "aday_a", "unvan_a", "ana_kart_a", "kart_a", "aday_b", "unvan_b", "ana_kart_b", "kart_b",
)
PARTY_KALITE = ("sorun_kodu", "sorun", "firma_no", "logo_clcard_code", "logo_logicalref", "unvan")
PARTY_HESAP = (
    "aday_anahtari", "firma_no", "logo_logicalref", "logo_clcard_code", "gercek_kisi", "kart_status", "bakiyeli",
    "hesap_logicalref", "hesap_kodu", "hesap_adi", "hesap_status", "kart_sinifi", "hesap_sinifi", "durum", "karta_ozel_hesap",
)
RECETE_SATIR = (
    "firma_no", "logo_logicalref", "recete_logicalref", "revizyon_logicalref", "gecerli_revizyon", "satir_no",
    "satir_tipi", "malzeme_logicalref", "malzeme_bulundu",
)
LOGO = ("firma_no", "tablo", "logicalref", "kod", "entity_type", "aday_anahtari")
ENVANTER = ("firma_no", "tablo", "satir", "okunan_alan", "elle_alinmis_yedek")
TUR = {
    "kayit_sayisi": "tamsayi", "firma_sayisi": "tamsayi", "kart_sayisi": "tamsayi", "farkli_ad_sayisi": "tamsayi",
    "farkli_sayisi": "tamsayi", "logo_logicalref": "tamsayi", "logicalref": "tamsayi", "kart_a": "tamsayi",
    "kart_b": "tamsayi", "hareket": "tamsayi", "hesap_logicalref": "tamsayi", "recete_logicalref": "tamsayi",
    "revizyon_logicalref": "tamsayi", "satir_no": "tamsayi", "satir_tipi": "tamsayi", "malzeme_logicalref": "tamsayi",
    "cardtype": "tamsayi", "unitsetref": "tamsayi", "markref": "tamsayi", "currency": "tamsayi", "bankref": "tamsayi",
    "ccurrency": "tamsayi", "codetype": "tamsayi", "specodetype": "tamsayi", "crdref": "tamsayi", "deprtype": "tamsayi",
    "centerref": "tamsayi", "projectref": "tamsayi", "department": "tamsayi", "bomtype": "tamsayi",
    "mainprodref": "tamsayi", "validrevref": "tamsayi", "approved": "tamsayi", "routingref": "tamsayi",
    "divisnr": "tamsayi", "factnr": "tamsayi", "curtype": "tamsayi", "subaccounts": "tamsayi", "satir": "tamsayi",
    "karta_ozel_kayit": "tamsayi", "kod_bolum_sayisi": "tamsayi",
    "benzerlik": "ondalik", "skor": "ondalik", "vat": "ondalik", "deprrate": "ondalik", "deprdur": "ondalik", "quantity": "ondalik",
    "grup_ici": "mantik", "kimlik_gecerli": "mantik", "bakiyeli": "mantik", "hepsi_pasif": "mantik", "ana_kart": "mantik",
    "gercek_kisi": "mantik", "efatura": "mantik", "gecerli_revizyon": "mantik", "malzeme_bulundu": "mantik",
    "iban_gecerli": "mantik", "elle_alinmis_yedek": "mantik", "karta_ozel_hesap": "mantik", "karta_ozel": "mantik",
    "ana_urun_satiri": "mantik",
    "son_hareket": "tarih", "datein": "tarih", "dateactive": "tarih",
    "roller": "liste", "firmalar": "liste", "kodlar": "liste", "ornekler": "liste", "ornek_adlar": "liste",
}
EK_11 = {
    "hesap_plani_aday.csv": ("karta_ozel_kayit",),
    "hesap_plani_kayit.csv": ("karta_ozel",),
    "hesap_plani_inceleme_adaylari.csv": ("karta_ozel",),
    "recete_satir.csv": ("ana_urun_satiri",),
}


def dosya_adlari() -> tuple[str, ...]:
    adlar = [
        "party_aday.csv", "party_ortak_numaralar.csv", "party_company_link.csv", "party_inceleme_adaylari.csv",
        "party_kalite_sorunlari.csv", "party_hesap_baglantisi.csv", "recete_satir.csv", "logo_xref.csv", "envanter.csv",
    ]
    for alan in ALANLAR:
        adlar.append(f"{alan}_aday.csv")
        if alan in INCELEME:
            adlar.append(f"{alan}_inceleme_adaylari.csv")
        adlar.append(f"{alan}_kayit.csv")
    if len(adlar) != 59:
        raise RuntimeError(str(len(adlar)))
    return tuple(adlar)


def kolon_adlari(dosya: str, surum: str = "1.1") -> tuple[str, ...]:
    ozel = {
        "party_aday.csv": PARTY_ADAY,
        "party_ortak_numaralar.csv": PARTY_ORTAK,
        "party_company_link.csv": PARTY_LINK,
        "party_inceleme_adaylari.csv": PARTY_INCELEME,
        "party_kalite_sorunlari.csv": PARTY_KALITE,
        "party_hesap_baglantisi.csv": PARTY_HESAP,
        "recete_satir.csv": RECETE_SATIR,
        "logo_xref.csv": LOGO,
        "envanter.csv": ENVANTER,
    }
    if dosya in ozel:
        kolon = ozel[dosya]
    else:
        alan = dosya[: -len(".csv")]
        if alan.endswith("_aday"):
            kolon = ADAY
        elif alan.endswith("_inceleme_adaylari"):
            kolon = INCELEME_KOLON
        elif alan.endswith("_kayit"):
            kok = alan[: -len("_kayit")]
            kolon = KAYIT + KAYIT_EK.get(kok, ())
        else:
            raise KeyError(dosya)
    if surum != "1.0":
        kolon = kolon + EK_11.get(dosya, ())
    return kolon


def bicim(surum: str = "1.1") -> dict:
    return {
        "bicim_surumu": "1.0" if surum == "1.0" else "1.1",
        "uretici": "Nexus 1.48.0" if surum == "1.0" else "Nexus 1.48.1",
        "dosyalar": {ad: {"kolonlar": [{"ad": kolon, "tur": TUR.get(kolon, "metin")} for kolon in kolon_adlari(ad, surum)]} for ad in dosya_adlari()},
    }


def _b(hedef: str, rol: str, **ek) -> dict:
    govde = {"hedef": hedef, "rol": rol}
    govde.update(ek)
    return govde


def _rol(dosya: str, kolon: str) -> dict:
    if kolon in {"aday_anahtari"}:
        return _b("aday_ref", "belirtec", alan="aday_ref")
    if kolon == "aday_a":
        return _b("aday_ref_a", "belirtec", alan="aday_ref")
    if kolon == "aday_b":
        return _b("aday_ref_b", "belirtec", alan="aday_ref")
    if kolon == "id_value":
        return _b("vkn", "belirtec", alan="vkn")
    if kolon in {"title_raw", "title_norm", "unvan", "unvan_a", "unvan_b"}:
        return _b(kolon, "belirtec", alan="unvan")
    if kolon == "ornek_adlar":
        return _b(kolon, "belirtec", alan="unvan")
    if kolon == "neden_kodu":
        return _b("neden_kodu", "enum", degerler=list(NEDEN))
    if kolon == "neden":
        return _b("neden", "metin")
    if kolon == "sorun_kodu":
        return _b("sorun_kodu", "enum", degerler=list(KALITE))
    if kolon == "sorun":
        return _b("sorun", "metin")
    if kolon in {"deger", "deger_2", "ad", "hesap_adi", "il", "city", "country", "vergi_dairesi", "ornekler"}:
        return _b(kolon, "metin")
    if kolon in {"kod", "ikincil_kod", "hesap_kodu", "logo_clcard_code", "ana_kart", "specode", "stgrpcode", "gtipcode", "regtypcod", "branch", "branchno", "kart_sinifi", "hesap_sinifi"} and kolon != "ana_kart":
        return _b(kolon, "kod")
    if kolon == "ana_kart" and dosya == "party_aday.csv":
        return _b("ana_kart_kod", "kod")
    if kolon in {"party_type"}:
        return _b(kolon, "enum", degerler=["GERCEK", "TUZEL", "BELIRSIZ"])
    if kolon in {"status", "status_onerisi", "kart_status", "hesap_status"}:
        return _b(kolon, "enum", degerler=["AKTIF", "PASIF"])
    if kolon == "kume_nedeni":
        return _b(kolon, "enum", degerler=["kimlik", "unvan", "tekil", "ortak_numara"])
    if kolon == "kimlik_guveni":
        return _b(kolon, "enum", degerler=["YUKSEK", "INCELE", "DUSUK"])
    if kolon == "tasima_dalgasi":
        return _b(kolon, "enum", degerler=["CANLI", "DURGUN", "ARSIV"])
    if kolon == "durum":
        return _b(kolon, "enum", degerler=list(HESAP_DURUM))
    if kolon == "id_type":
        return _b(kolon, "enum", degerler=["VKN"])
    if kolon == "rol":
        return _b(kolon, "enum", degerler=["musteri", "satici", "ikisi", "diger"])  # diger: rolü atanmamış aday; rolü Ana Veri Birimi verir
    if kolon == "entity_type":
        return _b(kolon, "metin")
    if kolon == "tablo":
        return _b(kolon, "metin")
    if kolon == "okunan_alan":
        return _b(kolon, "metin")
    tur = TUR.get(kolon, "metin")
    if tur == "liste":
        ayrac = "|" if kolon == "roller" else ","
        return _b(kolon, "liste", ayrac=ayrac)
    if tur == "metin":
        return _b(kolon, "metin")
    return _b(kolon, tur)


def _model(dosya: str) -> str:
    alan = dosya.split("_")[0]
    if dosya.startswith("party_"):
        alan = ""
    if dosya in YAZILMAYAN_DOSYA or any(dosya.startswith(f"{ad}_") for ad in ATAMASIZ):
        return "yoksay"
    if "inceleme" in dosya:
        return "inceleme"
    if dosya == "party_kalite_sorunlari.csv":
        return "kalite"
    if dosya.endswith("_aday.csv") or dosya == "party_aday.csv":
        return "aday"
    return "kayit"


def _anahtar(dosya: str) -> list[str]:
    if dosya == "party_aday.csv" or dosya.endswith("_aday.csv"):
        return ["aday_ref"]
    if dosya == "party_ortak_numaralar.csv":
        return ["vkn"]
    if dosya == "party_kalite_sorunlari.csv":
        return ["sorun_kodu", "firma_no", "logo_logicalref"]
    if dosya == "envanter.csv":
        return ["firma_no", "tablo"]
    if dosya == "logo_xref.csv":
        return ["firma_no", "tablo", "logicalref"]
    if "inceleme" in dosya:
        return ["neden_kodu"]
    return ["firma_no", "logo_logicalref"]


def esleme() -> dict:
    dosyalar = {}
    for ad in dosya_adlari():
        dosyalar[ad] = {
            "tur": ad[: -len(".csv")],
            "ayirac": ";",
            "model": _model(ad),
            "opsiyonel": True,
            "anahtar": _anahtar(ad),
            "kolonlar": {kolon: _rol(ad, kolon) for kolon in kolon_adlari(ad, "1.1")},
        }
    return {"bicim_surumu": ["1.0", "1.1"], "dosyalar": dosyalar}
