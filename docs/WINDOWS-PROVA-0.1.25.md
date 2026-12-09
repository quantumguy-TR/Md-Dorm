# 0.1.25 Windows prova planı

0.1.24 incelemesi paket özetini doğruladı ve health ile kendi venv kimliğini önceki provadan aldı. Durdurma iki nedenle kapalı kaldı. WIN023 için PowerShell 5.1 köprüsü görülmedi. WIN024 için stage betiği runtime Python'unda `KOD` aldı; kimse durmadı. Aday `127.0.0.1:18717` çalışıyor. 7812 ve 964 tarihsel gözlemdir. Bu oturum hedefe bağlanmadı ve adayı kapatmadı. Windows PowerShell 5.1 çalıştırılmadı.

## Neden çalışan ağaca kaplama yok

`Guncelle-Betik.ps1` kod listesinin tamamını dinleyicinin köküne kopyalar. Cleanup bu kaplama değildir. Dış araç yolu başlatma, göç, kaplama ve geri yüklemeye açılmaz.

## Aynı komut, hash doğrulamalı araç

1. Zip, runtime ve PgRoot dışında bir stage klasörüne açılır. Açmadan önce SHA-256 yan dosyayla doğrulanır. Dolu köke `Kur-MDORM.ps1 -Apply` yok.
2. Komut stage kopyasıdır: `deploy\windows\Durdur-MDORM.ps1 -RuntimeRoot C:\Operator\MDORM-STAGE\MDORM-DEV -PgRoot C:\Operator\MDORM-DEV`. `-IncludePostgres` ve `-LegacyTransition` verilmez.
3. Betik araç kökü ile runtime kökünü ayrı görür. Runtime `.venv` Python'unu kod yüklemek için çalıştırmaz. Önce araç özetindeki durdurma dosyalarının hash'ini okur. Uyuşmazsa Python başlamaz.
4. Kök planı, kapsam, komut sorgusu ve süreç planı `py -3.12 -P` ile araç paketindeki `mdorm\tool_pin.py` üzerinden gider. `PYTHONPATH` bu çağrıda runtime'a bağlanmaz. Yüklenen modül araç kökünde değilse süreç seçilmez.
5. Taze kimlik bu çalıştırmadaki dört alanlı sorgu ve iki FILETIME okumasıdır. Tarihsel PID parametre değildir. Uyuşmazlıkta kimse durmaz.
6. Exit 0 ise `127.0.0.1:18717` dinleyicisi kalmamalı, `app.pid` ve `app.started` silinmiş olmalı. 8741, 8000 ve 55432 aynı kalmalıdır. Kaynak veritabanı, sır dosyası ve PgRoot özeti değişmemelidir.

Exit 0 bu belgenin iddiası değildir. Negatifler, yol ve geri alma ayrıca koşulur. Canlı yükseltme onaylı değildir.
