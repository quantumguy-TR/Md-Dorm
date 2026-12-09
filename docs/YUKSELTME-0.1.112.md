# MDORM 0.1.112.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.111 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Windows'ta eski sürüm kanıtı

8741'i dinleyen süreç, venv başlatıcısının başlattığı taban yorumlayıcıdır. `ExecutablePath` çoğu kurulumda `C:\Program Files\Python312\python.exe` olur ve `\.venv\` içermez. Sürüm bu yoldan çıkarılmaz. Çalışma dizinine bakılmaz.

Kanıt komutları:

```powershell
Get-NetTCPConnection -LocalPort 8741 -State Listen
Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=<OwningProcess>"
Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=<app.pid>"
Get-Content -LiteralPath <eski kök>\.venv\pyvenv.cfg
```

Dinleyen kaydın `ParentProcessId` değeri `app.pid` olmalıdır. `app.pid` sürecinin `ExecutablePath` değeri, tam yol olarak `<eski kök>\.venv\Scripts\python.exe` olmalıdır. Karşılaştırma `GetFullPath`, büyük-küçük harf duyarsız eşleşme ve ayırıcı birleştirme kullanır. Dosya varsa 8.3 adı `(Get-Item).FullName` ve `GetLongPathName` ile uzatılır. Önek, sonda ayırıcıyla kurulur: `MDORM-0.1.100` ile `MDORM-0.1.1000` aynı sayılmaz.

Dinleyen çocuğun `ExecutablePath` değeri, `pyvenv.cfg` içindeki `home` altındaki `python.exe` ile aynı olmalıdır. Dinleyen süreç doğrudan venv `python.exe` ise o da kabul edilir.

`0.0.0.0`, `::` ve `[::]` tüm arabirimlerdir; manifestteki `192.0.2.1` ile aynı dinleme sayılır. Başka bir özel adres sayılmaz.

Sürüm diskten okunmaz. HTTPS `/v1/health` gövdesindeki `surum` alanı beklenen eski sürüm olmalıdır. Alan doluysa ve farklıysa süreç yeni sürümdür; geri alma çıkış 3 verir. 0.1.100 ağ açıklığında kimliksiz çağrıya `surum` yazmaz; gövde `durum=hazir` ise sürüm kanıtı süreç zinciridir. Yeni sürüm `surum` döndürürse uyuşmazlık reddedilir.

`--app-dir` eklenmedi. 0.1.100 `serve` bilinmeyen argümanı reddeder ve süreç açılmaz. Komut satırı tek kanıt değildir.

Bu paketten sonra gerçek Windows BPCLM provası yukarıdaki komutlarla yapılır.

## Kirli ortam

`mdorm_saglik_geri` kaydı varsa çıkış 1 ve salt okuma maskeli denetim. Tetik kaldırılmaz, satır silinmez.

## Kabul edilen iniş farkı

Yayımlanmış göç dosyaları 0.1.108 baytındadır. Canlı düzende head'den `0032` inişi `mdorm_rol_var(text, text)` işlevini ve yetki metnini bırakır. `pgcrypto` da kalır; yayımlanmış `0035` inişi uzantıyı düşürmez. `0038` inişi temiz `0038` kurulumundan yalnız 8 argümanlı `mdorm_altin_onay` üzerinde PUBLIC EXECUTE kalkması kadar ayrılır. Bu, yayımlanmış `0039` iniş gövdesidir.

Döngüsel `GRANT OPTION` ön denetimi yedek, prova ve ACL dosyası yazılmadan önce çalışır. Döngü varsa çıkış 1. CASCADE yoktur.

Uzantı anlık görüntüsündeki SHA-256 bir özettir. DPAPI veya HMAC ile korunmaz. Bu kabul edilen risktir.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 449 geçti, 0 kaldı, 0 hata, 1 atlandı, 450 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
