# 0.1.12 Windows prova planı

Bu dosya yapılacak işi yazar. Bu oturumda hedefe bağlanılmadı. 0.1.11 kopya provası bu yeni akışın kanıtı değildir.

Canlı yükseltme, bağımsız inceleme ve aşağıdaki prova bitmeden onaylı sayılmaz.

## Sandbox, canlı süreçlere dokunmadan

1. Paket özetini doğrula. Stage yalnız `C:\Operator` altında ayrı bir klasör olsun.
2. Kendi kopya `.venv` ile API'yi geçici geri döngü portunda aç. Dinleyicinin yürütülebilir dosyası taban Python olsa bile durdurma planı yalnız o başlatıcı ve çocuğu seçmeli.
3. `app.started` olmayan denemede, `-LegacyTransition` olmadan kimse seçilmemeli.
4. Kanıtlı `-LegacyTransition -ApiOnly` yalnız o deneme süreçlerini durdurmalı. FILETIME ikinci okumada değişirse kimse durmamalı.
5. Port 8000 ve PID 3884 seçilmemeli. Proje PostgreSQL bu denemede durmamalı.
6. Yeniden ayrıştırma noktası ve gerçek 8.3 kısa adı yine reddedilmeli.

## Canlı geçiş, ayrı onaydan sonra

1. API kimliğini yeniden oku. Pid dosyasındaki sayı tek başına yetmez.
2. `-ApiOnly -LegacyTransition` ile yalnız doğrulanan API süreçlerini kapat. `pg_ctl stop` çağrılmamalı.
3. API yazımı durduktan sonra canlı `mdorm_dev` için şifreli son yedek al.
4. Yeni `mdorm_restore_` kopyasına aç. Adın içinde `mdorm_dev` olmasın.
5. `Goc-MDORM.ps1 -Mod klon -Database <kopya>` yalnız o kopyada göç ve yetki versin. `current_database()` kopyayı göstermelidir.
6. Kod kaplaması `eklenen.txt` ve `degisen.txt` yazsın. Geri alma yalnız bu envanter olsun.
7. `Baslat-MDORM.ps1` çalışan kümeyi yeniden başlatmadan API'yi açsın.
8. Yeni iş yazımı açılmadan salt okunur kabul. Yazım kabul edildikten sonra otomatik geri dönüş kayıpsız değildir.
