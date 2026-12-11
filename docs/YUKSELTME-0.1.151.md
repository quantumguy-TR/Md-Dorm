# MDORM 0.1.151.dev0 yükseltme notu

DEV içindir. 0.1.150'den bir göç vardır: 0071 (bir yeni tablo, `aktarim_parti` tablosuna bir sütun; var olan veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat; sağlık `hazir` dönmeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir, `alembic downgrade 0070_aktarim`. Geri dönüş yüklenmiş kod listesi satırlarını siler.
