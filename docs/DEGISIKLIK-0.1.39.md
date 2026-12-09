# MDORM 0.1.39.dev0 değişiklik notu

0.1.38 paketinin üzerine küçük bir düzeltmedir. DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur.

## Windows RabbitMQ beklemesi

0.1.35 provasında broker `127.0.0.1` üzerinde kalktı, `rabbitmqctl wait` düştü. `connection.env` yazılmadı, `guest` silinmedi, teslimat denemesi atlandı. `cmd /c` tırnakları beklemeye argüman bırakmıyordu. Bekleme artık `/d /s /c` ile `rabbitmqctl --timeout 90 wait` çağırır. Pid dosyası `RABBITMQ_PID_FILE` ile aynı yoldur. Düğüm adı `mdormlab@127.0.0.1` kalır. Çocuk süreç `ERLANG_HOME`, `RABBITMQ_BASE`, `HOME`, `HOMEDRIVE`, `HOMEPATH` ve `USERPROFILE` alır. Çerez laboratuvar, taban ve sır klasöründedir; betikte ve günlükte yazılmaz. Başarısızlık düğüm, pid yolu, epmd, amqp, çıkış kodu ve günlük kuyruğunu söyler. `list_users` içinde `guest` duruyorsa `connection.env` yazılmaz.

## pg_ctl

Laboratuvar testleri `pg_ctl start` çıktısını boruya alıyordu. Windows postmaster boruyu devralınca çağrı dönmüyordu. `start_postgres` stdout, stderr ve stdin'i kapatır, `-l` günlük verir ve 90 saniye zaman aşımı koyar. Windows'ta `CREATE_NO_WINDOW` ve yeni süreç grubu kullanılır. Zaman aşımı testi bitirir; takılı süreç paketi tutmaz.

## 0.1.38 artıkları

Token sır dosyasının ACL bakışı sayısal GenericRead haklarını okuma sayar: `-2147483648` ve `1179785`. Salt yazma ve Deny sayılmaz. `sozlesme_turu` istendiyse ve temsil kaydının sözleşme türü boşsa yetki `SOZLESME_TURU` ile kapanır. Tür istenmezse boş satır bu nedenle kapanmaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 182 geçti, 0 kaldı, 4 atlandı. Toplam 186.

Atlananlar geçti sayılmaz. Windows provası bu pakette yeniden koşulmadı: `Baslat` beklemesi, `guest` silindikten sonra `connection.env`, yedi `pg_ctl` testinin bitmesi ve gerçek `Get-Acl` / `icacls` hâlâ operatör makinesindedir.
