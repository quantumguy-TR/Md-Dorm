# 0.1.13 Windows prova planı

Bu dosya yapılacak işi yazar. Hedefe bağlanılmadı. 0.1.11 kopya provası ve 0.1.12 delta incelemesi bu akışın kanıtı değildir.

Canlı yükseltme, bağımsız inceleme ve bu prova bitmeden onaylı sayılmaz.

## Sandbox

1. Paket özetini doğrula. Stage yalnız kullanıcı çalışma alanında ayrı kalsın.
2. Parametresiz `Goc-MDORM.ps1` yazmadan durmalı.
3. `-Mod ilk` onaysız durmalı. `-Mod klon -Database mdorm_dev` durmalı.
4. Kendi kopya `.venv` ile geçici geri döngü portunda API açılıp kapanmalı. Taban Python çocuğu yalnız komut, ebeveyn ve FILETIME ile seçilmeli.
5. `pgdata` yeniden ayrıştırma noktası başlatmayı, göçü ve geri almayı durdurmalı. Kardeş yol ve 8.3 kısa ad reddedilmeli.
6. Port 8000 ve PID 3884 seçilmemeli. Proje PostgreSQL bu denemede durmamalı.

## Canlı geçiş, ayrı onaydan sonra

1. API kimliğini yeniden oku. `-ApiOnly -LegacyTransition` yalnız doğrulanan API süreçlerini kapatsın.
2. Şifreli son yedek canlı veritabanından alınsın.
3. Yeni `mdorm_restore_` kopyasına aç. Adın içinde `mdorm_dev` olmasın.
4. `Goc-MDORM.ps1 -Mod klon -Database <kopya>` göçten önce `current_database()`, port ve `data_directory` ile URL'yi karşılaştırsın. Uyuşmazsa Alembic çalışmamalı.
5. Kaplama `eklenen.txt` ve `degisen.txt` yazsın. Geri alma yalnız bu envanter ve yeniden ayrıştırma kontrolü ile olsun.
6. `Baslat-MDORM.ps1` çalışan kümeyi yeniden başlatmadan API'yi açsın.
7. Yeni iş yazımı açılmadan salt okunur kabul. Yazım sonrası otomatik geri dönüş kayıpsız değildir.
