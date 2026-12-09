# 0.1.17 Windows prova planı

Bu dosya yapılacak işi yazar. Aşağıdaki adımların hiçbiri bu sürüm için çalıştırılmadı ve geçti sayılamaz. Hedefe bağlanılmadı. 0.1.11 ve 0.1.16 prova kayıtları bu akışın kanıtı değildir. O05 kapalıdır ve bu plan onu yeniden açmaz.

Canlı yükseltme, bağımsız inceleme ve bu prova bitmeden onaylı sayılmaz. Legacy canlı durdurma bu provanın parçası değildir.

## Topoloji

| Rol | Yol | İçerik | Bu provada yazılır mı |
| --- | --- | --- | --- |
| PG kökü | `C:\Operator\MDORM-DEV` | `pgsql\bin`, gerçek `pgdata` (55432), `secrets\mdorm-dev.env`, 0.1.3 kodu, canlı `.venv`, eski manifest | Hayır. Betik kod, manifest, `run\app.pid`, `run\app.started` veya yedek dosyası yazmaz. `backup\0.1.1-20261108004200` durur. |
| Runtime kökü | `C:\Operator\MDORM-STAGE\MDORM-DEV` | 0.1.17 kodu, kendi `.venv`, kendi manifesti, kendi `run` ve `backup` | Evet, yalnız burası. |
| Canlı API | `127.0.0.1:8741` | 0.1.3 | Dokunulmaz. Yeni API bu portu seçemez; port doluysa betik durur. |
| Canlı PG | `127.0.0.1:55432` | Mevcut küme | Yeniden başlatılmaz. `pg_ctl status` 0 ise start yoktur. |
| Korunan süreç | PID 3884, port 8000 | Mevcut python | Seçilmez. |

İki kök aynı veya iç içeyse, runtime içinde `pgdata`/`pgsql` varsa, PG kökünde bunlar yoksa, yol junction veya 8.3 ise, ya da `MDORM_RUNTIME_ROOT` / `MDORM_PG_ROOT` parametreyle çelişirse betik yazmadan durur. Junction veya sahte `app.started` çözüm değildir.

Seçilen kopya adı `mdorm_restore_` ile başlar ve `mdorm_dev` içermez. Yeni API portu 80, 443, 8000, 8800 ve 55432 olamaz.

## Adımlar, henüz koşulmadı

1. Paket özetini doğrula. Zip yalnız `C:\Operator\MDORM-STAGE` altına açılır. PG köküne kopyalanmaz.
2. `Kur-MDORM.ps1 -Env DEV -Port <boş port> -WorkspaceRoot C:\Operator\MDORM-STAGE -Apply`  
   Kök: stage altındaki `MDORM-DEV`. Veritabanı yok. PG kökünde `pgdata` görürse kopyalamadan durur. Canlı dosya değişmez.
3. `Yedek-Veritabani.ps1 -RuntimeRoot <runtime> -PgRoot C:\Operator\MDORM-DEV -Database mdorm_dev`  
   Araç: PG kökü `pg_dump`. Okuma: `mdorm_dev`. Yazma: runtime `backup`. PG kökünün yedek klasörüne dosya konmaz. Şifreleme Python'una bootstrap sırı verilmez.
4. `GeriYukle-Kopya.ps1 -RuntimeRoot <runtime> -PgRoot <PG> -BackupFile <runtime backup> -CopyName mdorm_restore_<ad>`  
   Araç: PG kökü `psql` ve `pg_restore`. Python: runtime. `data_directory` PG kökünün `pgdata` yolu değilse kopya açılmaz. Yalnız yeni ad açılır. `mdorm_dev` düşürülmez. Betik PG köküne manifest veya kod yazmaz. Kümenin yeni veritabanı dosyaları sunucunun kendi `pgdata` alanına düşer; bu, runtime metadata'sı değildir.
5. `Goc-MDORM.ps1 -Mod klon -Database mdorm_restore_<ad> -RuntimeRoot <runtime> -PgRoot <PG>`  
   Kod ve `deploy\sql\03_cluster_attest.sql` runtime'dan. `psql` PG kökünden. Çalışma dizini runtime. Tanık gerçek `data_directory` ile PG `pgdata` yolunu karşılaştırır. Yetki yalnız kopyadadır. Bootstrap parolası Python sürecine konmaz.
6. `Baslat-MDORM.ps1 -Port <8741 olmayan boş port> -Database mdorm_restore_<ad> -RuntimeRoot <runtime> -PgRoot <PG>`  
   `pg_ctl` PG kökünden, `-D` gerçek `pgdata`. Durum 0 ise küme yeniden başlatılmaz. API runtime `.venv` ve runtime çalışma diziniyle açılır. `app.pid` ve `app.started` yalnız runtime `run` içine yazılır. Süreç ortamı `mdorm_app` ve seçilen kopyadır. Sahip ve bootstrap sırı verilmez.
7. `Durdur-MDORM.ps1 -RuntimeRoot <runtime> -PgRoot <PG>`  
   `-IncludePostgres` yok. `-LegacyTransition` yok. Yalnız runtime altındaki süreç kimliği ve FILETIME eşleşirse kapanır. Canlı 8741 ve PID 3884 seçilmez. PostgreSQL durmaz.
8. `Guncelle-Betik.ps1` ve `GeriAl-Kaplama.ps1` yalnız runtime kökünü hedefler. PG kökü runtime diye verilirse `pgdata` bulunduğu için yazmadan durur. Canlı kod kaplaması bu provanın adımı değildir.
9. Negatifler aynı betiklerle: runtime=PG kökü, yanlış PG kökü, yanlış veritabanı, yanlış port, sorgu dizesi, sahte tanık. DDL veya canlı metadata yazısı olmamalıdır.

`Kur-TasinabilirPostgreSQL.ps1` çalıştırılmaz. Mevcut küme yeniden kurulmaz. Rol değişmez.
