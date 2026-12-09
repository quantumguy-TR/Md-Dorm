# MDORM 0.1.60.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Yeni göç yoktur. Head `0021_lokasyon` durur. Zincir `0001_wp00` … `0021_lokasyon`. `DELETE` yetkisi yoktur. Canlı komutlar aşağıdaki bloktan kopyalanır. Betikler paket kökünden çalışır. Runtime ve PG kökü birleşiktir: ikisi de `C:\Operator\MDORM-DEV`. Port `8741` canlı 0.1.3 sürecindedir. Veritabanı `mdorm_dev`.

HSTS `max-age=31536000; includeSubDomains` olur. Yedek anahtarı ortam değişkeni olarak kalıcı yazılmaz. Dosya `C:\Operator\MDORM-STAGE\secrets\backup.key` yolundadır. ACL yalnız sahip okur. Değer ekrana ve loga yazılmaz.

Yerinde yükseltme önce 0.1.3 sürecini resmi `Durdur-MDORM.ps1` ile kapatır. Yabancı süreç sonlandırılmaz. Port 8741 ondan sonra kontrol edilir. Sağlık düşerse geri alma çalışır ve 0.1.3 kopyası başlatılmaz. `-Plan` yazmadan planı basar.

İki `ALTER` arasında süreç ölürse `-Kurtar` tek komutla `mdorm_old_*` adını, o yoksa tek `mdorm_swap_*` adını `mdorm_dev` yapar. Canlı ad yerindeyse dokunulmaz.

## Canlı geçiş

PowerShell 5.1. Blok sırayla kopyalanır. Boş kapsam listesi geçerli sonuçtur: sayı 0, kodlar `[]`. Kişi alanı yazılmaz. Onay metni aynen durur.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.60-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$python = "C:\Operator\MDORM-DEV\.venv\Scripts\python.exe"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\GeriYukle-Kopya.ps1" -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName mdorm_restore_canli60 -AnahtarDosyasi $anahtar
$provaDosya = Join-Path $kok "backup\yerinde-prova.json"
& "$paket\deploy\windows\Goc-MDORM.ps1" -Mod klon -Database mdorm_restore_canli60 -RuntimeRoot $kok -PgRoot $kok -ProvaDosyasi $provaDosya
$yazilan = Get-Content -LiteralPath $provaDosya -Raw | ConvertFrom-Json
$prova = @{
  yedek_sha256 = (Get-FileHash -LiteralPath $yedek.FullName -Algorithm SHA256).Hash.ToLower()
  alinan = [DateTimeOffset]::UtcNow.ToString("o")
  veritabani = "mdorm_restore_canli60"
  alembic = "0021_lokasyon"
  goc = $true
  bos_kapsam = $yazilan.bos_kapsam
}
$prova | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $provaDosya -Encoding utf8

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -Plan -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $provaDosya -OnayMetni $onay
& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $provaDosya -OnayMetni $onay
& "$paket\deploy\windows\Sertifika-MDORM.ps1" -SunucuAdi MDORM-SUNUCU -LanIp 192.0.2.1 -DnsAdi mdorm.example.local
& "$paket\deploy\windows\Ilk-Yonetici.ps1" -InstallRoot $kok -Kullanici yonetici
& "$paket\deploy\windows\AgaAc-MDORM.ps1" -InstallRoot $kok -DinlemeAdresi 192.0.2.1 -IzinliAg 192.0.2.0/24 -Program $python
```

`Goc` boş kapsamı prova JSON dosyasının `bos_kapsam` alanına yazar. Liste boşsa sayı 0, kodlar `[]`, çıkış 0 ve grant uygulanır. `Yukselt-Canli` aynı alanı dosyaya yeniden yazar.

Sertifika `MDORM-SUNUCU`, `mdorm.example.local`, `192.0.2.1` ve `127.0.0.1` değerlerini SAN'a yazar. `USERDNSDOMAIN` boşsa FQDN `GetHostEntry` veya `Win32_ComputerSystem.Domain` ile okunur.

## Geri alma

Sağlık düşerse `Yukselt-Canli` geri almayı kendisi çağırır ve uygulamayı başlatmaz. Elle geri alma:

```powershell
$onceki = Join-Path $kok "backup\yerinde-onceki-manifest.json"
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -YerindeGeriAl -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -BackupFile $yedek.FullName -OncekiManifest $onceki -OnayMetni $onay -AnahtarDosyasi $anahtar
```

Ad değişimi yarım kaldıysa:

```powershell
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -Kurtar -RuntimeRoot $kok -PgRoot $kok
```

Çıktı `ESIT` değilse `KALDI` durur. `pg_restore` hata verirse betik sıfırdan farklı kodla çıkar. `yerinde-geri.dump` ve `geri-*.dump` silinir.

Ağı kapatmak geri almadan ayrıdır:

```powershell
& "$paket\deploy\windows\AgaAc-MDORM.ps1" -Kapat -InstallRoot $kok -DinlemeAdresi 192.0.2.1 -IzinliAg 192.0.2.0/24 -Program $python
```

Yerinde yükseltme güvenlik duvarına, PATH'e, hizmete ve kayıt defterine kendiliğinden dokunmaz. `C:\TEMP` kullanılmaz. Anahtar yazdırılmaz.
