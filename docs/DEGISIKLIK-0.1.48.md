# MDORM 0.1.48.dev0 değişiklik notu

0.1.47 incelemesinin dört göz artığıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. `0015_dortgoz` üzerinden `0016_yasam` yükselir. Yeni tablo yoktur.

## Eski uçlar

`POST /v1/locations` artık `create_master` ile taslak açar. Yanıt `id`, `code` ve `status` taşır. Onay `POST /v1/anaveri/lokasyonlar/{id}/onayla` yolundadır. Yazan kendi kaydını onaylayamaz.

`POST /v1/contracts` `/v1/sozlesmeler` ile aynı taslağı açar. Katalog kontrolü durur. Yanıt `id` ve `status` taşır; durum `TASLAK` olur. `POST /v1/contracts/{id}/onayla` kartı `KAPI1_BEKLIYOR` bırakır. Taslak kart kapıya girmez.

## Yaşam geçişi

`POST /v1/anaveri/yasam-dongusu/{id}/gecis` durumu değiştirmez; isteği yazar. `POST .../gecis/onayla` başka bir kişi uygular. Geçersiz geçiş 422 kalır. `0016_yasam` bekleyen durumu `product_lifecycle` üzerine ekler.

## Kilit

`tests/test_dort_goz_yollari.py` her yazma ucunu tarar. Uç `create_master`, `approve_master`, sözleşme kartı veya yaşam geçişi fonksiyonuna bağlı değilse gerekçeli izin listesinde olmak zorundadır. `INSERT INTO location` kalkmıştır. `party_role` yazımı yalnız onaylı taraf talebinin `_replace_children` kısayolundadır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 207 geçti, 0 kaldı, 4 atlandı. Toplam 211. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok.
