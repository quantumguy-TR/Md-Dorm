# 0.1.15 Windows prova planı

Bu dosya yapılacak işi yazar. Aşağıdaki adımların hiçbiri bu sürüm için çalıştırılmadı ve geçti sayılamaz. Hedefe bağlanılmadı. 0.1.11 kopya provası bu akışın kanıtı değildir. 0.1.14 kod kapısı bu Windows adımlarının yerine geçmez.

Canlı yükseltme, bağımsız inceleme ve bu prova bitmeden onaylı sayılmaz.

## Dar hazırlık, yükseltme değil

`Goc-MDORM.ps1` Alembic'ten hemen önce, yalnız seçilen hedef veritabanında, `mdorm_bootstrap` ile `mdorm_attest_cluster` işlevini kurar. İşlev boolean döndürür, dizini yazdırmaz. `EXECUTE` yalnız `mdorm_owner` içindir. `mdorm_app` ve `PUBLIC` çalıştıramaz.

Bu adım `ALTER ROLE` değildir. `CREATEDB`, `CREATEROLE`, süper kullanıcı, `pg_read_all_settings` veya `pg_read_all_data` eklenmez. Bootstrap parolası `secrets\mdorm-dev.env` içinde yoksa betik durur. Sahip bağlantısına geri düşülmez. Sır ekrana ve argümana yazılmaz.

## Sandbox

1. Paket özetini doğrula. Stage yalnız kullanıcı çalışma alanında ayrı kalsın.
2. Sahip URI'sine `?dbname=` veya `?port=` eklenmiş göç durmalı. Yanlış veritabanında tablo oluşmamalı.
3. Olmayan dosyanın üstündeki junction başlatmayı ve geri almayı durdurmalı. Kardeş yol ve gerçek 8.3 kısa ad reddedilmeli.
4. Kendi kopya `.venv` ile geçici geri döngü portunda API açılıp kapanmalı. Taban Python çocuğu komut, ebeveyn ve FILETIME ile seçilmeli.
5. Port 8000 ve PID 3884 seçilmemeli. Proje PostgreSQL bu denemede durmamalı.

## Canlı geçiş, ayrı onaydan sonra

1. API kimliğini yeniden oku. `-ApiOnly -LegacyTransition` yalnız doğrulanan API süreçlerini kapatsın.
2. Şifreli son yedek alınsın. Yeni `mdorm_restore_` kopyasına aç. Adın içinde `mdorm_dev` olmasın.
3. `Goc-MDORM.ps1 -Mod klon -Database <kopya>` sahip ön kontrolünde `data_directory` okumamalı. Tanık yalnız bu kopyada kurulmalı. Alembic aynı sahip oturumunda veritabanı, adres, port ve tanık boolean'ı doğrulamadan DDL çalıştırmamalı. Yanlış küme, port, URI veya dizin reddedilmeli. Göçten sonra sahip `current_setting('data_directory')` hâlâ reddedilmeli.
4. Kaplama envanteri ve geri alma aynı yol kapısını kullansın.
5. `Baslat-MDORM.ps1` çalışan kümeyi yeniden başlatmadan API'yi açsın.
6. Yeni iş yazımı açılmadan salt okunur kabul. Yazım sonrası otomatik geri dönüş kayıpsız değildir.

Bu listenin hiçbir maddesi 0.1.15 için geçti işaretlenemez.
