# MDORM 0.1.102.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0034_karar_kilit` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur.

0.1.101 durur. Çıkış kodu: 0 yalnız gerçek başarı. Çıkış 1 durdurma sonrası port 8741 doluysa yükseltme başlamadı. Çıkış 2 geri alındı ve eski sürüm ayakta. Çıkış 3 geri alma da başarısız.

## Gerçek kişi

Gerçek kişi kaydını yalnız `KVKK_SORUMLUSU` açık görür. Parti okuma, arama, CLM kişi ve yetkili listesi ile dışa aktarımda diğer roller maskeli ad ve TCKN görür. Ham TCKN ve ad bu yanıtlarda yoktur.

## Karar kilidi

Öneri ve onay yalnız `SECURITY DEFINER` fonksiyonla yazılır. Uygulama rolünün karar tablosuna `INSERT` ve aday satırına `UPDATE` yetkisi yoktur. Karar sonrası kimlik, kapsam, öneren ve onaylayan değişmez. `eksik_kimlik` kaldırılamaz. Öznitelik karar satırı da aynı yoldadır. Kuyruk doluysa `0033` ve `0034` geri alma durur.

`Idempotency-Key` kapsamı da taşır: `sektor|firma::contract_id|organization_id`. Başka kiracıdaki VKN yeni kayda bağlanmaz; aday öneride kalır ve ileti kimlik taşımaz. Reddedilen aday aynı anahtarla yeniden gönderilebilir.

## Güvenli içe aktarma

Dosyalar `C:\Operator\MDORM-DEV\gelen\` altındadır. Betik yolu `gelen\` ile biten tam klasörle karşılaştırır; `gelen-baska` kabul edilmez. DPAPI CurrentUser çalışan oturumun sahibidir. Servis hesabı çözemez. Sabit kullanıcı adı yoktur; `-OturumSahibi` verilirse oturum onunla eşleşmelidir. Çözme bellekte kalır, tampon sıfırlanır, düz CSV yazılmaz. Satır sayımı Python ile aynı CSV kaydıdır. Sıra: özet, çözme, satır sayısı, şema. Biri tutmazsa hiç satır yazılmaz. NUL ve denetim karakteri `422` döner. Hata çıktısı ham kimlik taşımaz.

```powershell
& "C:\Operator\MDORM-STAGE\MDORM-0.1.102-dev\deploy\windows\Ice-Aktar-AltinAday.ps1" -Dosya "C:\Operator\MDORM-DEV\gelen\aday.csv.dpapi" -Kok "C:\Operator\MDORM-DEV" -OturumSahibi "mdorm.operator"
```

## 0.1.101 kurulumundan 0.1.102

PowerShell 5.1. Sıra: taze resmî yedek, yeni paketin provası, yükseltme, doğrulama.

```powershell
$paket = "C:\Operator\MDORM-STAGE\MDORM-0.1.102-dev"
$kok = "C:\Operator\MDORM-DEV"
$profil = "C:\Operator"
$anahtar = "C:\Operator\MDORM-STAGE\secrets\backup.key"
$onay = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
$kopya = "mdorm_restore_102"
$prova = "C:\Operator\MDORM-DEV\backup\yerinde-prova.json"

& "$paket\deploy\windows\Yedek-Veritabani.ps1" -RuntimeRoot $kok -PgRoot $kok -Database mdorm_dev -AnahtarDosyasi $anahtar
$yedek = Get-ChildItem -LiteralPath "$kok\backup" -Filter "db-*.dump.aes" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

& "$paket\deploy\windows\Prova-Yerinde.ps1" -Uygula -RuntimeRoot $kok -PgRoot $kok -BackupFile $yedek.FullName -CopyName $kopya -AnahtarDosyasi $anahtar -ProvaDosyasi $prova

& "$paket\deploy\windows\Yukselt-Canli.ps1" -YerindeYukselt -RuntimeRoot $kok -PgRoot $kok -WorkspaceRoot $profil -StagingRoot $paket -BackupFile $yedek.FullName -ProvaDosyasi $prova -OnayMetni $onay -AnahtarDosyasi $anahtar

$saglik = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing
$govde = $saglik.Content | ConvertFrom-Json
if ($saglik.StatusCode -ne 200 -or [string]$govde.surum -ne "0.1.102.dev0") { throw "Dogrulama kaldi" }
```

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede koşulur. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, ağ kapalı ve boş pip önbelleği, çıkış 0: 409 geçti, 0 kaldı, 0 hata, 1 atlandı, 410 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
