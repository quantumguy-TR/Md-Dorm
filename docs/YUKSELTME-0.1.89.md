# MDORM 0.1.89.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 89 madde kabulü değildir. Head `0026_butce_satir` durur. Yeni göç dosyası yoktur. Canlı çağrı yoktur.

0.1.88 durur. Bu paket yerinde yükseltmede sanal ortamı göçten önce doğrular, çalışan kümeye `pg_ctl start` basmaz ve bölünmüş kesimi kapatır.

## Sanal ortam ve sıra

Kaplama dosyaları `.venv` içine tekerlek koymaz. Göçten önce `Onkontrol-Venv.ps1`, kurulumun `.venv` python'u ile `pip install --require-virtualenv --no-index --find-links deploy\wheelhouse -r requirements.lock` çalıştırır. Ardından aynı python, paket kodunu `PYTHONPATH` ile açıp her `mdorm` modülünü içe aktarır. `bcrypt` veya başka bir dağıtım yoksa çıkış başarısızdır, göç başlamaz, veritabanı değişmez. `Baslat` içindeki `mdorm.roots` paket kökünden okunur. Uygulama sürecinin `PYTHONPATH` değeri kurulum köküdür.

Göçten sonra başlangıç düşerse otomatik geri alma, göçten önce alınan yedeği `GeriAl-Yerinde` ile geri yükler. Eklenen dizin ikinci kez silinirken yoksa bu tamamdır. `Kaplama envanteri geri alındı` cümlesi veritabanının değişmediğini söylemez.

`Baslat`, `pgdata\postmaster.pid` içindeki süreç yaşıyorsa ve veri dizini bu kurulumsa `pg_ctl start` çağırmaz. `postgres.log` açılmaz.

## Bölünmüş kesim (17 Kasım 2026)

Kod `0.1.3`, `mdorm_dev` başı `0026_butce_satir`, manifesto `yerinde_yukseltme=true`, 8741 kapalı, PostgreSQL 55432 çalışıyor. PowerShell 5.1. Paket zip'i açılmış kök `$paket` olur. Anahtar `C:\Operator\MDORM-STAGE\secrets\backup.key`. Onay cümlesi `MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741`.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.89-dev"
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

0.1.89 kaplamasını ve sanal ortamı tamamlayıp yeni sürümü başlatmak (şema 0026 kalır, göç yeniden çalıştırılmaz):

```powershell
& "$paket\deploy\windows\Kurtar-Bolunme.ps1" -Mod Tamamla -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -AnahtarDosyasi $anahtar -OnayMetni $onay
```

İki komuttan yalnız biri çalıştırılır. İkisi birden şemayı hem 0003 hem 0026 yapmaz.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, çıkış 0: 359 geçti, 0 kaldı, 0 hata, 1 atlandı, 360 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
