# MDORM 0.1.178.dev0 değişiklikleri (30.12.2026)

Kullanıcı isteği: "Sonuçları görelim, fraud.com'dan çektiğimiz kayıtları da bizim MD-DORM'da ilgili kayıtlarımızla ilişkili olarak tutalım."

KYB Radar kayıtları 0.1.176'dan beri `party_sicil` tablosunda (kaynak `KYB_RADAR_ARAMA`) iş ortağı kartına `party_id` ile bağlı tutuluyor. Bayraklar `party_sicil_serh` tablosunda, ham arama satırı `ham` sütununda duruyor. Bu sürüm bu kayıtları ekranda gösteriyor. Veri modeli değişmedi, göç yok.

- Yeni ekran **/risk/kyb** ("KYB Radar sonuçları"). Risk ekranındaki "tüm sonuçlar" bağlantısından açılır. Ekranda şunlar var:
  - Özet sayılar: sorgulanan, eşleşen, bulunamadı, bayraklı, aktif dışı ve son sorgu.
  - fraud.com risk bandı dağılımı, süren bayraklar, MD-DORM kural önerisi ve karar verilen kart sayısı.
  - Süzgeçler: bant, bayrak, durum, öneri ve arama (kod, unvan ya da MERSİS no).
  - 100'lük sayfalar. Her satır iş ortağı kartına ve risk kaydına bağlanır.
  - Kapsam süzgeci uygulanır, gerçek kişi unvanı maskelenir. Ekran yalnız risk ekranını görenlere açıktır.
- İş ortağı sayfasına **KYB Radar (fraud.com)** kutusu eklendi. Kutuda risk bandı ve puanı, süren bayraklar, MERSİS no, durum, son ilan tarihi ve son arama zamanı görünür.
- `mdorm.kyb.ekran()` ve `mdorm.kyb.kart_bilgisi()` eklendi.
- Testler: `tests/test_kyb.py::test_kyb_ekrani_ve_kart` eklendi. `tests/test_kapsam_056.py` izin listesine `GET /risk/kyb` eklendi.
