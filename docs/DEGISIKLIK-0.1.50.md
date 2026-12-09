# MDORM 0.1.50.dev0 değişiklik notu

0.1.49 incelemesinin orta artıklarını kapatır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. `DELETE` yoktur.

## Listeler

`GET /v1/anaveri/malzeme` yalnız `ONAYLI` ürün döner. `GET /v1/locations` resmi liste de yalnız `ONAYLI` döner. Taslaklar `?durum=TASLAK` ile, hepsi `?durum=HEPSI` ile görülür.

## Taslak bağ

Onaylı olmayan ana kayda bağ yazılmaz; yanıt `422` ve `KAYIT_YOK` olur. Bu, taslak SKU'ya müşteri ambalajı kuralının aynısıdır.

- Tehlike, kategori ve GTIN yalnız onaylı ürüne yazılır.
- Logo eşlemesi, ardıl bağ ve lokasyonun organizasyon bağı yalnız onaylı birime yazılır.
- Ana veri oluşturma, dolu `location_id`, `org_unit_id`, `party_id`, sözleşme, finans aracı, çalışan, pozisyon, eğitim kataloğu ve marka referansında aynı kontrolü yapar. Ürün ağacı satırı ve rota adımı kendi taslak başlığıyla yazılmaya devam eder.

## Windows sahnesi

Kurulum betiklerinin varsayılan çalışma alanı `$env:USERPROFILE\MDORM-STAGE` olur. Bu operatörde yol `C:\Operator\MDORM-STAGE` dir. Betiklerde `C:\TEMP` referansı yoktur. Betik klasörü oluşturmaz. Güvenlik duvarı, PATH, hizmet ve kayıt defteri değişmez.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 210 geçti, 0 kaldı, 4 atlandı. Toplam 214. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok.
