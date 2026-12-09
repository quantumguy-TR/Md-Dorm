# MDORM 0.1.115.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.114 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Klon prova canlı sır dosyasına yazmaz

`Goc-MDORM.ps1 -Mod klon` karar ve sağlık biletini canlı `sir\` altına yazmaz. Dosyalar `%TEMP%\mdorm-klon-<veritabanı>-<kimlik>` altındadır. Klon envanteri de geçici dizine gider. Canlı `app.pid` ve canlı `yerinde-prova.json` bu göçte yazılmaz.

Prova başında ve sonunda, göçün başında ve sonunda, canlı `sir\` altındaki dosyaların SHA-256 ve yazılma zamanı karşılaştırılır. Fark varsa çıkış 1: `Canli sir dizini prova sirasinda degisti`.

## Çalışan süreç

Canlı süreç 0.1.100'dür. O pakette `karar.bilet` diye bir okuma yoktur. Bilet dosyası ne başlangıçta ne istek sırasında okunur. PID 8812 bu dosyanın değişmesinden etkilenmez. Sağlık 200 kalır.

Bu pakette bilet dosyası yalnız süreç açılırken bir kez okunur ve bellekte tutulur. Her istekte yeniden okunmaz. Canlı süreç bu pakete yeniden başlatılmadan dosyayı görmez.

Gözlenen uzunluk 66, 64 onaltılık karakter ve CRLF ile uyumludur. Bu paket bileti tek LF ile 65 bayt yazar. Uzunluk, dosyanın prova öncesi gövdesi ile uyumludur. Değişen yazılma zamanı, ACL veya `chmod` denemesinin izidir.

Süreç çalışırken dursun. Yeniden başlatmayın. Canlı `sir\karar.bilet` olduğu gibi kalır. Dosya bu nottaki bir komutla yeniden üretilmez. Canlı veritabanındaki bilet, yazma `bilet_dosyaya` içinde patladığı için güncellenmemiş olmalıdır. 0.1.100 çalışmaya devam eder.

## Başarısız klon

`mdorm_restore_114` duruyor. Otomatik silinmez. İncelemeden sonra elle:

```sql
DROP DATABASE mdorm_restore_114;
```

Bu komut burada çalıştırılmaz.

## Windows ACL

`replace_private` Windows'ta `chmod` çağırmaz. Salt okunur öznitelik kalkar, sonra mevcut `icacls` yolu devralmayı keser. Var olan dosya yazılamazsa hata `WinError 5` der. Salt okunur, başka sahip veya devralınmış ACL ayırt edilir.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 459 geçti, 0 kaldı, 0 hata, 1 atlandı, 460 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
