# MDORM 0.1.101.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0033_altin_aday` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.100 durur. Çıkış kodu: 0 yalnız gerçek başarı. Çıkış 1 durdurma sonrası port 8741 doluysa yükseltme başlamadı. Çıkış 2 geri alındı ve eski sürüm ayakta. Çıkış 3 geri alma da başarısız.

## Altın aday

`POST /api/v1/taraf/altin-aday` kuyruğa yazar. Altın kayıt bu uçta açılmaz. Rol `CLM_ADAY_GONDEREN`. Boş kapsam `403`. `Idempotency-Key` değeri `contract_id|organization_id` olur. Tür `tuzel` / `gercek_kisi` ya da `TUZEL` / `GERCEK` kabul edilir. Beş haneli TCKN hata değildir; aday `eksik_kimlik` olarak kuyrukta kalır.

Öneriyi veri sorumlusu, gerçek kişi önerisini KVKK rolü yazar. Onay ikinci kişidedir. Öneren onaylayamaz. Karar satırı yalnız eklenir; uygulama rolü onu güncelleyemez. Eşzamanlı onay `409` döner. Aynı VKN birden fazla sözleşmede tek altın kayda bağlanır. Unvan skoru gösterilir, eşik `null` kalır.

Yanıtta VKN, MERSİS ve TCKN maskelidir. Gerçek kişi kaydını KVKK rolü görür. Kişi adı denetime yazılmaz.

## Güvenli içe aktarma

Dosyalar `C:\Operator\MDORM-DEV\gelen\` altındadır: `<ad>.csv.dpapi`, `<ad>.csv.dpapi.sha256` (şifreli dosyanın özeti), `<ad>.satir_sayisi`. Şifre Windows DPAPI CurrentUser ve yalnız `mdorm.operator` oturumudur. Yönetici veya servis hesabı çözerse betik durur. Çözme bellekte yapılır. Düz CSV diske yazılmaz.

Sıra: özet, çözme, satır sayısı, şema. Biri tutmazsa hiç satır yazılmaz.

```powershell
& "C:\Operator\MDORM-STAGE\MDORM-0.1.101-dev\deploy\windows\Ice-Aktar-AltinAday.ps1" -Dosya "C:\Operator\MDORM-DEV\gelen\aday.csv.dpapi" -Kok "C:\Operator\MDORM-DEV"
```

## 0.1.100 kurulumundan 0.1.101

PowerShell 5.1. Sıra: taze resmî yedek, yeni paketin provası, yükseltme, doğrulama.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.101-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$kopya = "mdorm_restore_101"
$prova = "C:\Operator\MDORM-DEV\backup\yerinde-prova.json"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.surum -ne "0.1.101.dev0") { throw "Dogrulama kaldi" }
```

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede koşulur. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 404 geçti, 0 kaldı, 0 hata, 1 atlandı, 405 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
