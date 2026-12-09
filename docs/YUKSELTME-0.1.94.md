# MDORM 0.1.94.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0028_kural_karar` olur. Göç `0028_kural_karar` açık kural önerisinde karar kimliğini tekilleştirir. Canlı çağrı yoktur.

0.1.93 durur. Bu paket inceleme bulgularını düzeltir. Yeni özellik yoktur.

## 0.1.90 kurulumundan 0.1.94

Kod `0.1.90`, şema `0026_butce_satir` veya daha yeni olabilir. Paket zip'i açılmış kök `$paket` olur. Çalışan kurulum `C:\Operator\MDORM-DEV`. Onay cümlesi `MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741`. Yedek ve prova bu kurulumda alınmış dosyalardır. Yükseltme, bayat `kaplama-kok.txt` görürse kendi yedeğini şimdiki kurulumdan alır ve veritabanına ondan önce dokunmaz.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.94-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$yedek = "C:\Operator\MDORM-DEV\backup\db-20261117040042.dump.aes"
$prova = "C:\Operator\MDORM-DEV\backup\yerinde-prova.json"
& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar
```

Başarılı yükseltmede manifesto sürümü paket sürümüdür. Sağlık 200 ve bu sürüm gelmezse geri alma önceki sürümü bekler.

## Tekerlek

`deploy/wheelhouse` Python 3.12 `win_amd64` kümesidir. Özet `SHA256SUMS`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 377 geçti, 0 kaldı, 0 hata, 1 atlandı, 378 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
