# MDORM 0.1.76.dev0 yükseltme notu

DEV/test içindir. Üretim, UAT veya 86 madde kabulü değildir. Yeni göç yoktur. Head `0021_lokasyon` durur. Zincir `0001_wp00` … `0021_lokasyon`. `DELETE` yetkisi yoktur. Canlı komutlar aşağıdaki bloktan kopyalanır. Betikler paket kökünden çalışır. Runtime ve PG kökü birleşiktir: ikisi de `C:\Operator\MDORM-DEV`. Port varsayılanı `8741` dir. İzole prova manifestodaki uygulama portunu kullanır. İzole prova `-IzoleProva` ister. 8741, 8000, 55432, PostgreSQL portu ve geçersiz port sessizce seçilmez. Canlı yükseltme 8741'i açıkça seçer. Canlı 0.1.3 `8741` üzerindedir. Veritabanı `mdorm_dev`.

HSTS `max-age=31536000; includeSubDomains` olur. Yedek anahtarı kalıcı ortam değişkenine yazılmaz ve süreç ortamına konmaz. Dosya `C:\Operator\MDORM-STAGE\secrets\backup.key` yolundadır. Canlı yükseltme ve yerinde geri alma boş ya da örtük anahtar yolunu kabul etmez; yalnız açık `-AnahtarDosyasi` geçerlidir. Aynı yol yedek, `-Dogrula` ve otomatik geri alma boyunca taşınır. ACL sahip, SYSTEM ve yerel Administrators okur. Devralınan ACE, Users, Authenticated Users ve Everyone yoktur. Yazan ve okuyan taraf aynı kararı kullanır. Var olan dosyanın ACL'i yedekten önce onarılır. Onarım içeriği okumaz. Yeni anahtar yalnız 32 ham bayttır. Okuyucu 32 ham baytı ve sonda yalnız LF veya CRLF olabilen 64 hex karakteri kabul eder. Başka biçim reddedilir. `-Dogrula` düz metni diske yazmaz ve yalnız `ACILDI` veya `ACILMADI` basar. Değer stdin ile aktarılır, ekrana ve loga yazılmaz.


`Invoke-MdrmNative`, `Invoke-MdrmKeyProcess` ve `Invoke-MdrmPinned` dönüşü `ExitCode` ve `Text` taşır. Paketteki hiçbir betik `$LASTEXITCODE` okumaz. Windows PowerShell 5.1 fonksiyon dönüşünde eski çıkış kodunu geri koyabildiği için göç ve dış durdurma, süreç 0 dönse bile düşebiliyordu. Başarı ve düşüş yalnız dönüş nesnesindeki `ExitCode` değeridir.

`pg_ctl start` ve `Baslat` içindeki küme başlatma `Invoke-MdrmServiceStart` ile açılır. Stdout, stderr ve stdin yönlendirilmez. `pg_ctl -l` sunucu günlüğünü dosyaya yazar. Çıkış kodu başlatıcının kendi kodudur. Ardından `pg_isready` kümenin hazır olduğunu görür. Postgres çocuğu boruyu tuttuğu için kurulum rollerden ve `secrets/mdorm-dev.env` dosyasından önce durmaz.

Resmi göç başarı cümlesi `Göç başarılı` ile başlar: `Göç başarılı. Uygulama rolü kısıtlandı. Sırlar yazdırılmadı.`

`Yukselt -Plan` ve yedek özeti uyuşmazlığı `exit` çağrısını `finally` sonrasına bırakır. `PYTHONPATH` oturumda kalmaz. Kurulumun kendi `Durdur` betiği birleşik kökte `Resolve-MdrmUpgradeSplit` kullanır. `pgdata` içeren tek klasör bu yolda `Kök ayrımı kapandı` demeden durur.

`WorkingDirectory` boşsa süreç çalışma dizini değişmez ve kurulum köküne varsayılmaz. `Prova-Pytest` kurulum kökünü, `alembic upgrade head` runtime kökünü açık verir. `python -m` çağrıları `PYTHONPATH` değerini çocuk sürece verir; çağıran oturumda `PYTHONPATH` ve `PGBIN` kalmaz.

Sağlık beklemesi varsayılan 120 saniyedir. `-SaglikZamanAsimiSaniye` ile değişir. `run\app.pid` süreci ölürse bekleme hemen biter. Adres, manifesto `ag.dinleme` doluysa odur; değilse `127.0.0.1` dir.

Birleşik kökte paket dizininden çağrılan `Durdur` da `Resolve-MdrmUpgradeSplit` kullanır. Onaylı satırlar `-YerindePaket` taşır. API yalnız ve `-IncludePostgres` bu kökte çalışır. Dinleme `127.0.0.1` ya da somut bir LAN adresi olabilir. `0.0.0.0` kabul edilmez.

`Prova-Pytest -Calistir` yoksa `mdorm_test` veritabanını açar ve pytest özetini ile çıkış kodunu yazar. Parola yazdırılmaz.

`psql` NOTICE satırı ve Python uyarısı (örneğin `AuthlibDeprecationWarning`) günlüğe yazılır, sonlandırıcı hata sayılmaz. Başarı yalnız sürecin çıkış koduna bağlıdır. `ON_ERROR_STOP=1` durur. Göç düşünce manifesto `yerinde_yukseltme` yazılmaz; izole `Baslat` bu bayrak yokken açılmaz ve «Bu port kullanılamaz.» yükseltmenin tek çıktısı olmaz. Otomatik geri alma `Geri alma ESIT` cümlesini, sonraki adım düşse bile basar. `kaplama-kok.txt` kaplama geri alındıktan sonra silinir. `Ilk-Yonetici` parola dosyasını ACL ile yazar; parola konsola basılmaz. İzole `Prova-Pytest` test veritabanı adresini kurulumun `secrets/mdorm-dev.env` dosyasından, yalnız veritabanı adını `mdorm_test` yaparak türetir. Dosya yoksa prova durur. Sahte sır yazılmaz.


`netstat.exe`, `icacls.exe`, `py` ve çıplak `python`/`python3` adları çalışma dizininde aranmaz. Windows'ta önce `$env:SystemRoot\System32` tam yolu, sonra `Get-Command -CommandType Application` kullanılır. Yol içeren ad bulunamazsa PATH aranmaz. `psql`, `pg_dump`, `pg_restore`, `pg_ctl` ve `initdb` paket içi tam yoldur; çıplak ad reddedilir.


Yerinde yükseltmede uygulama portu manifestodaki porttur. Canlıda bu 8741'dir. İzole provada manifesto, `app-env` ve `Baslat` aynı izole portu taşır; 8741 bu yola yazılmaz ve izole prova 8741'i reddetmeye devam eder. Başarılı yükseltmeden sonra `yerinde_yukseltme` manifestoda kalır. Ağ kaydı açıksa süreç HTTPS dinler ve sağlık denetimi `https` kullanır. `Ilk-Yonetici` parola dosyası varken dosyanın üzerine yazmaz. Hesap zaten varsa bunu söyler ve parolayı basmaz. Hesap yoksa dosyadaki parola ile hesabı oluşturur. Veritabanı yoksa bağlantı cümlesini basmadan durur. Manifest portu yoksa 8741 varsayılmaz.


`Ilk-Yonetici` `MDORM_DATABASE_URL` ve `MDORM_AUTH_LOCAL` değerlerini çağıran oturuma yazmaz; yalnız çocuk sürecin ortamına verir. Parola girişi HTTPS olmadan açılmaz. Geri döngüdeki DEV denemesi yalnız `MDORM_AUTH_LOCAL_LOOPBACK=1` ile açılır. Canlıda HTTPS yoksa yapılandırma kapanır. Canlı manifestoda port yoksa 8741 sessiz varsayılmaz; yükseltme bu portu bir kez açıkça kaydeder. İzole başlangıçta istenen port kayıtlı portla aynı olmalıdır. HTTPS sağlık denetimi sunucu sertifikasını `mdorm.crt` parmak izine bağlar.


Sır dosyasındaki anahtarlar çağıran oturuma yazılmaz. `Goc`, `Yedek`, `GeriYukle-Kopya` ve `GeriAl` bunları `Push-MdrmCallerEnv` ile geçici alır ve `finally` içinde önceki değere döner. `MDORM_ALLOW_SYNTHETIC_OIDC` göçten sonra oturumda kalmaz.

Resmî betikler kurulumun `.venv\Scripts\python.exe` dosyasını kullanır. Kullanıcı site paketi yüklenmez. `cryptography` yoksa hata `Bagimlilik yok: cryptography` olur. Durdurma aracının pin'i bilinçli olarak `py -3.12 -P` ile kalır; runtime sanal ortamı durdurma kodunu beslemez.

Yerinde yükseltme önce 0.1.3 sürecini resmi `Durdur-MDORM.ps1` ile kapatır. Yabancı süreç sonlandırılmaz. Port 8000 ve `C:\BPCLM` altı korunur. Durdurma yalnız kurulum ağacındaki kayıtlı PID'lere uygulanır. Port 8741 ondan sonra kontrol edilir. `-Plan` yazmadan planı basar. Yedek dosyası dizin taranarak seçilmez. `Yedek-Veritabani` tam yolu ve SHA-256 değerini `-SonucDosyasi` JSON dosyasına yazar. Özet uyuşmazsa sonuç `KALDI` olur ve yükseltme başlamaz.

Göç veya kod kaplaması başlamadan hata olursa geri alma çalışmaz. 0.1.3 hâlâ dinliyorsa dokunulmaz. Durdurulduysa resmi `Baslat-MDORM.ps1 -OncekiCanli` ile 8741'de açılır ve sağlık `0.1.3.dev0` döner. Geri alma yalnız kaplama veya göç başladıktan sonradır. Sonuç `ESIT` ise aynı resmi yol 0.1.3'ü yeniden başlatır. Sonuç `KALDI` ise hiçbir süreç başlatılmaz. Anahtar çözme ve `pg_restore` zaman aşımıyla kapanır. Etkileşimli istem yoktur. Kaplama geri alınıp veritabanı tamamlanmazsa durum açık yazılır ve `-Kurtar` yolu basılır.

İki `ALTER` arasında süreç ölürse `-Kurtar` tek komutla `mdorm_old_*` adını, o yoksa tek `mdorm_swap_*` adını `mdorm_dev` yapar. Canlı ad yerindeyse dokunulmaz. Yönetici zaten varsa `Ilk-Yonetici` dosyaya ve hesaba dokunmaz. Sıfırlama `POST /v1/kullanicilar/{id}/sifre-sifirla` yolundadır.

## Canlı geçiş

PowerShell 5.1. Blok sırayla kopyalanır. Boş kapsam listesi geçerli sonuçtur: sayı 0, kodlar `[]`. Kişi alanı yazılmaz. Onay metni aynen durur.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.76-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$python = "C:\Operator\MDORM-DEV\.venv\Scripts\python.exe"

# 13 Kasım dökümü STAGE\secrets\backup.key (32 ham bayt) ile açılmaz.
# Aynı döküm CANLI 64 hex anahtar dosyasıyla açılır. İçerik yazılmaz.
# Geri alma yalnız bu geçişte alınan yeni yedeği kullanır.
& "$paket\deploy\windows\Onar-AnahtarAcl.ps1" -AnahtarDosyasi $anahtar -RuntimeRoot $kok
$sonucDosya = Join-Path $kok "backup\yedek-sonuc.json"
& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar -SonucDosyasi $sonucDosya
$reader = New-Object System.IO.StreamReader($sonucDosya, $true)
try { $sonuc = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Close() }
$yedekYol = [string]$sonuc.yol
$yedekSha = ([string]$sonuc.sha256).Trim().ToLower()
$hesap = (Get-FileHash -LiteralPath $yedekYol -Algorithm SHA256).Hash.ToLower()
if ($hesap -ne $yedekSha) { throw "KALDI. Yedek SHA uyuşmuyor. Yükseltme başlamadı." }
$acildi = & "$paket\deploy\windows\Yedek-Veritabani.ps1" -Dogrula -YedekDosyasi $yedekYol -AnahtarDosyasi $anahtar -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev
if ($acildi -ne "ACILDI") { throw "Yeni yedek ACILDI değil. Yükseltme başlamadı." }

& "$paket\deploy\windows\GeriYukle-Kopya.ps1" -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedekYol -CopyName mdorm_restore_canli76 -AnahtarDosyasi $anahtar
$provaDosya = Join-Path $kok "backup\yerinde-prova.json"
& "$paket\deploy\windows\Goc-MDORM.ps1" -Mod klon -Database mdorm_restore_canli76 -RuntimeRoot $kok -PgRoot $kok -ProvaDosyasi $provaDosya
$yazilan = Get-Content -LiteralPath $provaDosya -Raw | ConvertFrom-Json
$prova = @{
  yedek_sha256 = $yedekSha
  alinan = [DateTimeOffset]::UtcNow.ToString("o")
  veritabani = "mdorm_restore_canli76"
  alembic = "0021_lokasyon"
  goc = $true
  bos_kapsam = $yazilan.bos_kapsam
}
$utf8 = New-Object System.Text.UTF8Encoding $false
[IO.File]::WriteAllText($provaDosya, (($prova | ConvertTo-Json -Depth 6) + "`n"), $utf8)

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -Plan -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedekYol -ProvaDosyasi $provaDosya -OnayMetni $onay -AnahtarDosyasi $anahtar
& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedekYol -ProvaDosyasi $provaDosya -OnayMetni $onay -AnahtarDosyasi $anahtar
& "$paket\deploy\windows\Sertifika-MDORM.ps1" -SunucuAdi MDORM-SUNUCU -LanIp 192.0.2.1 -DnsAdi mdorm.example.local -RuntimeRoot $kok
& "$paket\deploy\windows\Ilk-Yonetici.ps1" -InstallRoot $kok -Kullanici yonetici
& "$paket\deploy\windows\AgaAc-MDORM.ps1" -InstallRoot $kok -DinlemeAdresi 192.0.2.1 -IzinliAg 192.0.2.0/24 -Program $python
# Yeni sertifika ancak yeniden başlangıçta yüklenir. PostgreSQL durmaz.
& "$paket\deploy\windows\Durdur-MDORM.ps1" -YerindePaket -RuntimeRoot $kok -PgRoot $kok
& "$paket\deploy\windows\Baslat-MDORM.ps1" -Port 8741 -Database mdorm_dev -RuntimeRoot $kok -PgRoot $kok
$crt = Join-Path $profil "MDORM-STAGE\secrets\mdorm.crt"
if (-not (Test-Path -LiteralPath $crt)) { throw "Yeni mdorm.crt yok. Pin kapanir." }
$pem = [IO.File]::ReadAllText($crt)
$govde = ($pem -replace "-----BEGIN CERTIFICATE-----", "" -replace "-----END CERTIFICATE-----", "" -replace "\s", "")
$ham = [Convert]::FromBase64String($govde)
$dosyaSha = [System.Security.Cryptography.SHA256]::Create().ComputeHash($ham)
$dosyaMetin = ([BitConverter]::ToString($dosyaSha) -replace "-", "").ToLower()
$tcp = New-Object System.Net.Sockets.TcpClient("127.0.0.1", 8741)
try {
    $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false, { param($gonderen, $sertifika, $zincir, $hata) $true })
    $ssl.AuthenticateAsClient("127.0.0.1")
    $gelen = [System.Security.Cryptography.SHA256]::Create().ComputeHash($ssl.RemoteCertificate.GetRawCertData())
    $gelenMetin = ([BitConverter]::ToString($gelen) -replace "-", "").ToLower()
    $ssl.Dispose()
} finally { $tcp.Dispose() }
if ($gelenMetin -ne $dosyaMetin) { throw "Sunucu sertifikasi dosya SHA-256 ile uyusmuyor. Eski pin kullanilmadi." }
Write-Output ("Sertifika SHA-256 uyustu: " + $dosyaMetin)
```

`Goc` boş kapsamı prova JSON dosyasının `bos_kapsam` alanına yazar. Liste boşsa sayı 0, kodlar `[]`, çıkış 0 ve grant uygulanır. `Yukselt-Canli` aynı alanı dosyaya yeniden yazar. Yükseltme kendi yeni yedeğini alır, SHA-256 değerini yeniden karşılaştırır, `-Dogrula` `ACILDI` değilse durur ve geri almayı aynı anahtar yolu ile çağırır.

AgaAc sonrası resmi `Durdur-MDORM.ps1` yalnız API'yi kapatır; `-IncludePostgres` verilmez. Ardından resmi `Baslat-MDORM.ps1` yeni sertifikayı yükler. Parmak izi bu yeniden başlangıçtan sonra, yeni `mdorm.crt` dosyasının SHA-256 özetidir. SHA-1 kullanılmaz. Eski pin yenilemede geçerli sayılmaz.

Sertifika `MDORM-SUNUCU`, `mdorm.example.local`, `192.0.2.1` ve `127.0.0.1` değerlerini SAN'a yazar. `USERDNSDOMAIN` boşsa FQDN `GetHostEntry` veya `Win32_ComputerSystem.Domain` ile okunur.


Geri alma zaman aşımı varsayılanı 600 saniyedir. Küçük izole döküm saniyeler sürer. Tam `mdorm_dev` için taban 600 saniyedir; şifreli döküm kabaca her 100 MB için 60 saniye daha ister. Daha büyük yedekte `-ZamanAsimiSaniye` büyütülür, 7200 üst sınırı geçilmez. Canlı geçişte hem `Yukselt-Canli` hem `GeriAl-Yerinde` `-ZamanAsimiSaniye` alır. Süre dolunca yalnız bu sürecin altındaki `pg_restore` kapanır. PowerShell 5.1 `Process.Kill()` alt süreçleri kesmez; Windows iş nesnesi kullanılır. PowerShell 7 `Kill($true)` ağacı keser.

`Yedek-Veritabani` ve `GeriYukle-Kopya` boş anahtar yolunu örtük STAGE dosyasına düşürmez.


Ağ kuralının TCP portu manifestodaki porttur. Canlı manifestoda bu 8741 ve kural adı `MDORM-8741-SirketAgi` olur. Port 8741 değilse gerçek kural eklenmez ve kaldırılmaz. İzole kökte `New-NetFirewallRule` çalışmaz.

## İzole kökü temiz başlatma

`Geri alma ESIT. Tablo 0, satir 0` yedeğin kendisinde tablo ve satır olmadığını söyler. Karşılaştırma yedeğe göredir ve doğrudur; şemanın `0021_lokasyon` olduğunu söylemez. 0.1.70 ve 0.1.71 otomatik geri alması izole `mdorm_dev` kümesini boş bırakmıştı. Sonraki prova o boş kümenin yedeğini alınca eşitlik yine boş küme oldu.

Yeni izole provadan önce yalnız izole kök temiz başlar. Canlı `C:\Operator\MDORM-DEV` kümesine dokunulmaz. İzole kök, manifestosu resmi `Kur-MDORM.ps1` ile yazılmış ve `pgdata` içermeyen bir kurulumdur. Küme resmi `Kur-TasinabilirPostgreSQL.ps1 -Env DEV -InstallRoot <izole kok>` ile kurulur. Kur, var olan `pgdata` üzerine yazmaz. Önceki boş yedek yeni provanın şeması sayılmaz.

## İzole prova kapanışı

Bayrak yokken resmi durdurma şunu basar: `API planı bitti. PostgreSQL durdurulmadı.` PostgreSQL yalnız `-IncludePostgres` ile, projenin kendi `pg_ctl -D` kökünde durur. İzole prova kapanırken bu bayrak verilir:

```powershell
& "$paket\deploy\windows\Durdur-MDORM.ps1" -YerindePaket -RuntimeRoot $kok -PgRoot $kok -IncludePostgres
```

## Geri alma

Kaplama veya göçten sonra sağlık düşerse `Yukselt-Canli` geri almayı çağırır. Sonuç `ESIT` ise `Baslat-MDORM.ps1 -OncekiCanli` 0.1.3'ü 8741'de açar. Sağlık gövdesindeki `surum` alanı `0.1.3.dev0` olmalıdır. Sonuç `KALDI` ise hiçbir süreç başlatılmaz. Kaplama geri alınıp veritabanı bitmezse çıktı bunu yazar ve `-Kurtar` satırını basar. Elle geri alma:

```powershell
$onceki = Join-Path $kok "backup\yerinde-onceki-manifest.json"
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -YerindeGeriAl -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -BackupFile $yedekYol -OncekiManifest $onceki -OnayMetni $onay -AnahtarDosyasi $anahtar -YedekSha256 $yedekSha
```

`KALDI` veya yarım ad değişimi:

```powershell
& "$paket\deploy\windows\GeriAl-Yerinde.ps1" -Kurtar -RuntimeRoot $kok -PgRoot $kok
```

`-Kurtar` canlı ad yerindeyse dokunmaz. Tek `mdorm_old_*` varsa onu, o yoksa tek `mdorm_swap_*` adını `mdorm_dev` yapar. Diğer veritabanı silinmez. `yerinde-geri.dump` ve `geri-*.dump` silinir.

Ağı kapatmak geri almadan ayrıdır:

```powershell
& "$paket\deploy\windows\AgaAc-MDORM.ps1" -Kapat -InstallRoot $kok -DinlemeAdresi 192.0.2.1 -IzinliAg 192.0.2.0/24 -Program $python
```

Yerinde yükseltme güvenlik duvarına, PATH'e, hizmete ve kayıt defterine kendiliğinden dokunmaz. `C:\TEMP` kullanılmaz. Anahtar yazdırılmaz.

## Test

Kurulum kökünde `Prova-Pytest.ps1` `MDORM_INSTALL_ROOT` değerini kurulum köküne koyar ve kurulumun `.venv` python'unu kullanır. Göç URL'si `mdorm_test` olmalıdır. `MDORM_MIGRATE_DATABASE_URL_OWNER` yoksa veya veritabanı kapalıysa ilgili testler açık nedenle atlanır. RabbitMQ kapalıysa laboratuvar testi atlanır. Atlama geçti sayılmaz.

```powershell
& $python -m pytest tests -q --tb=line -p no:warnings
```
