# MDORM 0.1.106.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0038_karar_tutar` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.105 durur. Çıkış 0 yükseltme tamam. Çıkış 1 yükseltme başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

`$kok`, `$paket`, `$profil` ve `$anahtar` operatörün verdiği yollardır. Örneklerde kullanıcı profil yolu yoktur.

## Sağlık

Sertifika yalnız HTTPS sağlıkta gerekir. `http://127.0.0.1:8741` yükseltmesi sertifika yolu yüzünden düşmez. HTTPS, manifestodaki sertifikanın parmak iziyle doğrulanır. Sağlık zaman aşımı ve `503` bu denetimden bağımsızdır.

Sır dosyasında `MDORM_DB_APP_PASSWORD`, `MDORM_DB_OWNER_PASSWORD` ve `PGPORT` yoksa yükseltme çıkış 1 verir. Veritabanına ve dosyaya dokunulmaz.

## Geri alma

Geri alma, yükseltmeden önce saklanan eski sürümün `02_grant_app.sql` dosyasını uygular. 0.1.100 modelinde `oznitelik_karar_kaydi` için `INSERT` durur. `mdorm_attest_cluster` uygulama rolüne EXECUTE vermez. Denetim, eski sürümün beklenen yetki kümesinin tam eşleşmesidir.

## Karar

Onay gövdesinde `karar` zorunludur ve yalnız `ONAY` veya `RED` olabilir. Ek alan yasaktır. `ONAY` ile `RED` sonucu birlikte kabul edilmez.

## 0.1.105 kurulumundan 0.1.106

```powershell
& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova
& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar
$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.durum -ne "hazir" -or [string]$govde.surum -ne "0.1.106.dev0") { throw "Dogrulama kaldi" }
```

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. Çıkış 0: 425 geçti, 0 kaldı, 0 hata, 1 atlandı, 426 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`. Atlama geçti sayılmaz.
