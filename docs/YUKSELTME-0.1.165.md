# MDORM 0.1.165.dev0 yükseltme notu

DEV içindir. Göç yok (baş `0079_sicil_kart` kalır); yalnız kod değişir. 0.1.164 kurulu olmalıdır.

1. Süren geçiş ya da karar işlemi olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
3. Kararlar ekrandan verilir (`/aktarim/uretim/karar`). 14.12 ölçümü: karar bekleyen 707'de 1.000, 718'de 77, 702'de 20, 701'de 14 satır (hepsi kod çakışması olmayabilir).

Geri dönüş: başlatıcıyı önceki klasöre çevir. Verilmiş kararlar geri alınmaz.
