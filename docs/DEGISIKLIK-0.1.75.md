# MDORM 0.1.75.dev0 değişiklik notu

0.1.74 bağımsız incelemesi geçti. Windows provası kaldı. Resmi `Kur-TasinabilirPostgreSQL` `pg_ctl start` sırasında askıda kaldı; küme hazır olduğu halde roller ve `secrets/mdorm-dev.env` yazılmadı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`pg_ctl start` stdout ve stderr borusunu postgres çocuğuna bırakıyordu. `ReadToEnd` bu boru kapanmadan bitmiyordu. Küme başlatma artık `Invoke-MdrmServiceStart` ile borusuz açılır. Günlük `pg_ctl -l` dosyasındadır. Çıkış kodu başlatıcının kendi kodudur. Ardından `pg_isready` hazırlığı görür. `Baslat` aynı yolu kullanır.

Paketteki hiçbir `.ps1` `$LASTEXITCODE` okumaz. `Invoke-MdrmKeyProcess` ve `Invoke-MdrmPinned` de `ExitCode` döndürür. Statik tarayıcı `Mdrm-Ortak` dahil her dosyayı tarar; izinli liste yoktur. `Yukselt -Plan` `exit` çağrısını `finally` sonrasına bırakır. Kurulumun kendi `Durdur` betiği birleşik kökte `Resolve-MdrmUpgradeSplit` kullanır.

Resmi göç başarı cümlesi `Göç başarılı` ile başlar: `Göç başarılı. Uygulama rolü kısıtlandı. Sırlar yazdırılmadı.`

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 295 geçti, 0 kaldı, 4 atlandı, 299 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan betik testleridir. pwsh 7.4.6 ile 13 test gerçekten koştu; bunlardan biri gerçek `pg_ctl start` ve `pg_isready` yoludur. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
