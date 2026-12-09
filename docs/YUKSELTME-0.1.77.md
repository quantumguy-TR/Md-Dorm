# MDORM 0.1.77.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Yeni göç yoktur. Head `0021_lokasyon` durur. Zincir `0001_wp00` … `0021_lokasyon`. `DELETE` yetkisi yoktur. Canlı komutlar aşağıdaki bloktan kopyalanır. Betikler paket kökünden çalışır. Runtime ve PG kökü birleşiktir: ikisi de `C:\Operator\MDORM-DEV`. Port varsayılanı `8741` dir. İzole prova manifestodaki uygulama portunu kullanır. İzole prova `-IzoleProva` ister. 8741, 8000, 55432, PostgreSQL portu ve geçersiz port sessizce seçilmez. Canlı yükseltme 8741'i açıkça seçer. Canlı 0.1.3 `8741` üzerindedir. Veritabanı `mdorm_dev`. Canlı PostgreSQL portu `55432` dir. `Prova-Pytest` bu portu adıyla reddeder ve bağlanmaz.

0.1.74–0.1.76 durur: `Invoke-MdrmNative` dönüşü `ExitCode` ve `Text` taşır, `pg_ctl start` borusuzdur, sağlık beklemesi varsayılan 120 saniyedir, birleşik kökte `Durdur` paket dizininden çalışır, onaylı satırlar `-YerindePaket` taşır, `0.0.0.0` kabul edilmez, `Prova-Pytest` yoksa `mdorm_test` açar.

Otomatik geri alma `pg_restore` sürecini `Invoke-MdrmNative` ile açar. Stdin kapanır, süre `-ZamanAsimiSaniye` ile kesilir, stderr `backup\pg-restore.log` dosyasına yazılır. Bağlantı `127.0.0.1` ve kurulumun kendi `PGPORT` değeridir; `inet_server_port()` bunu doğrular. Takas veritabanı düşürülüp ICU `tr-TR` şablonuyla yeniden açılır. Yükleme `--no-owner --no-privileges` kullanır. Yalnız bu takas adı ve `mdorm_dev` oturumları kapanır. Yabancı süreç seçilmez. Sonuç `Geri alma ESIT. Tablo N, satir M. Sırlar yazdırılmadı.` cümlesidir.

`kaplama-kok.txt` geri alma sırasında silinmez. Elle `GeriAl-Yerinde` aynı yolu yeniden okur. Dosya yalnız yükseltme başarı cümlesinden hemen önce silinir.

## Canlı geçiş

PowerShell 5.1. Blok sırayla kopyalanır. Anahtar yazdırılmaz. Onay metni aynen durur: `MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741`.

```powershell
$profil = "C:\Operator"
$kok = Join-Path $profil "MDORM-DEV"
$paket = Join-Path $profil "MDORM-STAGE\MDORM-0.1.77-dev"
$anahtar = Join-Path $profil "MDORM-STAGE\secrets\backup.key"
$python = Join-Path $kok ".venv\Scripts\python.exe"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
& "$paket\deploy\windows\Durdur-MDORM.ps1" -YerindePaket -RuntimeRoot $kok -PgRoot $kok
& "$paket\deploy\windows\Baslat-MDORM.ps1" -Port 8741 -Database mdorm_dev -RuntimeRoot $kok -PgRoot $kok
$dinleme = "192.0.2.1"
$pinPort = 8741
if ($dinleme -eq "0.0.0.0" -or $dinleme -eq "::" -or $dinleme -eq "*") { throw "Joker dinleme pin hedefi degil." }
$crt = Join-Path $profil "MDORM-STAGE\secrets\mdorm.crt"
if (-not (Test-Path -LiteralPath $crt)) { throw "Yeni mdorm.crt yok. Pin kapanir." }
$pem = [IO.File]::ReadAllText($crt)
$govde = ($pem -replace "-----BEGIN CERTIFICATE-----", "" -replace "-----END CERTIFICATE-----", "" -replace "\s", "")
$ham = [Convert]::FromBase64String($govde)
$dosyaSha = [System.Security.Cryptography.SHA256]::Create().ComputeHash($ham)
$dosyaMetin = ([BitConverter]::ToString($dosyaSha) -replace "-", "").ToLower()
$tcp = New-Object System.Net.Sockets.TcpClient($dinleme, $pinPort)
try {
    $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false, { param($gonderen, $sertifika, $zincir, $hata) $true })
    $ssl.AuthenticateAsClient($dinleme)
    $gelen = [System.Security.Cryptography.SHA256]::Create().ComputeHash($ssl.RemoteCertificate.GetRawCertData())
    $gelenMetin = ([BitConverter]::ToString($gelen) -replace "-", "").ToLower()
    $ssl.Dispose()
} finally { $tcp.Dispose() }
if ($gelenMetin -ne $dosyaMetin) { throw "Sunucu sertifikasi dosya SHA-256 ile uyusmuyor. Eski pin kullanilmadi." }
Write-Output ("Sertifika SHA-256 uyustu: " + $dinleme + ":" + $pinPort + " " + $dosyaMetin)
```

Onaylı pin denetimi somut LAN hedefini kabul eder. Örnek `192.0.2.1:8741`. Geri döngüde `$dinleme` değeri `127.0.0.1` olabilir. Joker adres pin hedefi değildir. SHA-1 kullanılmaz.

## İzole prova kapanışı

```powershell
& "$paket\deploy\windows\Durdur-MDORM.ps1" -YerindePaket -RuntimeRoot $kok -PgRoot $kok -IncludePostgres
```

## Geri alma

```powershell
$onceki = Join-Path $kok "backup\yerinde-onceki-manifest.json"
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -YerindeGeriAl -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -BackupFile $yedekYol -OncekiManifest $onceki -OnayMetni $onay -AnahtarDosyasi $anahtar -YedekSha256 $yedekSha
```

`KALDI` veya yarım ad değişimi:

```powershell
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -Kurtar -RuntimeRoot $kok -PgRoot $kok
```

`-Kurtar` canlı ad yerindeyse dokunmaz. `kaplama-kok.txt` bu adımda durur. Yerinde yükseltme güvenlik duvarına, PATH'e, hizmete ve kayıt defterine kendiliğinden dokunmaz. Anahtar yazdırılmaz.
