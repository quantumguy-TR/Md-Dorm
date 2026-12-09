# MDORM 0.1.105.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0037_karar_kume` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.104 durur. Çıkış kodu: 0 yalnız gerçek başarı. Çıkış 1 yükseltme başlamadı. Çıkış 2 geri alındı, eski sürüm ayakta ve uygulama rolü var olan kritik tabloları okur. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket`, `$profil` ve `$anahtar` operatörün verdiği yollardır. Betik bunları profil dizininden doldurmaz. Örneklerde kullanıcı profil yolu yoktur.

## Geri alma yetkisi

`0033`, `0035` ve `0036` göç hatası, DEV sabiti bilet ve sağlık zaman aşımı geri almayı açar. Daraltılmış yetki paket dosyasına yazılmaz. Çalışma dosyası `$kok\backup\yerinde-geri-yetki.sql` olur. Resmi `psql` bu dosyayı sahip bağlantısıyla uygular. Ardından uygulama rolü kritik tablolarda `SELECT` doğrulanır. Doğrulama geçer ve eski sürüm sağlıkta `hazir` ise çıkış 2'dir. Paket özeti değişmediği için aynı paketle ikinci deneme `Kaynak özeti uyuşmuyor` demez.

## Karar ve bilet

Onay gövdesinde `karar` yalnız `ONAY` veya `RED` olabilir. Başka her değer `422` döner. Aynı kural veritabanı fonksiyonundadır. Karar anahtarı `sir\karar.bilet` dosyasındadır. Windows'ta ACL diğer sırlarla aynıdır: devralma kapalı, yalnız çalışan kullanıcı, SYSTEM ve Yöneticiler. Yazımdan sonra ACL doğrulanır.

Ağ açıkken kimliği olmayan sağlık yalnız `{"durum":...}` döner. `BILET_EKSIK` yerel veya yetkili çağrıya kalır.

## 0.1.104 kurulumundan 0.1.105

PowerShell 5.1. Sıra: taze resmî yedek, yeni paketin provası, yükseltme, doğrulama.

```powershell
& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.105.dev0") { throw "Dogrulama kaldi" }
```

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede koşulur. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 421 geçti, 0 kaldı, 0 hata, 1 atlandı, 422 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
