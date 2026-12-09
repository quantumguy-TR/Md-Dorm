# MDORM 0.1.74.dev0 değişiklik notu

0.1.71 ve 0.1.73 Windows provaları kaldı. İkisi de resmi `Goc` satırında «Göç başarısız.» dedi. Aynı alembic `upgrade head` kurulum dizininde çıkış 0 verdi ve kopya `0021_lokasyon` / 118 tabloya ulaştı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Invoke-MdrmNative` artık `ExitCode` ve `Text` döndürür. Betikler bu çağrıdan sonra `$LASTEXITCODE` okumaz. Windows PowerShell 5.1, fonksiyon dönüşünde önceki yerel komutun çıkış kodunu geri koyabiliyordu. Statik tarayıcı `Invoke-MdrmNative` sonrası `$LASTEXITCODE` kalıbını yakalar. pwsh testi önce çıkış 1 bırakır, ardından başarılı sarmalayıcıyı göç başarısı sayar; çıkış 3 olan komutu düşürür.

`-WorkingDirectory` boş bırakılırsa süreç dizini değişmez. Kurulum kökü varsayılan değildir. `Prova-Pytest` kurulum kökünü, `alembic upgrade head` runtime kökünü verir. Diğer `python -m mdorm` çağrıları `PYTHONPATH` değerini çocuk sürece yazar.

`Geri alma ESIT. Tablo 0, satir 0` yedeğin boş olduğunu söyler. Karşılaştırma doğrudur. Önceki prova izole `mdorm_dev` kümesini boş bırakmıştı. İzole kök, canlı köke dokunmadan, `pgdata` yokken resmi `Kur-TasinabilirPostgreSQL.ps1` ile temiz başlar.

Güvenlik duvarı portu manifestodan gelir. Canlıda bu 8741 ve `MDORM-8741-SirketAgi` kalır. Başka portta gerçek kural eklenmez. Kesim sonrası blok, yeniden başlayan sunucunun sertifika DER özetini yeni `mdorm.crt` SHA-256 değeriyle karşılaştırır. `Clear-MdrmRestoreSecrets` kalktı. Oturum `Restore-MdrmCallerEnv` ile döner. Tarayıcı ve oturum testi `PYTHONPATH` ile `PGBIN` değerlerini de kapsar.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 292 geçti, 0 kaldı, 4 atlandı, 296 toplandı. Atlananlar RabbitMQ laboratuvarı ya da PATH üzerinde `pwsh` arayan betik testleridir. pwsh 7.4.6 ile 11 test gerçekten koştu. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
