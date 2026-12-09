# MDORM 0.1.62.dev0 değişiklik notu

0.1.61 incelemesi geçti. Canlı yedek anahtarının yazılan ACL ile okunan politikası uyuşmuyordu. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Anahtar ACL'i sahip, SYSTEM ve yerel Administrators'tır. Devralınan ACE yoktur. Users, Authenticated Users ve Everyone reddedilir. Yazan `protect_private` ve okuyan `anahtar_acl_uygun` aynı `private_acl_uygun` kararını kullanır. `Onar-AnahtarAcl.ps1` yalnız sahibin dosyasında ACL'i bu politikaya getirir ve içeriği okumaz. Notta bu adım yedekten öncedir.

`port_acik` fazı kaldırıldı. Durdurma, manifestoda PID varsa onu kayıtlı başlatıcıyla karşılaştırır. PID 7124 sabit listeye eklenmedi. 8000 dinleyicisi ve `C:\BPCLM` dinamik korunur. `gerial.uygula` yedek yolunu ortam değişkeninde tutmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 250 geçti, 0 kaldı, 4 atlandı, 254 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
