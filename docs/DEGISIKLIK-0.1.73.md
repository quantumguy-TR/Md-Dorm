# MDORM 0.1.73.dev0 değişiklik notu

0.1.72 bağımsız incelemesi geçti. Bir orta bulgu kapandı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Goc` ve `GeriYukle-Kopya` sır dosyasını `Set-Item` ile çağıran oturuma yüklüyordu. `finally` `MDORM_ALLOW_SYNTHETIC_OIDC`, `MDORM_ENV` ve `MDORM_HOST` değerlerini silmiyordu. Sır anahtarları artık `Push-MdrmCallerEnv` ile alınır ve `Restore-MdrmCallerEnv` oturumu bit bit eski haline getirir. Aynı yardımcı `Yedek`, `GeriAl`, `Baslat` ve `Yukselt-Canli` içinde de durur. Statik tarayıcı `Set-Item Env:`, `[Environment]::SetEnvironmentVariable`, `New-Item Env:` ve `$env:MDORM_` / `$env:PG*` atamalarını, `finally` içinde `Restore` yoksa yakalar.

Resmi kesim sırası: `AgaAc` sonrası `Durdur-MDORM.ps1` yalnız API'yi kapatır, PostgreSQL durmaz, ardından `Baslat-MDORM.ps1` yeni sertifikayı yükler. Parmak izi bu yeniden başlangıçtan sonra yeni `mdorm.crt` SHA-256 özetidir. SHA-1 pin kullanılmaz.

Kayıtlı port 8741 iken yerinde bayrakla 18872 istenirse başlangıç reddedilir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 290 geçti, 0 kaldı, 4 atlandı, 294 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. pwsh 7.4.6 ile 10 test gerçekten koştu. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
