# MDORM 0.1.161.dev0 yükseltme notu

DEV içindir. Göç: `0077_esleme_esik` → `0078_recete_teyit` (uretim_firma_bag'a bir sütun; yalnız o sütun doldurulur, asıl kayıtlar değişmez).

1. Süren üretim geçişi olmadığını doğrula (pg_stat_activity; product sayısı artmıyor). Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. `alembic upgrade head`.
3. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
4. Doğrula: `SELECT firma_no, count(*) FILTER (WHERE teyit_bekleyen_satir > 0), sum(teyit_bekleyen_satir) FROM uretim_firma_bag WHERE tablo = 'bom_header' GROUP BY 1` (702 için satır toplamı 14.12 ölçümünde 553 idi).

Geri dönüş: uygulamayı durdur, `alembic downgrade 0077_esleme_esik`, başlatıcıyı önceki klasöre çevir.
