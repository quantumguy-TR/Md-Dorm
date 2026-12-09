# MDORM 0.1.63.dev0 değişiklik notu

0.1.60 Windows provasının kaynak okumasıyla 0.1.62'de de duran engellerin kapanışıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Okuyucu 32 ham bayt anahtarı ve 64 hex karakteri (sonda yalnız LF veya CRLF) kabul eder. Başka biçim reddedilir. Yeni anahtar yalnız 32 ham bayttır. `-Dogrula` düz metni diske yazmaz ve yalnız `ACILDI` veya `ACILMADI` basar. `Yukselt-Canli -Plan` karar nesnesi anahtarın üzerine yazmaz. Prova JSON'u `utf-8-sig` ile okunur ve not BOM'suz yazar. Anahtar ACL onarımı sahibin `(R)` dosyasını açar, ebeveyn yeniden ayrıştırma noktasını reddeder ve hata nedenini içeriğe dokunmadan söyler. İzole prova manifestodaki uygulama portunu kullanır. Varsayılan `8741` durur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 255 geçti, 0 kaldı, 4 atlandı, 259 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
