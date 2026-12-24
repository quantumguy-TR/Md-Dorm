# MDORM 0.1.175.dev0 değişiklikleri

Ana veri > Üretim ekranına ürün teknik bilgisi eklendi. İlk veri Klor-Alkali'nin dört ürünüdür (Logo 702: K01-2.01.02 hidroklorik asit, K01-1.01.01 sıvı kostik, K01-2.01.04 Tip-1 ve K01-2.01.03 Tip-2 sodyum hipoklorit). Kaynak: Klor Alkali ekibinin 18, 22 ve 24 Aralık 2026 e-postaları; teknik bilgi formları FRM-93..96 (rev 00, 22.12.2026) ve güvenlik bilgi formları GBF-4506, 4508, 4509, 4510.

- Göç 0083: `urun_teknik` (firma + Logo ürün kodu + anahtar + sürüm; tür URUN, KIMLIK, TEHLIKE, SPEK, BELGE, KURAL; durum TASLAK / ONAYLI / KALDIRILDI). Satırlar değiştirilmez ve silinmez; yeni hâl yeni sürümdür.
- `mdorm/data/urun_teknik.json`: 52 satır. Kimyasal kimlik (CAS, EC, geçici kimyasal kayıt no, tehlike ifadeleri), taşıma tehlikesi (UN, sınıf 8, ambalaj grubu II), spesifikasyon (alt/üst sınır, birim, ağırlıkça ya da hacimce esas, yöntem), belge bağı (belge no, revizyon, tarih, dosya adı), kural önerileri. Tip-1 geçerlilik başlangıcı 01.01.2027.
- `mdorm urun-teknik tohumla [--kuru]`.
- Ekran: `/anaveri/12` altında bağlantı ve ürün sayısı; `/urun-teknik` ürün başına bölümler ve asıl ürün kaydı bağı (varsa durumu ve yazılmış tehlikeler).
- Sınır: `product_hazard` ve `product_category` tablolarına yazılmaz. O yollar onaylı ürün kaydı, teyitli HAZARD_CLASS kataloğu ve seviye 4 kategori ister; bunlar ayrı karardır. Kural önerileri kural motorunda çalışmaz. Belge dosyalarının kendisi MDORM'a yüklenmez, yalnız adı ve revizyonu tutulur.
