# MDORM 0.1.150.dev0 yükseltme notu

DEV içindir. 0.1.149'dan bir göç vardır: 0070 (iki yeni tablo; var olan tablo ve veri değişmez).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat. `/v1/health` sürümü `0.1.150.dev0` göstermeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir, `alembic downgrade 0069_kural_rolleri`. Dikkat: geri dönüş ara tabloları ve içindeki yüklenmiş satırları siler; terfi etmiş kayıtlar kalır.
