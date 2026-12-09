# MDORM 0.1.72.dev0 değişiklik notu

0.1.71 bağımsız incelemesi geçti. Bir orta bulgu kapandı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Ilk-Yonetici` `MDORM_AUTH_LOCAL` ve `MDORM_DATABASE_URL` değerlerini çağıran PowerShell oturumunda bırakmıyordu; aynı oturumdaki sonraki süreç bu bayrağı miras alıp DEV'te HTTPS'siz parola girişini açabilirdi. Bu değerler yalnız çocuk sürecin `ProcessStartInfo` ortamına yazılır. Aynı `$env:MDORM_*` kalıbı, `finally` ile temizlenmeyen atamalarda statik tarayıcıya takılır. Parola girişi HTTPS ister. Geri döngüdeki DEV istisnası yalnız `MDORM_AUTH_LOCAL_LOOPBACK` ile açılır. Canlıda HTTPS yoksa yapılandırma kapanır.

Canlı manifesto portu yoksa 8741 sessiz seçilmez; yükseltme portu bir kez açıkça kaydeder. İzole `plan_start_port` istenen port ile kayıtlı portu eşit ister. Python `resolve_command` göreli PATH klasörünü atlar. `AgaAc` manifestoyu atomik yazar. HTTPS sağlık denetimi `mdorm.crt` parmak izine bağlıdır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 289 geçti, 0 kaldı, 4 atlandı, 293 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. pwsh 7.4.6 ile 9 test gerçekten koştu. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
