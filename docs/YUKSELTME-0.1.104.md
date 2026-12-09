# MDORM 0.1.104.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0036_bilet_dosya` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.103 durur. Çıkış kodu: 0 yalnız gerçek başarı. Çıkış 1 yükseltme başlamadı. Çıkış 2 geri alındı, eski sürüm ayakta ve uygulama rolü var olan tabloları okur. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket` ve `$profil` operatörün verdiği yollardır. Betik bunları profil dizininden doldurmaz.

## Karar bileti

Bilet uygulama açılışında yazılmaz. Göç, ilk kurulum, prova ve yerinde yükseltme sahip bağlantısıyla `sir/karar.bilet` dosyasını üretir ve veritabanına işler. Başlatma bu dosyanın yolunu verir, sahip bağlantısını süreçten siler. Dosya kipi yalnız sahibindir. Uygulama rolü bilet satırını okuyamaz. Sabit DEV anahtarı reddedilir. Anahtar yoksa veya uyuşmazsa sağlık `503` ve `BILET_EKSIK` döner, `hazir` demez. Geri yükleme `pgcrypto` uzantısını da açar.

İmza kanonik JSON gövdesidir. Süre 120 saniyedir. Numara bir kez kullanılır. Rol adı tam eşleşir. Öneri `RED` ise yalnız `RED` onaylanır. `talep_eden` uygulama rolüyle değiştirilemez.

## Geri alma yetkisi

Geri alma, çalışma kökündeki eski yetki dosyasını değil, yeni paketin `deploy/sql/02_grant_app.sql` dosyasını var olan tablolara daraltarak uygular. `0033` göç hatası, `0035` göç hatası ve sağlık zaman aşımı bu yolu kullanır. Katalog okunuyorsa ve eski sürüm sağlıkta `hazir` ise çıkış 2'dir. Okunamıyorsa çıkış 3'tür.

## İçe aktarma

`-Kok` ve `-OturumSahibi` zorunludur. Kök, `gelen` ve ara klasör yeniden ayrıştırma noktasıysa içerik okunmaz.

```powershell
& "$paket\deploy\windows\Ice-Aktar-AltinAday.ps1" -Dosya "$kok\gelen\aday.csv.dpapi" -Kok $kok -OturumSahibi $oturum
```

## 0.1.103 kurulumundan 0.1.104

PowerShell 5.1. Sıra: taze resmî yedek, yeni paketin provası, yükseltme, doğrulama.

```powershell
& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.104.dev0") { throw "Dogrulama kaldi" }
```

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede koşulur. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 416 geçti, 0 kaldı, 0 hata, 1 atlandı, 417 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
