# MDORM 0.1.44.dev0 değişiklik notu

Dalga 1: sözleşme merkezli hukuk. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. 0.1.42 ve 0.1.3 verisi `0011_limitsiz` üzerinden `0012_hukuk` ile yükselir.

## Göç `0012_hukuk`

Tablolar: `finance_instrument` (teminat mektubu, ipotek, çek, senet), `contract_obligation`, `contract_collateral_link`, `contract_critical_date`, `license_permit`, `authority_document`, `kvkk_verbis`, `kvkk_processor_agreement`, `legal_dispute`, `intellectual_property`, `contract_template`, `contract_template_clause`. Silme tetikleyicisi vardır. `02_grant_app.sql` bu tablolara SELECT, INSERT, UPDATE verir. DELETE yoktur.

Kritik tarih son günü sunucuda hesaplanır: yenileme ve fesih çapa eksi ihbar günü, ihbar çapa artı süre. Teminat bağı yalnız teminat mektubu veya ipotek kabul eder. Veri işleyen sözleşmesi iki ayrı taraf ister. Referans alanında geçerli TCKN reddedilir. Onay yazandan ayrı kişidir. Her yazım `entity_version` ve denetime düşer.

CLM `GET /api/v1/taraf/sablonlar`, yükümlülük ve kritik tarih listesini okur. İş yazımı `/v1/anaveri` altındadır ve karar rolü ister.

Kapsam matrisi `traceability/anaveri-matrisi.json`. Bu dalgada hukuk hücreleri ve mevcut taraf/sözleşme hücreleri vardır. Finans kanalı, maliyet, marka, lokasyon, lojistik, gümrük, kalite, üretim, İK ve yönetim sonraki dalgalardadır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 196 geçti, 0 kaldı, 4 atlandı. Toplam 200.
