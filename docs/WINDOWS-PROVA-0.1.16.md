# 0.1.16 Windows prova planı

Bu dosya yapılacak işi yazar. Aşağıdaki adımların hiçbiri bu sürüm için çalıştırılmadı ve geçti sayılamaz. Hedefe bağlanılmadı. 0.1.11 kopya provası bu akışın kanıtı değildir. 0.1.15 kod kapısı ve dar rol laboratuvarı bu Windows adımlarının yerine geçmez.

Canlı yükseltme, bağımsız inceleme ve bu prova bitmeden onaylı sayılmaz.

## Dar hazırlık, yükseltme değil

`Goc-MDORM.ps1` Alembic'ten hemen önce, yalnız seçilen hedef veritabanında, `deploy\sql\03_cluster_attest.sql` dosyasını `mdorm_bootstrap` ile çalıştırır. Dosya `mdorm_guard` şemasını düşürüp yeniden kurar. Eski `public` tanığı da düşer. Şema ve işlev sahibi `mdorm_bootstrap` kalır. `mdorm_owner` yalnız `USAGE` ve `EXECUTE` alır. `mdorm_app` ve `PUBLIC` almaz.

Bu adım `ALTER ROLE` değildir. `CREATEDB`, `CREATEROLE`, süper kullanıcı, `pg_read_all_settings` veya `pg_read_all_data` eklenmez. Bootstrap parolası Python sürecine konmaz. Sır yoksa betik durur. Sahip bağlantısına geri düşülmez. Sır ekrana ve argümana yazılmaz. Hata çıkışında sırlar silinir.

Alembic aynı sahip oturumunda tanık kimliğini doğrulamadan DDL çalıştırmamalı. Kimlik değiştiyse yanlış hedefe yazılmamalıdır.

## Sandbox

1. Paket özetini doğrula. Stage yalnız kullanıcı çalışma alanında ayrı kalsın. Arşiv kökü `C:\workspace` olmak zorunda değildir.
2. Sahip URI'sine `?dbname=` veya `?port=` eklenmiş göç durmalı. Yanlış veritabanında tablo oluşmamalı.
3. Olmayan dosyanın üstündeki junction başlatmayı ve geri almayı durdurmalı. Kardeş yol ve gerçek 8.3 kısa ad reddedilmeli.
4. Kendi kopya `.venv` ile geçici geri döngü portunda API açılıp kapanmalı. Taban Python çocuğu komut, ebeveyn ve FILETIME ile seçilmeli.
5. Port 8000 ve PID 3884 seçilmemeli. Proje PostgreSQL bu denemede durmamalı.

## Canlı geçiş, ayrı onaydan sonra

1. API kimliğini yeniden oku. `-ApiOnly -LegacyTransition` yalnız doğrulanan API süreçlerini kapatsın.
2. Şifreli son yedek alınsın. Yeni `mdorm_restore_` kopyasına aç. Adın içinde `mdorm_dev` olmasın.
3. `Goc-MDORM.ps1 -Mod klon -Database <kopya>` sahip ön kontrolünde `data_directory` okumamalı. Tanık yalnız bu kopyada ve `mdorm_guard` içinde kurulmalı. Sahip bu tanığı düşürememeli. Alembic aynı sahip oturumunda veritabanı, adres, port ve tanık kimliği doğrulanmadan DDL çalıştırmamalı. Yanlış küme, port, URI, dizin veya değişmiş kimlik reddedilmeli. Göçten sonra sahip `current_setting('data_directory')` hâlâ reddedilmeli.
4. Kaplama envanteri ve geri alma aynı yol kapısını kullansın.
5. `Baslat-MDORM.ps1` çalışan kümeyi yeniden başlatmadan API'yi açsın.
6. Yeni iş yazımı açılmadan salt okunur kabul. Yazım sonrası otomatik geri dönüş kayıpsız değildir.

Bu listenin hiçbir maddesi 0.1.16 için geçti işaretlenemez.
