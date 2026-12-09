# MDORM 0.1.96.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0028_kural_karar` durur. Canlı çağrı yoktur.

0.1.95 durur. Çıkış kodu: 0 yalnız gerçek başarı. Çıkış 1 durdurma sonrası port 8741 doluysa yükseltme başlamadı; mesaj kurulu sürümü yazar. Çıkış 2 geri alındı ve eski sürüm ayakta. Çıkış 3 geri alma da başarısız.

## 0.1.90 kurulumundan 0.1.96

PowerShell 5.1. Sıra bozulmaz: taze resmî yedek, yeni paketin provası, yükseltme, doğrulama. 24 saat yedeğin dosya zamanıdır. 24 saatten eski yedekle prova reddedilir. `-Tamamla` tek başına prova yazamaz. Klon göçü yeni paketin kodu ve Alembic'i ile koşar. `yerinde-prova.json` yalnız klon hedef head'e varınca yazılır; klonun gerçek Alembic sürümü, paket özeti ve yedeğin adı, özeti ve zamanı içindedir. `Yukselt-Canli` prova paket özeti ve head uyuşmazsa başlamaz.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.96-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$kopya = "mdorm_restore_096"
$prova = "C:\Operator\MDORM-DEV\backup\yerinde-prova.json"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.surum -ne "0.1.96.dev0") { throw "Dogrulama kaldi" }
```

Çıkış 0 sağlıkta yeni sürümdür. Çıkış 1 port 8741 durdurmadan sonra doluysa yükseltmenin başlamadığı durumdur; mesajdaki sürüm kurulu sürümdür. Çıkış 2 eski sürümün ayakta kaldığı geri almadır. Çıkış 3 geri almanın da kaldığı durumdur.

## Tekerlek

`deploy/wheelhouse` Python 3.12 `win_amd64` kümesidir. Özet `SHA256SUMS`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede koşulur; önceki koşulardan kalan veritabanı kullanılmaz. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 381 geçti, 0 kaldı, 0 hata, 1 atlandı, 382 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
