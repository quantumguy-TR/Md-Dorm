# MDORM 0.1.80.dev0 değişiklik notu

DEV içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı çağrı yoktur. Head `0024_apivom_yetki` olur. Yükseltme betikleri değişmedi.

Uygulama kapanınca veritabanı havuzu bırakılır. Testler havuz tutmaz. `max_connections=100` ile tam pytest yeşildir.

`0024` göçü, 0023'te kalmış kurulumlara Apivom tetik ve yetkisini idempotent yazar. Kanıt salt eklenir.

Doğrulama isteğinde `kart` ve `gerekce` zorunludur. İki uç `openapi.yaml` içindedir. Bütçe satırı kilitlenir. Ortak adı kanıtta 2+2 maskelenir. İflas görevi tektir.

## Bu konaktaki test

`max_connections=100`, pwsh PATH'te, göç veritabanı `mdorm_goc_079`. Tam pytest çıkış 0: 331 geçti, 0 kaldı, 0 hata, 1 atlandı, 332 toplandı. Tek atlama RabbitMQ laboratuvarıdır. Atlama geçti sayılmaz.
