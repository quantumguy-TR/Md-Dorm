# MDORM 0.1.49.dev0 değişiklik notu

0.1.48 üzerine üç eski yazma ucu dört göze bağlanır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. `0016_yasam` üzerinden `0017_urun` yükselir. Yeni tablo yoktur. `party.py` içindeki onaylı taraf talebinin rol eklemesine dokunulmaz.

## Uçlar

`POST /v1/products/sku` ürün, ambalaj ve SKU satırını `TASLAK` açar. `entity_version` yazılır. Onay `POST /v1/products/sku/{id}/onayla` ile üçünü birden `ONAYLI` yapar. Yazan kendi kaydını onaylayamaz.

`POST /v1/org-units` taslak birim açar. Onay `POST /v1/org-units/{id}/onayla` yolundadır.

`POST /v1/customer-packs` yalnız onaylı SKU ile taslak ambalaj açar. Onay `POST /v1/customer-packs/{id}/onayla` yolundadır.

`GET /v1/products`, `GET /v1/org-units` ve `GET /v1/customer-packs` yalnız `ONAYLI` satır döner. Taslak bu listelerde onaylı gibi görünmez.

## Göç

Eski `AKTIF` ürün, ambalaj, SKU ve organizasyon satırları `ONAYLI` kabul edilir. Müşteri ambalajına durum sütunu eklenir; eski satırlar `ONAYLI` başlar. Aşağı göç bu satırları yeniden `AKTIF` yapar ve eklenen sütunları düşürür.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 208 geçti, 0 kaldı, 4 atlandı. Toplam 212. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. Windows duman betikleri bu üç ucu çağırmaz.
