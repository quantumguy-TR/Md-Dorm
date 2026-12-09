# MDORM 0.1.107.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.106 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket`, `$profil`, `$anahtar`, `$dinleme` ve `$sertifika` operatörün verdiği değerlerdir.

## Sağlık

Ağa sürüm yazılmaz. Sürüm loopback çağrısında veya `sir\saglik.bilet` ile gelen `X-MDORM-Yerel` başlığında döner. Yükseltme ve geri alma, manifestteki dinleme adresi ve şemayı kullanır. Eski sürüm ağda HTTPS dinliyorsa sağlık `https://$dinleme:8741` olur.

`GRANT_EKSIK` ile süreç açılışta kapanırsa başlatma tamam sayılmaz.

## Geri alma

Göçten önce canlı veritabanının tablo, sütun, fonksiyon, sequence ve şema ACL anlık görüntüsü alınır. Geri almada `pg_restore` sonrası bu küme birebir yazılır. `pg_class`, `pg_attribute` ve `pg_proc` farkı 0 değilse başarı denmez. 0.1.100 temiz kurulumundaki sütun `UPDATE` ve `PUBLIC EXECUTE` durur.

## BP-CLM

BP-CLM `https://192.0.2.1` adresindedir. Yükseltme sonrası 443 ve 80 yalnız okunur. 80, 443 ve 8000 üzerinde değişiklik yapılmaz.

## Ağ açık kurulumda doğrulama

```powershell
$bilet = (Get-Content -LiteralPath "$kok\sir\saglik.bilet" -Raw).Trim()
$saglik = Invoke-WebRequest -Uri "https://$dinleme:8741/v1/health" -Headers @{ "X-MDORM-Yerel" = $bilet } -Certificate $sertifika -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.107.dev0") { throw "Dogrulama kaldi" }
```

Kimliksiz çağrıda gövde yalnız `{"durum":"hazir"}` olur.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 429 geçti, 0 kaldı, 0 hata, 1 atlandı, 430 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
