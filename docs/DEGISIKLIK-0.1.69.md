# MDORM 0.1.69.dev0 değişiklik notu

0.1.68 Windows provası kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Goc` ve diğer yerel komutlar (`psql`, `pg_dump`, `pg_restore`, `initdb`, `pg_ctl`, `python`, `alembic`, `icacls`, `netstat`) PowerShell 5.1'de stderr yüzünden düşmez. `$ErrorActionPreference = Stop` iken `2>&1` birleşimi `NativeCommandError` üretir; sarmalayıcı stderr'i günlüğe alır ve başarıyı yalnız çıkış koduna bağlar. `ON_ERROR_STOP=1` durur. Böylece tam yükseltme göçten sonra `yerinde_yukseltme` yazar ve izole `Baslat` izole portu kullanır. Göç düşerse manifesto bayrağı yazılmaz; yakalama bloğu `Geri alma ESIT` cümlesini basar ve bayraksız izole portu açmaz. `Ilk-Yonetici` `AuthlibDeprecationWarning` ile kesilmez; parola dosyası ACL ile yazılır, konsola basılmaz. İzole prova, `var/dev.env` yokken test adresini kurulum sır dosyasından türetir; dosya yoksa durur, sahte sır yazmaz. Statik tarayıcı `[System.IO.File]::` ve `$builder.Append(` kalıplarını görür. Göç sonrası manifesto `Write-MdrmAtomicText` ile yazılır. Geri alım `kaplama-kok.txt` dosyasını siler. Kopya yedeği geçici dosya, bayt doğrulaması ve yeniden adlandırma kullanır; yarım dosya bırakmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 281 geçti, 0 kaldı, 4 atlandı, 285 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. pwsh 7.4.6 ile 6 test gerçekten koştu: NOTICE stderr, bayt dönüşü, `-Dogrula` ve anahtar okuma, pg sarmalayıcısı, zaman aşımı, atomik yazım. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
