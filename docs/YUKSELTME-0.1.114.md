# MDORM 0.1.114.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.113 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## BPCLM provası

Önce salt okuma. Anahtar yazdırılmaz.

```powershell
Read-MdrmKeyBytes -Path $anahtar -Ham | Out-Null
```

Bu çağrı çıkış vermeden dönerse resmi adımlar şunlardır. Yedek, sonra prova.

```powershell
.\Yedek-Veritabani.ps1 -RuntimeRoot $kok -PgRoot $pg -Database mdorm_dev -AnahtarDosyasi $anahtar -SonucDosyasi $sonuc
.\Prova-Yerinde.ps1 -Uygula -RuntimeRoot $kok -PgRoot $pg -BackupFile $yedek -CopyName mdorm_restore_prova -AnahtarDosyasi $anahtar -ProvaDosyasi $prova
```

## Stdin

Yönlendirilmiş stdin tek yardımcıdan geçer: `Start-MdrmStdinProcess`. Yardımcı `Process.StandardInput.BaseStream` üzerine ham bayt yazar. Metin yazıcısı kullanılmaz. Konsol giriş kodlaması ataması başarısız olursa hata yutulmaz.

0.1.113 JSON girişini düzeltmişti. `Invoke-MdrmByteProcess` ve `Invoke-MdrmKeyProcess` hâlâ eski yazıcıyı kullanıyordu. BOM'lu PowerShell 5.1 konsolunda yedek anahtarının başına `EF BB BF` ekleniyor, anahtar 35 bayt görünüyor ve yedek çıkış 1 veriyordu.

İkinci savunma: `coz_anahtar` yalnız baştaki tam `EF BB BF` dizisini atar, sonra uzunluğu denetler. 32 bayt ve BOM artı 32 bayt geçer. BOM artı 31 bayt ve 33 bayt reddedilir.

Boş stdin artık JSON sayılmaz. `read_json_stdin` `stdin bos. JSON okunmadi.` der. Yalnız BOM da açık hata verir.

## Süreç zamanı

`CreationDate` Kind belirsizse yerel duvar saatidir ve UTC'ye çevrilir. DMTF dizesindeki sapma aynen kullanılır. UTC'nin doğusunda yerel saat UTC sanılıp dosya reddedilmez. `app.pid` yazılma zamanı başlatıcıdan en çok 2 saniye önce olabilir.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 457 geçti, 0 kaldı, 0 hata, 1 atlandı, 458 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
