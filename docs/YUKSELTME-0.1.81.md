# MDORM 0.1.81.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 86 madde kabulü değildir. Head `0024_apivom_yetki` olur. Canlı Apivom çağrısı yoktur. `deploy/windows` içinde yalnız `Kur-MDORM.ps1` sürüm satırı değişti.

0.1.80 durur. Bütçe doluyken çağrısız sözleşme yanıtları yine 200 döner.

## Bütçe

Kilit ve kontrol yalnız dış çağrı yapılacak dalda, `decide` sonrasındaki ayrımla çalışır. Sağlayıcı kapalı, yalnız TCKN kapsamı ve ücretsiz önbellek veya bulunamayan kayıt bütçeden bağımsız 200 döner.

Ücret, çağrıdan önce atomik ayrılır ve satır kilidi bırakılır. Çağrı bitince ücret onaylanır ya da iade edilir. Sekiz eşzamanlı istek tavanı aşmaz ve çağrılar sıraya girmez.

## Kanıt ve sözleşme

`AktifUyeler` ad ve soyadı ile `Denetciler` içindeki sorumlu denetçi adı saklanan kanıtta 2+2 maskelenir. `POST` gövdesi doğrulanmadan rol bakılır. Okuyucunun bozuk gövdesi 403 döner. Geçerli rolün 422 hatası denetlenir.

`0024` inişi 0022/0023 tetiklerini düşürmez. 0023'te kanıt salt ekleme kalır.

`openapi.yaml` doğrulama yanıtı `docs/clm-dogrulama-sozlesmesi.json` ile aynı enum, const, desen ve `additionalProperties: false` kurallarını taşır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam `pytest tests` çıkış 0: 333 geçti, 0 kaldı, 0 hata, 1 atlandı, 334 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
