# MDORM 0.1.47.dev0 yükseltme notu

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

Kayıtlı sürümden sonrası uygulanır. 0.1.3 kopyası bu listenin henüz işlenmemiş adımlarını çalıştırır. 0.1.42 kopyası `0011_limitsiz` üzerindedir; 0.1.47 için `0012_hukuk` ile `0015_dortgoz` arası çalışır. 0.1.46 kopyası `0014_uretim` üzerindedir; yalnız `0015_dortgoz` çalışır. Eski party, sözleşme, ürün ve lokasyon satırları yerinde kalır. `0015` yeni tablo açmaz.

`0015_dortgoz` şunları ekler:

- `location`: `version`, `recorded_at`, `requested_by`, `requested_by_position`, `approved_by`, `approved_by_position`
- `party_role`: `id`, `status` (eski satır `ONAYLI`), `version`, aynı dört göz sütunları ve boş `id` için doldurma tetikleyicisi
- `contract_card`: `recorded_at` ve aynı dört göz sütunları

## Aşağı göç

`alembic downgrade 0014_uretim` yalnız bu sütunları, `party_role` kimliğini ve doldurma tetikleyicisini düşürür. Satırların geri kalanı durur. `0014` ve öncesinin aşağı göçü kendi SQL dosyalarındadır: yeni iş tabloları düşer, 0.1.42 party ve sözleşme satırları kalır.

## Yetkiler

`0015` yeni tablo eklemediği için yeni `GRANT` satırı yoktur. `location`, `party_role` ve `contract_card` üzerindeki mevcut `SELECT`, `INSERT`, `UPDATE` yeni sütunlara da geçer. `DELETE` yoktur. `02_grant_app.sql` göçten sonra yine uygulanır; güvenlik kapısı yalnız izinli kopya adını kabul eder.
