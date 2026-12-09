# MDORM-SUNUCU için 0.1.27 operatör notu

Hedefte 0.1.3 çalışır. Ayrı aday `127.0.0.1:18726` hâlâ açıktır. Bu oturum oraya bağlanmadı. Durdurma, kaplama, yükseltme ve rol değişikliği yapılmadı. Port 8000, 8741 ve PostgreSQL 55432 durur.

0.1.26 başlangıcı 18726 portunu kabul etti ve kurulum manifestindeki 18717 değerini bırakıldı. Durdurma bu yüzden süreci seçmedi. 0.1.27 başlangıç portunu süreç açılmadan `run\app.launch` dosyasına yazar. Manifest elle veya bu başlangıçla değiştirilmez. Kayıt yoksa durdurma yalnız açık `-PortTanigi` ile ve taze kimlikle o dinleyiciyi seçer. 8000, 8741, 55432 ve yabancı dinleyici seçilmez.

Cleanup `docs/WINDOWS-PROVA-0.1.27.md` içindedir. 9748 ve 10576 parametre değildir. Çalışan ağaca kaplama yapılmaz.

## RabbitMQ laboratuvarı

Bu bir DEV laboratuvarıdır. Üretim kuyruğu, Windows hizmeti ve yönetim eklentisi açılmaz. Betik `deploy\windows\RabbitLab-MDORM.ps1` yalnız seçilen kurulum kökünün `lab\rabbitmq` altına yazar. MSI kurmaz. PATH, `ERLANG_HOME`, kayıt ve güvenlik duvarı değişmez. `ERLANG_HOME` ve `RABBITMQ_*` yalnız çocuk sürecin ortamındadır.

Arşivler önceden indirilir. `deploy\rabbitmq.sha256` uyuşmazsa açılmaz. Eksik dosya için indirme yoktur.

```powershell
deploy\windows\RabbitLab-MDORM.ps1 -Islem Kur -InstallRoot C:\TEMP\MDORM-DEV -ArsivKlasoru C:\TEMP\mdorm-arsiv
deploy\windows\RabbitLab-MDORM.ps1 -Islem Baslat -InstallRoot C:\TEMP\MDORM-DEV
deploy\windows\RabbitLab-MDORM.ps1 -Islem Durum -InstallRoot C:\TEMP\MDORM-DEV
deploy\windows\RabbitLab-MDORM.ps1 -Islem Durdur -InstallRoot C:\TEMP\MDORM-DEV
```

Dinleyici `127.0.0.1` ve boş bir porttur. 5672, 15672, 4369, 8000, 8741, 8800 ve 55432 seçilmez. epmd ve dağıtım da `127.0.0.1` ve varsayılan olmayan portlardadır. Çerez ve `connection.env` laboratuvar klasöründedir ve ACL yalnız geçerli kullanıcıya kalır. `guest` silinir. Durdurma kayıtlı PID, yürütülebilir yol ve kök eşleşmezse kimseyi seçmez. Bayat PID `stale-` klasörüne taşınır, silinmez. Bu oturum betiği Windows PowerShell 5.1 üzerinde çalıştırmadı.

- Dolu runtime kökünde `Kur-MDORM.ps1 -Apply` yeniden çalıştırılmaz.
- `-IncludePostgres` ve `-LegacyTransition` bu kapatmada yoktur.
- Komut sorgusu pid, ebeveyn, yol ve ham DMTF oluşturma zamanını birlikte ister.
- FILETIME ikinci okuma durur.
- Uygulama sürecine bootstrap veya sahip sırrı verilmez.

0.1.26 yol, veritabanı ve geri alma sonuçları tam kabul değildir. Windows PowerShell 5.1 bu port sözleşmesini bu oturumda çalıştırmadı. Fiziksel imha A-09 açıkken kapalıdır. Üretim hazır değildir. Canlı yükseltme onaylı değildir.
