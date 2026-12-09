# MDORM 0.1.110.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.109 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket`, `$profil`, `$dinleme` ve `$sertifika` operatörün verdiği değerlerdir.

## Eski sürümün kimliği

Geri alma hesap, oturum veya çerez üretmez. `app_user` ve `app_session` tablolarına yazılmaz.

Eski sürüm şu kanıtla tanınır. Hepsi yan etkisizdir:

- Betiğin başlattığı sürecin çalışma dizini veya yürütülebilir dosyası eski paket ağacındadır ve komut satırı `mdorm` içerir.
- O ağaçtaki `mdorm/__init__.py` sürümü manifestteki sürümle aynıdır.
- Geri yüklenen `install-manifest.json` özeti, yükseltme öncesi kopyanın SHA-256 değeriyle aynıdır.
- Süreç 8741 portunu dinler (`Get-NetTCPConnection` veya `netstat -ano`; bu konakta `/proc`).
- Ağ adresindeki kimliksiz HTTPS sağlık gövdesi `durum=hazir` döner.
- Sunucu sertifikasının SHA-256 parmak izi manifestteki sertifika ile aynıdır.

0.1.100 ağ açıklığında sürüm alanını kimliksiz çağrıya yazmaz. Kimlik, sürüm alanından değil yukarıdaki kanıttan okunur.

## Sahte sağlık kaydı

0.1.109 bazı ortamlarda `mdorm_saglik_geri` kullanıcısı ve oturumu bırakmış olabilir. Yükseltme buna bakar. Kayıt varsa çıkış 1 verir, veritabanına yazmaz ve silmez.

Elle temizlik: `app_user` ve `app_session` üzerindeki silme tetiği `DELETE` komutunu keser. Bakım penceresinde tetik geçici kaldırılır, yalnız bu kullanıcı ve onun oturum satırları silinir, tetik geri gelir. Otomatik silme yoktur.

## Uzantı kümesi

Küme arşiv metninden okunmaz. Yükseltme öncesi `pg_extension` sorgusu anlık görüntüde durur. Dosyadaki SHA-256 bir özettir, imza değildir. İzin listesi `plpgsql`, `pg_trgm`, `unaccent`, `btree_gist` ve `pgcrypto` dışını reddeder. Anlık görüntü dosyası yoksa geri alma ön denetimde çıkış 1 verir. Yedek listesinden `pgcrypto` kurulmaz.

## Ağ açık kurulumda doğrulama

PowerShell 5.1 kendinden imzalı sunucuda sertifika parmak izini yalnız bu istek için kullanır ve bitince önceki geri çağrıyı yerine koyar. `127.0.0.2` üretimde ağ adresi değildir. Test kancası yalnız `MDORM_TEST_DINLEME=1` ve `MDORM_ENV=TEST` iken geçerlidir. Boş veya DEV ortam kancayı açmaz.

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
    $saglik = Invoke-WebRequest -Uri "https://${dinleme}:8741/v1/health" -UseBasicParsing
    $govde = $saglik.Content | ConvertFrom-Json
    if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir") { throw "Dogrulama kaldi" }
} finally {
    [System.Net.ServicePointManager]::ServerCertificateValidationCallback = $onceki
}
```

## BP-CLM

Yükseltme sonrası 443 ve 80 yalnız okunur. 80, 443 ve 8000 üzerinde değişiklik yapılmaz.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 443 geçti, 0 kaldı, 0 hata, 1 atlandı, 444 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
