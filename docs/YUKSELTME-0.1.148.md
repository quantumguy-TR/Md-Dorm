# MDORM 0.1.148.dev0 yükseltme notu

DEV içindir. 0.1.147'den göç yok. 0.1.146'dan gelen kurulumda bir göç vardır (0068; bkz. YUKSELTME-0.1.147.md).

1. Yeni kodu ayrı klasöre aç. Şifreli yedek al. Uygulamayı durdur.
2. Sahip rolüyle `alembic upgrade head`, sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
3. Uygulamayı yeni klasörden başlat. `/v1/health` sürümü `0.1.148.dev0` göstermeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir; 0.1.146'ya dönülüyorsa `alembic downgrade 0067_ornek_parametre_onay`.
