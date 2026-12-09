# MDORM 0.1.108.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.107 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket`, `$profil`, `$dinleme` ve `$sertifika` operatörün verdiği değerlerdir.

## Geri alma

Göçten önce uzantı listesi, yetki ve `pg_shdepend` anlık görüntüsü alınır. Geri yükleme yalnız yedeğin kendi uzantılarını kurar. Yetki `GRANT` ve `REVOKE` ile yazılır. Katalog tablosuna `UPDATE` yoktur. ACL farkı, `pg_shdepend` ACL bağı ve uzantı kümesi 0 değilse başarı denmez.

`MDORM_PG_SUPER_PASSWORD` veya geri almanın kullandığı sahip sırı yoksa yükseltme ve geri alma başlamadan çıkış 1 verir.

## Sağlık

Kimliksiz ağ çağrısı sürüm yazmaz. Geri alınan sürüm, yerel bilet veya loopback ile `surum` alanı beklenen eski sürüme eşitse sağlıklıdır. Süreç kimliği de denetlenir.

## Ağ açık kurulumda doğrulama

PowerShell 5.1 kendinden imzalı sunucuda sertifika parmak izini doğrular. Tüm sertifikalar kabul edilmez.

```powershell
$pem = Get-Content -LiteralPath $sertifika -Raw
$govde = ($pem -replace "-----BEGIN CERTIFICATE-----", "" -replace "-----END CERTIFICATE-----", "" -replace "\s", "")
$beklenen = [System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash([Convert]::FromBase64String($govde))).Replace("-", "")
[System.Net.ServicePointManager]::ServerCertificateValidationCallback = {
    param($gonderen, $sunucu, $zincir, $hata)
    if ($null -eq $sunucu) { return $false }
    $gelen = [System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($sunucu.GetRawCertData())).Replace("-", "")
    return ($gelen -eq $beklenen)
}
$bilet = (Get-Content -LiteralPath "$kok\sir\saglik.bilet" -Raw).Trim()
$saglik = Invoke-WebRequest -Uri "https://${dinleme}:8741/v1/health" -Headers @{ "X-MDORM-Yerel" = $bilet } -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.108.dev0") { throw "Dogrulama kaldi" }
```

## BP-CLM

Yükseltme sonrası 443 ve 80 yalnız okunur. 80, 443 ve 8000 üzerinde değişiklik yapılmaz.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 436 geçti, 0 kaldı, 0 hata, 1 atlandı, 437 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
