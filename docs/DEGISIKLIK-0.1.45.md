# MDORM 0.1.45.dev0 değişiklik notu

Dalga 2: finans kanalı, maliyet, marka, lokasyon, lojistik, gümrük ve kalite. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın yoktur. `0012_hukuk` üzerinden `0013_ticaret` yükselir.

## Göç `0013_ticaret`

`bank_master`, `collection_channel` (online tahsilat, POS, DBS), `cash_position` (nakit referansı; kasa bakiyesi değildir), `cost_snapshot`, `price_node` (döngü reddedilir), `brand` ve `brand_link`, `logistics_service`, `customs_file` (ithalat/ihracat, GTİP, gümrük müşaviri), `quality_standard`. Lokasyona `AKARYAKIT` ve `GES` türü eklenir. Taraf rollerine `BAYI`, `OEM`, `GUMRUK_MUSAVIRI` ve lojistik alt türleri eklenir.

Marka kataloğu Excel'deki referans adlarıdır: Tuvtürk, Shell, Total, BYD, Jaecco, FIAT, Jeep, Alfa Romeo, Opel, Citroen, DS, Peugeot. Operasyon verisi değildir.

`02_grant_app.sql` yeni tablolara SELECT, INSERT, UPDATE verir. DELETE yoktur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 198 geçti, 0 kaldı, 4 atlandı. Toplam 202.
