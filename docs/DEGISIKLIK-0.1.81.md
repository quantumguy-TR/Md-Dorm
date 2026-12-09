# MDORM 0.1.81.dev0 değişiklik notu

DEV içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı çağrı yoktur. Head `0024_apivom_yetki` olur. Windows betiklerinde yalnız kurulum sürüm satırı değişti.

Bütçe kontrolü çağrısız dallara uygulanmaz. Kapalı sağlayıcı, kapsam dışı ve ücretsiz önbellek dolu bütçede 200 döner. Ücret atomik ayrılır, çağrı kilitsiz gider, sonra onaylanır veya iade edilir.

Ortak, temsilci, aktif üye ve sorumlu denetçi adları kanıtta 2+2 maskelenir. Okuyucunun bozuk gövdesi 403 döner. 422 denetlenir. `0024` inişi mevcut tetikleri bırakır. OpenAPI yanıt şeması CLM sözleşmesiyle sıkıdır.

## Bu konaktaki test

`max_connections=100`, pwsh PATH'te, göç veritabanı `mdorm_goc_079`. Tam pytest çıkış 0: 333 geçti, 0 kaldı, 0 hata, 1 atlandı, 334 toplandı. Tek atlama RabbitMQ laboratuvarıdır. Atlama geçti sayılmaz.
