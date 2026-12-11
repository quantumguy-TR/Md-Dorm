# MDORM 0.1.152.dev0 yükseltme notu

DEV içindir. 0.1.151'den bir göç vardır: 0072 (yalnız bir tetikleyici işlevi değişir; tablo ve veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Süren terfi isteği olmadığını doğrula. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat; sağlık `hazir` dönmeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir, `alembic downgrade 0071_aktarim_kod`.
