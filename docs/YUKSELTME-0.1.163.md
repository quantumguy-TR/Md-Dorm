# MDORM 0.1.163.dev0 yükseltme notu

DEV içindir. Göç: `0078_recete_teyit` → `0079_sicil_kart` (sütun ekleme ve üç yeni tablo; mevcut veri değişmez).

1. Süren üretim geçişi olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. `alembic upgrade head`, ardından `deploy/sql/02_grant_app.sql`.
3. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
4. Doğrula: `party_sicil_serh`, `party_sicil_sube`, `party_kimlik_dogrulama` tabloları var ve boş; mdorm_app yalnız SELECT/INSERT.

Geri dönüş: uygulamayı durdur, `alembic downgrade 0078_recete_teyit`, başlatıcıyı önceki klasöre çevir.
