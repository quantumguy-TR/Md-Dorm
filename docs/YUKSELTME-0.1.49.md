# MDORM 0.1.49.dev0 yükseltme notu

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
17. `0017_urun`

Kayıtlı sürümden sonrası uygulanır. 0.1.3 kopyası bu listenin henüz işlenmemiş adımlarını çalıştırır. 0.1.42 kopyası `0011_limitsiz` üzerindedir; 0.1.49 için `0012_hukuk` ile `0017_urun` arası çalışır. 0.1.48 kopyası `0016_yasam` üzerindedir; yalnız `0017_urun` çalışır. Eski party, sözleşme, ürün ve organizasyon satırları yerinde kalır.

`0017_urun` şunları ekler:

- `product` ve `org_unit`: `requested_by`, `requested_by_position`, `approved_by`, `approved_by_position`. Eski `AKTIF` durum `ONAYLI` olur.
- `packaging` ve `sku`: `version`, `recorded_at` ve aynı dört göz sütunları. Eski `AKTIF` durum `ONAYLI` olur.
- `customer_pack_spec`: `status` (eski satır `ONAYLI`), `version`, `recorded_at` ve aynı dört göz sütunları.

Yeni tablo yoktur.

## Aşağı göç

`alembic downgrade 0016_yasam` bu sütunları düşürür. `ONAYLI` ve `TASLAK` ürün, ambalaj, SKU ve organizasyon satırları yeniden `AKTIF` olur. Müşteri ambalajından durum sütunu kalkar. Satırların kendisi durur.

## Yetkiler

`0017` yeni tablo eklemediği için yeni `GRANT` satırı yoktur. `product`, `packaging`, `sku`, `org_unit` ve `customer_pack_spec` üzerindeki mevcut `SELECT`, `INSERT`, `UPDATE` yeni sütunlara da geçer. `DELETE` yoktur. `02_grant_app.sql` göçten sonra yine uygulanır; güvenlik kapısı yalnız `mdorm_dev` veya `mdorm_restore_*` kopya adını kabul eder.
