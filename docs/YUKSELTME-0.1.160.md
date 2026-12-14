# MDORM 0.1.160.dev0 yükseltme notu

DEV içindir. Göç: `0076_uretim_terfi` → `0077_esleme_esik` (yeni tablo ve iki karar satırı; mevcut veri değişmez).

1. Süren üretim geçişi olmadığını doğrula. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. `alembic upgrade head`, ardından `deploy/sql/02_grant_app.sql`.
3. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
4. Doğrula: `SELECT tur, otomatik, inceleme, yalniz_kimlik FROM esleme_esik` iki satır (TUZEL 0.85/0.60, GERCEK boş/boş/true).

Geri dönüş: uygulamayı durdur, `alembic downgrade 0076_uretim_terfi`, başlatıcıyı önceki klasöre çevir.
