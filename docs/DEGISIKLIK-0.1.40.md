# MDORM 0.1.40.dev0 değişiklik notu

0.1.39 Windows provasının üzerine küçük bir düzeltmedir. DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur.

## Broker kalkmıyordu

0.1.39 provasında `epmd` `127.0.0.1:41790` üzerinde kalktı. `rabbit.pid` ve `base\log` 60 saniyede oluşmadı. `connection.env` yazılmadı. `guest` silinmedi. Teslimat denemesi atlandı.

Kök: `epmd.exe` doğrudan çocuk süreç olarak açılıyordu ve laboratuvar portunu görüyordu. `rabbitmq-server.bat` ise hâlâ `cmd /d /c "yol"` ile açılıyordu. Bu çağrı `/s` kullanmıyor, stdout/stderr tutmuyordu ve OTP zip içindeki `erl.exe` için `erl.ini` yazılmıyordu. `erl.exe`, `erts-*\bin\erlexec.dll` yolunu `erl.ini` veya dizin taramasıyla bulur. Konsolsuz `cmd` çıktıyı yutunca `ERLANG_HOME` / `erlexec` hatası görünmez; sanal makine pid dosyasına ve `RABBITMQ_LOG_BASE` günlüğüne ulaşmaz.

`Baslat` artık `bin\erl.ini` yazar (`Bindir` tek `erts-*` dizini, `Rootdir` laboratuvar OTP kökü). `run\broker-start.bat` düğüm adı, pid dosyası, `ERLANG_HOME`, `RABBITMQ_BASE`, `RABBITMQ_LOG_BASE`, `ERL_EPMD_PORT` ve ev yolunu çocukta kurar. Çerez ve parola bu betikte yoktur. Açılış `cmd /d /s /c` ile `run\broker.log` dosyasına gider. Bekleme `-BaslatSaniye` ile verilir; varsayılan 180, aralık 30–600. Süreç erken çıkarsa veya pid oluşmazsa günlük kuyruğu, düğüm, pid yolu, epmd, amqp ve çıkış kodu yazılır. `connection.env` yine `guest` dururken yazılmaz.

## Durdur ve artakalan epmd

`rabbit.pid` yokken `Durdur` “kimse durdurulmadı” deyip `epmd.pid` 6412'yi bırakıyordu. `Baslat` açtığı `epmd` pid, exe ve portunu `run` altına yazar. `Durdur` pid dosyası olmasa da `mdorm.rabbit_lab yetim` planına bakar. Seçilen süreç laboratuvar OTP kökünün altındaki `epmd.exe` olmak ve komut satırında `127.0.0.1` ile kayıtlı `-port` değerini taşımak zorundadır. `erl.exe` aynı OTP kökünde ve `mdormlab@127.0.0.1`, `-s rabbit boot` veya laboratuvar tabanı komutta görünüyorsa durur. Yabancı `epmd` ve PID 3884 seçilmez.

## Windows pytest

`Yalnız` sözcüğündeki `ı`, `text=True` alt süreçte Windows `charmap` kodlamasıyla yazılamıyordu. `test_bastaki_kopya_*` bu yüzden kaldı; dört `test_migration_session` kurulumu aynı nedenle hata verdi. Alt süreç metni UTF-8'dir. `PYTHONIOENCODING` ve `PYTHONUTF8` çocuk ortamına konur. `psql` çağrısı `PGCLIENTENCODING=UTF8` alır.

`test_sandbox_*` kurulum kopyası laboratuvar ağacındaki kilitli dosyada `shutil.Error` verdi. Kopya `lab`, yedek ve `*.log` adlarını almaz. Paylaşım ihlali veya izin hatası olan tek dosya kopyayı düşürmez.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 186 geçti, 0 kaldı, 4 atlandı. Toplam 190.

Atlananlar geçti sayılmaz. Bu paket Windows'ta yeniden prova edilmedi: `Baslat` sonrası `rabbit.pid`, `base\log`, `guest` silinmesi, `connection.env`, teslimat ve `Durdur`'un 41790 `epmd` sürecini yabancı `epmd`'ye dokunmadan kapatması operatör makinesindedir.
