# MDORM 0.1.77.dev0 değişiklik notu

0.1.76 Windows provası kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Otomatik geri alma `pg_restore` sürecini `Invoke-MdrmNative` ile açar. Stdin kapanır. Süre dolunca alt süreç kapanır. Stderr `backup\pg-restore.log` dosyasına yazılır. Bağlantı `127.0.0.1` ve kurulumun `PGPORT` değeridir. Takas veritabanı düşürülüp ICU `tr-TR` ile yeniden açılır. `--no-owner --no-privileges` kullanılır. Yalnız takas adı ve `mdorm_dev` oturumları kapanır. Sonuç `Geri alma ESIT` cümlesidir.

`kaplama-kok.txt` geri almada silinmez. Elle geri alma aynı yolu okur. Dosya yükseltme başarı cümlesinden hemen önce silinir.

`test_powershell_baslat_kaydi_ve_durdur_tanigi` reddedilen tanıkta çıkış 2 ve JSON görür. Yasak port yine durmaz.

`Prova-Pytest` port `55432` ise bağlanmadan durur. Onaylı pin denetimi somut LAN hedefini kabul eder. Örnek `192.0.2.1:8741`.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests` iki bölümde, ikisi de çıkış 0. Bölüm A: 75 geçti, 0 atlandı, 75 toplandı. Bölüm B: 227 geçti, 6 atlandı, 233 toplandı. Birleşik: 302 geçti, 0 kaldı, 6 atlandı, 308 toplandı. Atlananlar beş göç URL'si ve RabbitMQ'dur. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
