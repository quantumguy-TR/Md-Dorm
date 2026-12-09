# MDORM 0.1.91.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 91 madde kabulü değildir. Head `0026_butce_satir` durur. Yeni göç dosyası yoktur. Canlı çağrı yoktur.

0.1.90 durur. Bu paket Geri yolunu düzeltir. Tamamla 0.1.90'daki gibi kalır.

## Geri

`-OncekiManifest` verilmezse manifesto kendi üzerine kopyalanmaz. Eski `02_grant_app.sql` işaret satırı taşımasa da yetki satırları okunur. `0.1.1.dev0` ve `0.1.3.dev0` önceki canlı manifestosu kabul edilir. Manifesto yalnız veritabanı eşitlemesi bittikten sonra yazılır. Başarısız Geri yerinde bayrağını silmez. Sağlık 200 ve `0.1.3.dev0` gelmezse çıkış 1 ve `KALDI`.

Geri, `-BackupFile` boşsa `backup\yerinde-onceki-yedek.json` kaydını kullanır. Bu kayıt yükseltmenin göçten önce aldığı yedektir.

## Bölünmüş kesim (17 Kasım 2026)

Kod `0.1.3`, `mdorm_dev` başı `0026_butce_satir`, manifesto `yerinde_yukseltme=true`, 8741 kapalı, PostgreSQL 55432 çalışıyor. PowerShell 5.1. Resmi göç öncesi yedek 15:00:42 dosyasıdır. Paket zip'i açılmış kök `$paket` olur. Anahtar `C:\Operator\MDORM-STAGE\secrets\backup.key`. Onay cümlesi `MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741`.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.91-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$yedek = "C:\Operator\MDORM-DEV\backup\db-20261117040042.dump.aes"
$yedekSha = "d5b5ffc9f4df465f7d5e24feaf71fe940398b749de961f5bee1b4cec37f81f99"
```

0003 göç öncesi yedeği geri alıp 0.1.3'ü başlatmak:

```powershell
& "$paket\deploy\windows\Kurtar-Bolunme.ps1" -Mod Geri -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -AnahtarDosyasi $anahtar -OnayMetni $onay -BackupFile $yedek -YedekSha256 $yedekSha
```

`-BackupFile` verilmezse aynı betik `backup\yerinde-onceki-yedek.json` dosyasını okur. 0.1.90 yükseltmesi bu kaydı yazmadığı için bu kesimde dosya açık verilmelidir.

0.1.91 kaplamasını ve Windows tekerlek deposundan sanal ortamı tamamlayıp yeni sürümü başlatmak (şema 0026 kalır):

```powershell
& "$paket\deploy\windows\Kurtar-Bolunme.ps1" -Mod Tamamla -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -AnahtarDosyasi $anahtar -OnayMetni $onay
```

Sağlık 200 ve beklenen sürüm gelmezse çıkış 1'dir. Tamamla başarıda `kaplama-kok.txt` silinir. İki komuttan yalnız biri çalıştırılır.

## Tekerlek

`deploy/wheelhouse` Python 3.12 `win_amd64` kümesidir. `tzdata` ve `colorama` Windows belirteçli bağımlılıklardır ve depodadır. Özet `SHA256SUMS`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, çıkış 0: 365 geçti, 0 kaldı, 0 hata, 1 atlandı, 366 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
