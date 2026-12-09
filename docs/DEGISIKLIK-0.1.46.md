# MDORM 0.1.46.dev0 değişiklik notu

Dalga 3: üretim, insan kaynakları, ortak hizmet ve yönetim hiyerarşisi. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın yoktur. `0013_ticaret` üzerinden `0014_uretim` yükselir. 0.1.3 ve 0.1.42 verisi aynı zincirle, `0011_limitsiz` sonrasındaki göçlerle yükselir.

## Göç `0014_uretim`

`bom_header` ve `bom_line` ürün ağacıdır; bileşen kendi ağacına veya üst ürüne dönerse reddedilir. `routing_header` ve `routing_operation` rotadır. `product_lifecycle` durumu taslaktan aktife, aktiften durdurulmuşa, durdurulmuştan arşive geçer; arşivden geri dönüş yoktur. `fixed_asset` lokasyon ve organizasyona bağlanır.

`hr_position`, `hr_employee` (yalnız gerçek kişi tarafı), `training_catalog`, `training_record`, `rotation_record`, `payroll_reference`. Bordro kaydı tutar taşımaz. Maaş yoktur. `shared_service` İSG, çevre, teknoloji ve temizlik içindir. `reporting_node` organizasyonun üzerindeki ayrı raporlama hiyerarşisidir; döngü reddedilir.

`02_grant_app.sql` yeni tablolara SELECT, INSERT, UPDATE verir. DELETE yoktur.

Excel'deki 77 hücre `traceability/anaveri-matrisi.json` içinde tablo, API ve teste bağlıdır. Hepsi bu sürümde vardır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 199 geçti, 0 kaldı, 4 atlandı. Toplam 203.
