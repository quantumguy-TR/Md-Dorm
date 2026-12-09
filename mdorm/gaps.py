"""Eksik ekler ve uydurulmayan parametre konuları. Kimlik üretilmez."""

from __future__ import annotations

ANNEXES = (
    {
        "kod": "A-12",
        "girdi": "Ana Veri Yapısı v2 (13 alan)",
        "durum": "VAR",
        "etki": "13 alan kartı ve belgedeki alt satırlar içe aktarıldı. Tip, zorunluluk ve doğrulama belgede yok. Yeni öznitelik dört gözle yayınlanır; mevcut tablolara sütun eklenmez.",
    },
    {
        "kod": "A-12",
        "girdi": "41 Uçtan Uca ERP Konsepti ve 41a kural kataloğu (R1–R10 adları, 30 olay, 74 KCI)",
        "durum": "KISMI",
        "etki": "R1–R10 adları ve 30 olay içe aktarıldı. Belgede tekil veya aralıkla yazılan KCI kimlikleri alındı. Yazılmayan kimlikler belgede yok; uydurulmadı. PRM, eşik, VKN, pozisyon ve ödeme matrisi eklenmedi.",
    },
    {
        "kod": "A-12",
        "girdi": "D8 Veri Yönetişimi Çerçevesi v0.6 (26 karar tablosu adayı)",
        "durum": "YOK",
        "etki": "Karar tablosu kimlikleri içe aktarılmadı.",
    },
    {
        "kod": "A-12",
        "girdi": "Finans Parametre Kataloğu V1.1 (PRM-*), BRM-18 ve EWC-18 tam metin",
        "durum": "YOK",
        "etki": "Belgede kodu yazan PRM-MDM-02, PRM-PAY-04 ve PRM-MDM-04 değer almadı. Kodları yazılmayan eşiklere kimlik verilmedi.",
    },
    {
        "kod": "A-12",
        "girdi": "12b JVO Kayıt Şablonu ve JVO Logo Eşleme",
        "durum": "YOK",
        "etki": "Organizasyon yüklemesi yapılmadı.",
    },
    {
        "kod": "A-12",
        "girdi": "40a gereksinim matrisi, 40b BPMN, 45a ve 45b",
        "durum": "YOK",
        "etki": "86 madde için kabul iddiası yoktur. Yalnız bu pakette davranışı yazılan işler test edilir.",
    },
    {
        "kod": "A-12",
        "girdi": "42c CLM taksonomisi ve anonimleştirilmiş sözleşme kütüğü",
        "durum": "YOK",
        "etki": "Sözleşme kartı ve 1.844 taslağın göçü yapılmadı.",
    },
    {
        "kod": "A-12",
        "girdi": "59b Logo LDDS veri sözlüğü",
        "durum": "YOK",
        "etki": "Logo okuma sütunları doğrulanmadı. Canlı Logo bağlantısı yok.",
    },
    {
        "kod": "A-12",
        "girdi": "67b tuz kodlama anahtarı temizlik listesi",
        "durum": "YOK",
        "etki": "SKU ve tuz kodu açılımı yapılmadı.",
    },
)

UNNAMED_TOPICS = (
    {
        "konu": "Kalite ağırlıkları ve yeşil/sarı eşikleri",
        "neden": "§4.4 sayıları parametre der ve katalog ekte yoktur. Değer ve PRM kodu uydurulmadı.",
    },
    {
        "konu": "Mükerrer eşlemede otomatik öneri ve inceleme eşikleri",
        "neden": "İki eşik parametredir ve PoC-1 ölçümü yoktur. Kod uydurulmadı.",
    },
    {
        "konu": "Kural ailesi kesinti politikası (YK-09, A-05)",
        "neden": "Aile politikası kararı yoktur. İstemci kesintide TEMİZ veya engel varsaymaz.",
    },
    {
        "konu": "Gölge/uyarı ölçüm penceresi ve yanlış engel eşiği (YK-10, A-06)",
        "neden": "Kip yükseltme kapalıdır. Yeni kural yalnız GÖLGE yayınlanabilir.",
    },
    {
        "konu": "Grup tüzel kişilik VKN listesi",
        "neden": "Yedi tüzel kişiliğin VKN değerleri belgede yoktur. grup_ici hesaplanmaz.",
    },
    {
        "konu": "KEO yeniden deneme ve yoklama süreleri",
        "neden": "§7.2 sayıları parametre der. Canlı kuyruk kapalı olduğu için değer yüklenmedi.",
    },
    {
        "konu": "Sözleşme yetkilisi pozisyon listesi",
        "neden": "Altı kişi pozisyon koduyla verilmedi. SOZLESME_YETKILI kural yayınlanamaz.",
    },
    {
        "konu": "Onay zinciri tutar eşikleri (A-13)",
        "neden": "Muhasebe teyidi bekleyen eşikler karar tablosuna bağlanmadı.",
    },
    {
        "konu": "ERP ödeme yetki matrisi (BRM18-005/008/017)",
        "neden": "Matris ekte yoktur. Gece çakışma taraması çalışmaz ve geçti denmez.",
    },
)
