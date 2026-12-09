# MDORM 0.1.90.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 90 madde kabulü değildir. Head `0026_butce_satir` durur. Yeni göç dosyası yoktur. Canlı çağrı yoktur.

0.1.89 durur. Bu paket `deploy/wheelhouse` içine Python 3.12 `win_amd64` tekerleklerinin tamamını koyar. Hedef `C:\Program Files\Python312` (CPython 3.12, cp312). Linux tekerlekleri `deploy/wheelhouse-linux` içindedir ve Windows kurulumunda seçilmez.

## Tekerlek deposu

`requirements.lock` satırlarının hepsi ve pip'in çözdüğü bağımlılıklar `pip download --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312` ile alınmıştır. Özet `deploy/wheelhouse/SHA256SUMS` içindedir. `Onkontrol-Venv.ps1` eksik tekerleği `Tekerlek yok: ad==sürüm (cp312 win_amd64)` diye yazar ve göç başlamaz.

## Bölünmüş kesim (17 Kasım 2026)

Kod `0.1.3`, `mdorm_dev` başı `0026_butce_satir`, manifesto `yerinde_yukseltme=true`, 8741 kapalı, PostgreSQL 55432 çalışıyor. PowerShell 5.1. Paket zip'i açılmış kök `$paket` olur. Anahtar `C:\Operator\MDORM-STAGE\secrets\backup.key`. Onay cümlesi `MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741`.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.90-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$yedek = "C:\Operator\MDORM-DEV\backup\db-20261117032149.dump.aes"
$yedekSha = "539a46eb0fe55bbdbaad171eeb6728e93b58eb56f6e917528032d73ba47ace2c"
```

0003 yedeğini geri alıp 0.1.3'ü başlatmak:

```powershell
& "$paket\deploy\windows\Kurtar-Bolunme.ps1" -Mod Geri -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -AnahtarDosyasi $anahtar -OnayMetni $onay -BackupFile $yedek -YedekSha256 $yedekSha
```

0.1.90 kaplamasını ve Windows tekerlek deposundan sanal ortamı tamamlayıp yeni sürümü başlatmak (şema 0026 kalır, göç yeniden çalıştırılmaz):

```powershell
& "$paket\deploy\windows\Kurtar-Bolunme.ps1" -Mod Tamamla -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -AnahtarDosyasi $anahtar -OnayMetni $onay
```

İki komuttan yalnız biri çalıştırılır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, çıkış 0: 361 geçti, 0 kaldı, 0 hata, 1 atlandı, 362 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
