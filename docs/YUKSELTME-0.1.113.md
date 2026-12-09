# MDORM 0.1.113.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.112 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Yedek neden 0.1.100'de geçip şimdi kaldı

`Invoke-MdrmNative` gövdesi 0.1.100 ile aynıydı: `New-Object System.Text.UTF8Encoding $false` ve `StreamWriter`. `Yedek-Veritabani.ps1` o sürümde de `Invoke-MdrmPathGuard` çağırıyordu. 24 Kasım yedeği yönetici olmayan oturumda geçti çünkü o konsolun giriş kodlaması UTF-8 BOM üretmiyordu.

Bu oturum PowerShell 5.1 Desktop ve konsol girişi UTF-8. `Process.Start` yönlendirilmiş stdin yazıcısını `Console.InputEncoding` ile kurar. Bu kodlama BOM'lu UTF-8 ise boruya `EF BB BF` yazılır. `PathGuard` bunu `json.load(sys.stdin)` ile okur. `PYTHONIOENCODING=utf-8` iken hata `Unexpected UTF-8 BOM` olur. Kodlama boşsa aynı bayt JSON başlangıcı sayılmaz ve hata `Expecting value: line 1 column 1 (char 0)` olur. `Resolve-MdrmUpgradeSplit` aynı boruyu `read_json_stdin` ile ayıkladığı için o çağrılar düşmez. Yeni bir PathGuard satırı eklenmedi. Düşen, BOM'lu oturumda eski `json.load` çağrısıdır.

Düzeltme stdin'i `UTF8Encoding($false)` baytı olarak yazar ve konsol kodlamasına bırakmaz. stdin'den JSON okuyan girişler `read_json_stdin` kullanır. BOM ayıklanır. Boş giriş ve yalnız BOM açık hata verir.

## Windows kimliği Medium IL

Yükseltilmiş sürecin `Win32_Process.ExecutablePath` alanı Medium oturumda boş döner. Boşsa yol `PROCESS_QUERY_LIMITED_INFORMATION` ve `QueryFullProcessImageNameW` ile okunur. İkisi de boşsa neden `YOL_OKUNAMADI` olur. `ParentProcessId` ve `CreationDate` CIM kaydından gelir.

Dinleyenin `CreationDate` değeri başlatıcınınkinden önce olamaz. `app.pid` dosyasının yazılma zamanı da başlatıcının `CreationDate` değerinden önce olamaz. Canlı örnek: başlatıcı 08:37:07, dinleyen 08:37:08, dosya ondan sonra.

Manifest `0.0.0.0` iken yalnız `127.0.0.1` dinleyen eşleşmez. Dinleyen `0.0.0.0` veya `[::]` ise manifestteki özel adres kapsanır.

CLM bütçe günü kodda UTC günüdür. Testler `CURRENT_DATE` kullanmaz.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 454 geçti, 0 kaldı, 0 hata, 1 atlandı, 455 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
