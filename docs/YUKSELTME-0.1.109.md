# MDORM 0.1.109.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.108 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket`, `$profil`, `$dinleme` ve `$sertifika` operatörün verdiği değerlerdir.

## Geri alma

Geri alınan süreç, yükseltme öncesi manifestteki dinleme adresi, şema, sertifika ve ağ açıklığı ile açılır. Sağlık aynı adrese gider.

Uzantı kümesi arşiv listesinden okunmaz. Yükseltme öncesi `pg_extension` sorgusu imzalı anlık görüntüde durur. İzin listesi `plpgsql`, `pg_trgm`, `unaccent`, `btree_gist` ve `pgcrypto` dışını reddeder.

Sahiplik (şema, tablo, fonksiyon, sequence, tip) anlık görüntüye alınır ve geri yazılır. Ham ACL metni, yetkiyi veren, `pg_shdepend` ve uzantı üyeleri birlikte eşlenir. Fark 0 değilse başarı denmez. NULL temsil, üzerinde yetki bağı yokken NULL'a döner.

## Sağlık

Ağ açıkken `GRANT_EKSIK` kodunu loopback, yerel bilet ve kimlikli istek görür. Kimliksiz uzak çağrı boş 503 döner.

0.1.100 ağ açıklığında `X-MDORM-Yerel` başlığını okumaz. Sürüm alanı oturum çereziyle gelir. Geri alma, yerel bileti bu çerez kimliği yapar ve aynı değeri başlıkta da gönderir. Gövde `surum` alanını beklenen eski sürümle eşler.

## Ağ açık kurulumda doğrulama

PowerShell 5.1 kendinden imzalı sunucuda sertifika parmak izini yalnız bu istek için kullanır ve bitince önceki geri çağrıyı yerine koyar.

```powershell
$pem = Get-Content -LiteralPath $sertifika -Raw
$govde = ($pem -replace "-----BEGIN CERTIFICATE-----", "" -replace "-----END CERTIFICATE-----", "" -replace "\s", "")
$beklenen = [System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash([Convert]::FromBase64String($govde))).Replace("-", "")
$onceki = [System.Net.ServicePointManager]::ServerCertificateValidationCallback
try {
    [System.Net.ServicePointManager]::ServerCertificateValidationCallback = {
        param($gonderen, $sunucu, $zincir, $hata)
        if ($null -eq $sunucu) { return $false }
        $gelen = [System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($sunucu.GetRawCertData())).Replace("-", "")
        return ($gelen -eq $beklenen)
    }
    $bilet = (Get-Content -LiteralPath "$kok\sir\saglik.bilet" -Raw).Trim()
    $saglik = Invoke-WebRequest -Uri "https://${dinleme}:8741/v1/health" -Headers @{ "X-MDORM-Yerel" = $bilet } -UseBasicParsing
    $govde = $saglik.Content | ConvertFrom-Json
    if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.109.dev0") { throw "Dogrulama kaldi" }
} finally {
    [System.Net.ServicePointManager]::ServerCertificateValidationCallback = $onceki
}
```

## BP-CLM

Yükseltme sonrası 443 ve 80 yalnız okunur. 80, 443 ve 8000 üzerinde değişiklik yapılmaz.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 442 geçti, 0 kaldı, 0 hata, 1 atlandı, 443 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
