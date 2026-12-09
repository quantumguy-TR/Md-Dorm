# 0.1.27 Windows prova planı

0.1.26 provasında 8 yol negatifi, 7 veritabanı ve grant negatifi ve kaplama geri alma turu geçti. Bu tam kabul değildir. Normal başlangıç `127.0.0.1:18726` üzerinde 0.1.26 açtı. Durdurma manifest portu 18717 olduğu için exit 1 verdi. Aday açık. 9748 ve 10576 tarihsel gözlemdir. Bu oturum hedefe bağlanmadı. Windows PowerShell 5.1 çalıştırılmadı.

Canlı 0.1.3, port 8000, 8741 ve PostgreSQL 55432 durur. PgRoot 90 dosya, sır baytları ve canlı ACL aynı kaldı. Runtime dosya sayısı izinli güncelleme yüzünden 6613 oldu. Eski sanal ortam ve eski yedek baytları aynıydı.

## Cleanup

Yeni zip runtime ve PgRoot dışında açılır. Özeti doğrulanır. Çalışan ağaca kaplama yapılmaz. Kurulum manifesti elle değiştirilmez.

`deploy\windows\Durdur-MDORM.ps1 -RuntimeRoot C:\Operator\MDORM-STAGE\MDORM-DEV -PgRoot C:\Operator\MDORM-DEV -PortTanigi 18726`

`-IncludePostgres` ve `-LegacyTransition` verilmez. Betik PID almaz. Tanık, kayıtlı `app.launch` yokken geçerlidir. Taze kimlik bu çalıştırmadaki dört alanlı sorgu, ebeveyn, yol, döngüsel dinleyici ve iki FILETIME okumasıdır. 8000, 8741 veya 55432 tanık olarak verilirse kimse durmaz.

Exit 0 ise 18726 boş, `app.pid` ve `app.started` silinmiş, 8741, 8000 ve 55432 aynı olmalıdır. Bu sonuç henüz ölçülmedi.

Sonraki başlangıç, süreç açılmadan `run\app.launch` kaydını yazar. Kayıt yazılmazsa süreç açılmaz. Manifest bu kayıtla değiştirilmez.
