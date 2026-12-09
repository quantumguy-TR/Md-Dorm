# 0.1.24 Windows prova planı

0.1.23 provası şunları geçti: paket özeti, runtime-only güncelleme, kendi süreçte CreationDate türü `System.String` ve ham DMTF, CIM `System.DateTime` ile aynı tick, dört alanlı metadata sorgusunda bir satır, loopback 18717 üzerinde 0.1.23.dev0 sağlık. PostgreSQL yeniden başlatılmadı. Bu oturum o duman testini yeniden çalıştırmadı.

Durdurma exit 1 verdi. Kimse durmadı. Aday `127.0.0.1:18717` çalışıyor. Tarihsel başlatıcı 7812 ve çocuk 964 yalnız o andaki gözlemdir. Elle `Stop-Process`, `-LegacyTransition` veya metadata yazımı yok. Bu oturum hedefe bağlanmadı ve adayı kapatmadı.

## Neden çalışan ağacın üstüne kaplama yok

`Guncelle-Betik.ps1` kaplama listesinin tamamını çalışan runtime köküne kopyalar. Dinleyici ayaktayken bu, kanıtlanmamış stop düzeltmesinden daha geniş bir yazmadır ve yarım kopya ağacı karıştırabilir. Cleanup aracı bu kaplama değildir.

## Hash doğrulamalı dar araç

1. Yeni zip, runtime kökünün ve PgRoot'un dışında, kullanıcı profilindeki ayrı stage klasörüne açılır. Dolu köke `Kur-MDORM.ps1 -Apply` yok. PgRoot'a dosya yazılmaz.
2. Açmadan önce zip SHA-256 yan dosyayla doğrulanır. Uymayan paket çalıştırılmaz.
3. Çalıştırılan dosya stage kopyasıdır: `deploy\windows\Durdur-MDORM.ps1 -RuntimeRoot C:\Operator\MDORM-STAGE\MDORM-DEV -PgRoot C:\Operator\MDORM-DEV`. `-IncludePostgres` ve `-LegacyTransition` verilmez.
4. Betik `app.pid` ve `app.started` dosyalarını runtime'dan okur. Süreç planını stage paketindeki `mdorm.process_tree` ile kurar. PID parametre almaz.
5. Taze kimlik betiğin kendi okumasıdır: envanterde pid, ebeveyn, ad, yol ve ham CreationDate; komut sorgusu bu dört alanla bir satırsa; FILETIME durdurmadan önce iki kez aynıysa. Tarihsel 7812 ve 964 bu okumayı değiştirmez. Uyuşmazlıkta kimse durmaz.
6. Exit 0 ise `127.0.0.1:18717` dinleyicisi kalmamalı, `app.pid` ve `app.started` silinmiş olmalı. 8741, 8000 ve 55432 aynı kalmalı. Kaynak `mdorm_dev`, sır dosyası ve PgRoot 90 dosya özeti değişmemelidir.

Exit 0 ve portun boşalması bu belgenin iddiası değildir. Negatifler, yol ve geri alma ayrıca koşulur. Canlı yükseltme onaylı değildir.
