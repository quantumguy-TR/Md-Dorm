# MDORM 0.1.166.dev0 yükseltme notu

DEV içindir. Göç: `0079_sicil_kart` → `0080_finans_aktarim` (yalnız CHECK kısıtları).

1. Süren üretim geçişi olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. `alembic upgrade head`, ardından `deploy/sql/02_grant_app.sql`.
3. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
4. Doğrula: aktarim_kod ve aktarim_parti sayıları değişmedi; `/anaveri/1` açılıyor.

Geri dönüş: uygulamayı durdur, `alembic downgrade 0079_sicil_kart` (finans ara tablo satırları silinir), başlatıcıyı önceki klasöre çevir.
