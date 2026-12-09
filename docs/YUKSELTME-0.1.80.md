# MDORM 0.1.80.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head `0024_apivom_yetki` olur. Zincir `0001_wp00` … `0024_apivom_yetki`. Canlı Apivom çağrısı yoktur. Yükseltme ve geri alma betikleri bu dilimde değişmedi. Windows 0.1.79 provası ayrı yürür.

0.1.79 durur. Bu not incelemenin bağlantı sızıntısını ve dört düşük kalemini kapatır.

## Bağlantı

`create_app` kapanışta motoru bırakır. Test süreci `MDORM_DB_NULL_POOL=1` ile havuz tutmaz ve fikstür motoru kapatır. Stok `max_connections=100` ile tam pytest yeşildir.

## Göç 0024

`0024_apivom_yetki`, 0.1.78 ile `0023`'te kalmış veritabanına Apivom tetiklerini ve `mdorm_app` yetkisini idempotent uygular. Kanıt tabloları salt eklenir. Yeni kurulumda 0022'nin kurduğu tetik düşürülüp aynı koruma yeniden yazılır.

## CLM

`kart` ve `gerekce` istekte zorunludur. Eksik alan `422` ve `BICIM` döner. `POST /api/v1/taraf/{party_id}/dogrulama` ve `GET .../dogrulama/son` statik `openapi/openapi.yaml` içindedir.

Günlük bütçe satırı `SELECT … FOR UPDATE` ile kilitlenir. Ücret yazımı `UPDATE … RETURNING` olur. Eşzamanlı iki istek tavanı bir çağrı kadar aşamaz.

Saklanan kanıt gövdesinde ortak ve temsilci adları MDORM 2+2 maskesidir. İflas veya konkordato için tek hukuk görevi açılır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 331 geçti, 0 kaldı, 0 hata, 1 atlandı, 332 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
