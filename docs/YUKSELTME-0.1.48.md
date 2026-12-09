# MDORM 0.1.48.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Canlı 0.1.3 köküne bu notla bağlanılmaz. Yükseltme ayrı bir kopyada, `alembic upgrade head` ve ardından `deploy/sql/02_grant_app.sql` ile yapılır.

## Zincir

Tek Alembic zinciri, baştan sona:

1. `0001_wp00`
2. `0002_dilim`
3. `0003_etki`
4. `0004_alanlar`
5. `0005_yasam`
6. `0006_dis`
7. `0007_ornek`
8. `0008_zincir`
9. `0009_sozlesme_taslak`
10. `0010_sozlesme_belge`
11. `0011_limitsiz`
12. `0012_hukuk`
13. `0013_ticaret`
14. `0014_uretim`
15. `0015_dortgoz`
16. `0016_yasam`

Kayıtlı sürümden sonrası uygulanır. 0.1.3 kopyası bu listenin henüz işlenmemiş adımlarını çalıştırır. 0.1.42 kopyası `0011_limitsiz` üzerindedir; 0.1.48 için `0012_hukuk` ile `0016_yasam` arası çalışır. 0.1.47 kopyası `0015_dortgoz` üzerindedir; yalnız `0016_yasam` çalışır. Eski party, sözleşme, lokasyon ve yaşam satırları yerinde kalır. `0016` yeni tablo açmaz.

`0016_yasam` `product_lifecycle` tablosuna `pending_life_state`, `pending_requested_by` ve `pending_requested_by_position` ekler. Eski satırlarda bu alanlar boştur. Yaşam durumu değişmez.

## Aşağı göç

`alembic downgrade 0015_dortgoz` yalnız bu üç sütunu ve kontrolünü düşürür. Yaşam satırı ve `life_state` durur. Bekleyen geçiş isteği silinir. `0015` ve öncesinin aşağı göçü kendi SQL dosyalarındadır.

## Yetkiler

`0016` yeni tablo eklemediği için yeni `GRANT` satırı yoktur. `product_lifecycle` üzerindeki mevcut `SELECT`, `INSERT`, `UPDATE` yeni sütunlara da geçer. `DELETE` yoktur. `02_grant_app.sql` göçten sonra yine uygulanır; güvenlik kapısı yalnız izinli kopya adını kabul eder.
