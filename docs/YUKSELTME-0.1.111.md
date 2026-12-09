# MDORM 0.1.111.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.110 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Windows'ta eski sürüm kanıtı

Çalışma dizinine bakılmaz. `app.pid` başlatıcının kimliğidir; portu çoğu zaman alt süreç dinler.

Kanıt komutları:

```powershell
Get-NetTCPConnection -LocalPort 8741 -State Listen
Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=<OwningProcess>"
```

Dinleyen kaydın yerel adresi manifestteki dinleme adresiyle aynı olmalıdır. `OwningProcess` için `ExecutablePath`, `CommandLine` ve `ParentProcessId` okunur. `ExecutablePath` eski paket ağacının `.venv` altındadır ya da ebeveyn zinciri `app.pid` değerine ulaşır. `CommandLine` eski paket yolunu içerir. Sürüm, bu yürütülebilir dosyanın ağacındaki `mdorm\__init__.py` dosyasından okunur.

Linux'ta sürüm, sürecin `PYTHONPATH` veya bellek haritasından yüklediği paket yolundan okunur. Yalnız diskteki başka bir kopya yetmez.

Kimliksiz HTTPS sağlık `durum=hazir` döner. Sertifika parmak izi manifestteki dosyayla aynıdır.

Bu paketten sonra gerçek Windows BPCLM üzerinde prova, yukarıdaki iki komutla yapılır.

## Kirli ortam

`mdorm_saglik_geri` kaydı varsa yükseltme çıkış 1 verir ve salt okuma denetim raporu yazar. Rapor, sahte hesabın aktör olduğu `audit_log` satırlarının sıra, eylem ve maskeli nesnesidir. Ayrıntı yazılmaz.

Bu ortam 0.1.109 ile kirlenmiştir. 0.1.109 öncesi yedekten geri yükleyin ya da güvenlik incelemesi yapın. Sahte hesabın `audit_log` içindeki işlemlerini gözden geçirin.

Canlı 0.1.100 düzeninde bu denetim salt okuma `TEMIZ` döner.

## Kabul edilen farklar

Yayımlanmış göç dosyaları 0.1.108 baytındadır. `0032` inişi temiz kurulumdan yalnız `mdorm_rol_var(text, text)` satırı ve onun yetki metni kadar ayrılır. Yayımlanmış `0037` inişi bu işlevi düşürmez. Başka nesne eklenmez.

Uzantı anlık görüntüsündeki SHA-256 bir özettir. DPAPI veya HMAC ile korunmaz. Bu kabul edilen risktir: dosya, yedekle aynı dizinde durur ve izin listesi dışındaki adı yine reddeder.

Döngüsel `GRANT OPTION` zinciri CASCADE'siz kalkmaz. Yükseltme ön denetimi bunu görünce çıkış 1 verir.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 448 geçti, 0 kaldı, 0 hata, 1 atlandı, 449 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
