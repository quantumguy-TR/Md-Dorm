# MDORM 0.1.92.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0026_butce_satir` durur. Yeni göç dosyası yoktur. Canlı çağrı yoktur.

0.1.91 durur. Bu paket yalnız CLM doğrulama alan adı ve üç liste ucunun kiracı ile hız sınırını düzeltir. Veritabanı şeması değişmez. Windows tekerlek deposu 0.1.91 ile aynıdır.

## Doğrulama isteği

Kanonik alan `force_neden` dir. BP-CLM `force_gerekce` gönderirse aynı değer kabul edilir. İkisi birden ve farklı metinle gelirse `422` ve `CELISKI`. Başka fazla alan `422` ve `BICIM` ile reddedilir. `force` doğru ve gerekçe boşsa `422` ve `BICIM` durur. Denetim kaydı gerekçeyi `force_neden` adıyla yazar.

## Liste uçları

`GET /api/v1/taraf/sablonlar`, `GET /api/v1/taraf/sozlesmeler/{contract_id}/yukumlulukler` ve `GET /api/v1/taraf/sozlesmeler/{contract_id}/kritik-tarihler` dakikalık okuma sınırına girer. Aşım `429` ve `HIZ` döner. Yükümlülük ve kritik tarih, taraflardan biri çağıranın firma ve sektör kümesiyle kesişmezse `404` ve `YOK` döner. Şablon listesinde kiracı sütunu yoktur; boş kapsam `403` ve `KAPSAM` döner.

## Tekerlek

`deploy/wheelhouse` Python 3.12 `win_amd64` kümesidir. `tzdata` ve `colorama` depodadır. Özet `SHA256SUMS`. Linux tekerlekleri `deploy/wheelhouse-linux` altındadır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, çıkış 0: 367 geçti, 0 kaldı, 0 hata, 1 atlandı, 368 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
