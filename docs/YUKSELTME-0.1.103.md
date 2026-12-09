# MDORM 0.1.103.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0035_karar_oturum` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.102 durur. Çıkış kodu: 0 yalnız gerçek başarı. Çıkış 1 yükseltme başlamadı. Çıkış 2 geri alındı ve eski sürüm ayakta. Çıkış 3 geri alma da başarısız.

## Karar oturumu

Onaylayan kimliği fonksiyon parametresi değildir. Uygulama, imzalı istek bağlar; imza sahip tablosundaki biletten doğrulanır. Uygulama rolü bu tabloyu okuyamaz. Öneri `RED` ise yalnız `RED` onaylanır. `eksik_kimlik` yeni kayda veya bağa gitmez. `YENI` ve `BAGLA` hedefi kapsam içindeki gerçek partidir. Her karar aynı işlemde denetim satırı yazar. `MDORM_KARAR_BILET` DEV varsayılanı canlıda kabul edilmez.

## Yetki ve geri alma

`02_grant_app.sql` katalog tablolarını da kapsar: `alan_karti`, `oznitelik_tanimi`, `oznitelik_deger`, `kural_ailesi`, `olay_katalogu`, `kci_kimlik`, `katalog_bosluk`. Prova, yeni paketin bu dosyasını klona uygular. Sağlık ucu bu tablolar uygulama rolüyle okunmuyorsa `hazir` dönmez; `503` ve `GRANT_EKSIK` döner.

0.1.100'e geri dönüşte de aynı güvenlik ağı kullanılır. Geri alma, var olan tablolara göre daraltılmış `02_grant_app.sql` dosyasını yeniden uygular. Parti veya katalog tablosu okunamıyorsa çıkış 2 yazılmaz, çıkış 3 kalır. Eski 0.1.100 yetki dosyası katalog tablolarını saymaz. Şema 0.1.100'e döndüyse bu paket dosyası daraltılarak eksik `SELECT` yetkisini geri verir. Sağlık `hazir` değilse servis açılmış sayılmaz.

## İçe aktarma

`-Kok` ve `-OturumSahibi` zorunludur. Varsayılan profil yolu yoktur. Yönetici hesabı reddedilir. `gelen` klasörü ve dosya yeniden ayrıştırma noktasıysa içerik okunmaz.

```powershell
& "C:\Operator\MDORM-STAGE\MDORM-0.1.103-dev\deploy\windows\Ice-Aktar-AltinAday.ps1" -Dosya "C:\Operator\MDORM-DEV\gelen\aday.csv.dpapi" -Kok "C:\Operator\MDORM-DEV" -OturumSahibi "mdorm.operator"
```

## 0.1.102 kurulumundan 0.1.103

PowerShell 5.1. Sıra: taze resmî yedek, yeni paketin provası, yükseltme, doğrulama.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.103-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$kopya = "mdorm_restore_103"
$prova = "C:\Operator\MDORM-DEV\backup\yerinde-prova.json"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.103.dev0") { throw "Dogrulama kaldi" }
```

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede koşulur. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 412 geçti, 0 kaldı, 0 hata, 1 atlandı, 413 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
