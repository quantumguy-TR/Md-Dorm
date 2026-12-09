# 0.1.14 Windows prova planı

Bu dosya yapılacak işi yazar. Hedefe bağlanılmadı. 0.1.11 kopya provası bu akışın kanıtı değildir.

Canlı yükseltme, bağımsız inceleme ve bu prova bitmeden onaylı sayılmaz.

## Sandbox

1. Paket özetini doğrula. Stage yalnız kullanıcı çalışma alanında ayrı kalsın.
2. Sahip URI'sine `?dbname=` veya `?port=` eklenmiş göç durmalı. Yanlış veritabanında tablo oluşmamalı.
3. Olmayan dosyanın üstündeki junction başlatmayı ve geri almayı durdurmalı. Kardeş yol ve gerçek 8.3 kısa ad reddedilmeli.
4. Kendi kopya `.venv` ile geçici geri döngü portunda API açılıp kapanmalı. Taban Python çocuğu komut, ebeveyn ve FILETIME ile seçilmeli.
5. Port 8000 ve PID 3884 seçilmemeli. Proje PostgreSQL bu denemede durmamalı.

## Canlı geçiş, ayrı onaydan sonra

1. API kimliğini yeniden oku. `-ApiOnly -LegacyTransition` yalnız doğrulanan API süreçlerini kapatsın.
2. Şifreli son yedek alınsın. Yeni `mdorm_restore_` kopyasına aç. Adın içinde `mdorm_dev` olmasın.
3. `Goc-MDORM.ps1 -Mod klon -Database <kopya>` göçten önce URI'yi sürücü semantiğiyle reddetsin. Alembic aynı oturumda `current_database()`, port, adres ve `data_directory` okumadan DDL çalıştırmamalı.
4. Kaplama envanteri ve geri alma aynı yol kapısını kullansın.
5. `Baslat-MDORM.ps1` çalışan kümeyi yeniden başlatmadan API'yi açsın.
6. Yeni iş yazımı açılmadan salt okunur kabul. Yazım sonrası otomatik geri dönüş kayıpsız değildir.
