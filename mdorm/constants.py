"""Tasarım paketinde adı geçen kapalı listeler. Eksik katalog genişletilmez."""

EVENTS = (
    "fatura",
    "odeme",
    "siparis",
    "sevkiyat",
    "hakedis",
    "teslim_kabul",
    "fiyat_guncelleme",
    "fesih",
    "sozlesme_kaydi",
    "varlik_kaydi",
    "termin",
    "belge",
    "takvim",
    "diger",
)

OUTCOMES = (
    "KESIN_ENGEL",
    "UST_YETKI",
    "YENIDEN_ONAY",
    "ISTISNA_RAPORU",
    "UYARI",
    "KONTROL",
    "TEMIZ",
    "BILGI_EKSIK",
)

SEVERITY = {name: score for score, name in enumerate(reversed(OUTCOMES[:-1]), start=1)}
# TEMIZ=1 ... KESIN_ENGEL=7. BILGI_EKSIK ayrı ele alınır.

LAYER_RANK = {"SOZLESME": 3, "IS_KOLU": 2, "GRUP": 1}

SOURCE_TYPES = ("POLITIKA", "SOZLESME", "MEVZUAT", "YONETISIM_KARARI", "KKDM_ONERISI")

NEXUS_SURUM = "1.15.1"
NEXUS_DIKEYLER = ("kimya", "otomotiv", "arac_muayene", "akaryakit", "enerji", "tarim", "mermer")
FORCE_NEDEN_AZAMI = 500
KKDM_AZAMI = 200
CORRELATION_AZAMI = 200

PARTY_STATUSES = ("TASLAK", "ONAY_BEKLIYOR", "AKTIF", "BLOKE", "PASIF", "ARSIV")

FORBIDDEN_BANK_CHANNELS = frozenset({"EPOSTA", "TELEFON", "SOZLU"})

BUSINESS_READ_ROLES = frozenset(
    {"VERI_SORUMLUSU", "ANA_VERI_BIRIMI", "KURAL_SAHIBI", "BAGIMSIZ_GOZDEN_GECIREN", "IC_DENETIM", "SVC_NEXUS", "KVKK_SORUMLUSU"}
)
SENSITIVE_ROLES = frozenset({"VERI_SORUMLUSU", "ANA_VERI_BIRIMI", "IC_DENETIM", "KVKK_SORUMLUSU"})
DECIDE_ROLES = frozenset({"VERI_SORUMLUSU", "ANA_VERI_BIRIMI", "KURAL_SAHIBI", "BAGIMSIZ_GOZDEN_GECIREN", "SVC_NEXUS"})
