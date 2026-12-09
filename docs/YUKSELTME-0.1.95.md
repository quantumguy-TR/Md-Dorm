# MDORM 0.1.95.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0028_kural_karar` durur. `0028` metni, mükerrer açık öneri varsa göçü durdurur ve şema `0027_nexus_dikey` kalır. Canlı çağrı yoktur.

0.1.94 durur. Çıkış kodu: 0 yalnız gerçek başarı, 2 geri alındı ve eski sürüm ayakta, 3 geri alma da başarısız.

## 0.1.90 kurulumundan 0.1.95

PowerShell 5.1. Sıra bozulmaz: taze resmî yedek, prova, yükseltme, doğrulama. Yedek son 24 saat içinde alınmış olmalıdır. Eski 17 Kasım yedeği kullanılmaz.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.95-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$kopya = "mdorm_restore_095"
$prova = "C:\Operator\MDORM-DEV\backup\yerinde-prova.json"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.surum -ne "0.1.95.dev0") { throw "Dogrulama kaldi" }
```

Çıkış 0 sağlıkta yeni sürümdür. Çıkış 2 eski sürümün ayakta kaldığı geri almadır. Çıkış 3 geri almanın da kaldığı durumdur.

## Tekerlek

`deploy/wheelhouse` Python 3.12 `win_amd64` kümesidir. Özet `SHA256SUMS`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 381 geçti, 0 kaldı, 0 hata, 1 atlandı, 382 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
