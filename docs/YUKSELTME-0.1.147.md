# MDORM 0.1.147.dev0 yükseltme notu

DEV içindir. Bir göç var (0068: `login_audit` tablosuna `hedef` sütunu ve `HESAP` eylemi; veri değişmez).

1. Yeni kodu ayrı klasöre aç.
2. Şifreli yedek al. Uygulamayı durdur. PostgreSQL açık kalır.
3. Sahip rolüyle `alembic upgrade head` (0067 → 0068), sonra `deploy/sql/02_grant_app.sql` (kip `yerinde`).
4. Uygulamayı yeni klasörden başlat. `/v1/health` sürümü `0.1.147.dev0` göstermeli; `audit verify`.

Geri dönüş: başlatma betiğini önceki kod klasörüne çevir, `alembic downgrade 0067_ornek_parametre_onay`.
