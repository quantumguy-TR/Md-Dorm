# MDORM 0.1.82.dev0 değişiklik notu

DEV içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı çağrı yoktur. Windows betiklerinde yalnız kurulum sürüm satırı değişti.

Yerinde planın göç başı Alembic betiklerinden okunur. Sabit `0021_lokasyon` karşılaştırması kalktı. Klon head'e çıktıysa `Yukselt -Plan` bu başı kabul eder.

Anahtar dosyası testi Windows ACL'ini `protect_private` ile kurar. Havuz sızıntısı düzeltmesi `NullPool` ve kapanışta `dispose` ile Windows pytest'te de geçerlidir.

## Bu konaktaki test

`max_connections=100`, pwsh PATH'te, göç veritabanı `mdorm_goc_079`. Tam pytest çıkış 0: 336 geçti, 0 kaldı, 0 hata, 1 atlandı, 337 toplandı. Tek atlama RabbitMQ laboratuvarıdır. Atlama geçti sayılmaz.
