# MDORM 0.1.46.dev0 yükseltme notu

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

Kayıtlı sürümden sonrası uygulanır. Baştan kurulu bir 0.1.3 kopyası bu listenin henüz işlenmemiş adımlarını çalıştırır. 0.1.42 kopyası `0011_limitsiz` üzerindedir; 0.1.46 için yalnız `0012_hukuk`, `0013_ticaret` ve `0014_uretim` çalışır. Eski party, sözleşme, ürün ve organizasyon satırları yerinde kalır. Yeni tablolar boş başlar. Marka kataloğu `0013_ticaret` içinde sentetik referans adlarıyla dolar.

## Aşağı göç

`alembic downgrade` yeni tabloları düşürür. 0.1.42 iş verisini geri yazmaz.

- `0014_uretim` aşağı: ürün ağacı, rota, yaşam döngüsü, duran varlık, İK, ortak hizmet ve raporlama tabloları silinir. İçlerindeki satırlar gider.
- `0013_ticaret` aşağı: banka, tahsilat, nakit referansı, maliyet, fiyat ağacı, marka, lojistik, gümrük ve kalite tabloları silinir. Lokasyondan `location_kind`, `party_id` ve `org_unit_id` sütunları düşer. `party_role` yeniden yalnız `MUSTERI`, `TEDARIKCI`, `LOJISTIK`, `BANKA`, `KAMU` olur. Bu beşin dışındaki rol satırları, silme tetikleyicisi kısa süre kapatılarak kaldırılır.
- `0012_hukuk` aşağı: finansal enstrüman, yükümlülük, teminat bağı, kritik tarih, lisans, yetki belgesi, KVKK, uyuşmazlık, fikri mülkiyet ve şablon tabloları silinir.

`0011_limitsiz` ve öncesi bu notun yeni davranışı değildir. Onların aşağı göçü kendi SQL dosyalarındadır.

## Yeni yetkiler

`02_grant_app.sql` göçten sonra yeniden uygulanır. `mdorm_app` için DELETE yoktur. Yeni tablolarda SELECT, INSERT ve UPDATE vardır. `0012`, `0013` ve `0014` göç dosyaları da aynı üç yetkiyi `mdorm_app` rolüne yazar ve DELETE ile TRUNCATE geri alır. Böylece ara `downgrade`/`upgrade` sonrası yetki boş kalmaz.

0.1.46 ile eklenen tablo grupları:

- `0012`: `finance_instrument`, `contract_obligation`, `contract_collateral_link`, `contract_critical_date`, `license_permit`, `authority_document`, `kvkk_verbis`, `kvkk_processor_agreement`, `legal_dispute`, `intellectual_property`, `contract_template`, `contract_template_clause`
- `0013`: `bank_master`, `collection_channel`, `cash_position`, `cost_snapshot`, `price_node`, `brand`, `brand_link`, `logistics_service`, `customs_file`, `quality_standard`
- `0014`: `bom_header`, `bom_line`, `routing_header`, `routing_operation`, `product_lifecycle`, `fixed_asset`, `hr_position`, `hr_employee`, `training_catalog`, `training_record`, `rotation_record`, `payroll_reference`, `shared_service`, `reporting_node`
