# 0.1.26 Windows prova planı

0.1.25 paket özeti hedefte doğrulandı. Windows PowerShell 5.1 skaler `app.started` köprüsü geçti. Tam durdurma, `Invoke-MdrmPinned` boru bağlamasında kesildi. Aday `127.0.0.1:18717` açık. 7812 ve 964 yeniden ölçülmüş tarihsel gözlemdir. Bu oturum hedefe bağlanmadı. Windows PowerShell 5.1 çalıştırılmadı. Son ölçümde runtime 6457 dosya, PgRoot 90 dosya, sır baytları ve canlı ACL aynı kaldı. 0.1.3, port 8000 ve PostgreSQL 55432 durur.

## Salt okunur bağlama kontrolü

Stage kopyası `0.1.26` üzerinde, runtime'a yazmadan ve süreç durdurmadan:

1. Yalnız stage `deploy\windows\Mdrm-Ortak.ps1` nokta ile yüklenir.
2. `Get-Command Invoke-MdrmPinned` sonucunda `Payload` için `ValueFromPipeline` doğru, `ToolRoot`, `RuntimeRoot`, `Module` ve `Argument` için yanlıştır.
3. Var olmayan bir araç köküne `"{}" | Invoke-MdrmPinned -ToolRoot <olmayan> -RuntimeRoot <runtime> -Module mdorm.roots -Argument durdur` gönderilir. Beklenen metin `Araç başlatıcısı yok` olur. `InputObjectNotBound` olursa durdurma başlatılmaz.
4. Bu adım `Resolve-MdrmStopRecovery` ve `Durdur-MDORM.ps1` çağırmaz. `py` başlamaz. Canlı süreç, manifest ve sır okunmaz.

## Cleanup

Bağlama kontrolünden sonra, ayrı stage'den ve runtime kaplaması olmadan:

`deploy\windows\Durdur-MDORM.ps1 -RuntimeRoot C:\Operator\MDORM-STAGE\MDORM-DEV -PgRoot C:\Operator\MDORM-DEV`

`-IncludePostgres` ve `-LegacyTransition` verilmez. Betik PID almaz. Taze kimlik o çalıştırmadaki dört alanlı sorgu ve iki FILETIME okumasıdır. Exit 0 ise 18717 boş, `app.pid` ve `app.started` silinmiş, 8741, 8000 ve 55432 aynı olmalıdır.

Exit 0 bu belgenin iddiası değildir. Yeni API, negatif ve geri alma bu cleanup'ın parçası değildir. Canlı yükseltme onaylı değildir.
