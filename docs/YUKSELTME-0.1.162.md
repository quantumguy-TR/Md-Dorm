# MDORM 0.1.162.dev0 yükseltme notu

DEV içindir. Göç yok (baş `0078_recete_teyit` kalır); yalnız kod değişir.

1. Süren üretim geçişi olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
3. Reçete tamamlama ekrandan yapılır (`/aktarim/uretim`, önce "Önce say"). 14.12 ölçümü: 702'de 486 reçete, 553 eklenecek satır.

Geri dönüş: başlatıcıyı önceki klasöre çevir. Açılmış reçete sürümleri geri alınmaz (asıl kayıtta silme yok).
