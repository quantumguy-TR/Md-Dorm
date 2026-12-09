# MDORM 0.1.59.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Yeni göç yoktur. Head `0021_lokasyon` durur. Zincir `0001_wp00` … `0021_lokasyon`. `DELETE` yetkisi yoktur. Canlı komutlar aşağıdaki bloktan kopyalanır. Betikler paket kökünden çalışır. Runtime ve PG kökü ikisi de `C:\Operator\MDORM-DEV` dir. Port `8741`. Veritabanı `mdorm_dev`.

Geri alma yedeği yeni bir veritabanına yükler. `pg_restore` 0 dönmezse veya tablo ve satır özeti `ESIT` değilse sonuç `KALDI` olur, canlı ad değişmez, 0.1.3 kopyası başlatılmaz. Şifresiz döküm silinir.

HSTS `max-age=31536000; includeSubDomains` olur. Kapsamı boş lokasyon ve organizasyon kodlarını yalnız `tum` / `tum` görür. Atama `POST /v1/bos-kapsam/{tur}/{row_id}` ve `POST /v1/approvals/{task_id}/decision` yolundadır.

## Canlı geçiş

PowerShell 5.1. Blok sırayla kopyalanır. `Goc` satırındaki boş kapsam sayıları ve kodları prova JSON'una yazılır. Kişi alanı yazılmaz. Onay metni aynen durur.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.59-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$python = "C:\Operator\MDORM-DEV\.venv\Scripts\python.exe"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\GeriYukle-Kopya.ps1" -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName mdorm_restore_canli59
$provaDosya = Join-Path $kok "backup\yerinde-prova.json"
& "$paket\deploy\windows\Goc-MDORM.ps1" -Mod klon -Database mdorm_restore_canli59 -RuntimeRoot $kok -PgRoot $kok -ProvaDosyasi $provaDosya
$yazilan = Get-Content -LiteralPath $provaDosya -Raw | ConvertFrom-Json
$prova = @{
  yedek_sha256 = (Get-FileHash -LiteralPath $yedek.FullName -Algorithm SHA256).Hash.ToLower()
  alinan = [DateTimeOffset]::UtcNow.ToString("o")
  veritabani = "mdorm_restore_canli59"
  alembic = "0021_lokasyon"
  goc = $true
  bos_kapsam = $yazilan.bos_kapsam
}
$prova | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $provaDosya -Encoding utf8

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $provaDosya -OnayMetni $onay
& "$paket\deploy\windows\Sertifika-MDORM.ps1" -SunucuAdi MDORM-SUNUCU -LanIp 192.0.2.1
& "$paket\deploy\windows\Ilk-Yonetici.ps1" -InstallRoot $kok -Kullanici yonetici
& "$paket\deploy\windows\AgaAc-MDORM.ps1" -InstallRoot $kok -DinlemeAdresi 192.0.2.1 -IzinliAg 192.0.2.0/24 -Program $python
```

`Goc` boş kapsam sayısını ve kodlarını prova JSON dosyasının `bos_kapsam` alanına yazar. `Yukselt-Canli` aynı alanı bu dosyaya yeniden yazar. Sayı, kod listesinin uzunluğuyla aynı olur. Kişi alanı yazılmaz.

Sertifika `MDORM-SUNUCU`, `192.0.2.1`, `127.0.0.1` ve `$env:COMPUTERNAME.$env:USERDNSDOMAIN` değerini SAN'a yazar. Ek ad `-DnsAdi`, ek adres `-IpAdresi` ile verilir.

## Geri alma

Sağlık düşerse `Yukselt-Canli` geri almayı kendisi çağırır ve uygulamayı başlatmaz. Elle geri alma:

```powershell
$onceki = Join-Path $kok "backup\yerinde-onceki-manifest.json"
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -YerindeGeriAl -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -BackupFile $yedek.FullName -OncekiManifest $onceki -OnayMetni $onay
```

Çıktı `ESIT` değilse `KALDI` durur. `pg_restore` hata verirse betik sıfırdan farklı kodla çıkar. `yerinde-geri.dump` kalmaz.

Ağı kapatmak geri almadan ayrıdır:

```powershell
& "$paket\deploy\windows\AgaAc-MDORM.ps1" -Kapat -InstallRoot $kok -DinlemeAdresi 192.0.2.1 -IzinliAg 192.0.2.0/24 -Program $python
```

Yerinde yükseltme güvenlik duvarına, PATH'e, hizmete ve kayıt defterine kendiliğinden dokunmaz. `C:\TEMP` kullanılmaz. Anahtar yazdırılmaz.
