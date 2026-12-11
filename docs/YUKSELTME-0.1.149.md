# MDORM 0.1.149.dev0 yükseltme notu

DEV içindir. 0.1.148'den bir göç vardır: 0069 (iki veritabanı işlevini yeniden tanımlar; tablo ve veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat. `/v1/health` sürümü `0.1.149.dev0` göstermeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir, `alembic downgrade 0068_hesap_denetim`.
